import ipaddress
import math
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from sqlalchemy import text
from sqlalchemy.engine import Engine

from . import snmp
from .config import settings
from .cycle import run_cycle

Pinger = Callable[[str], bool]
SnmpGetter = Callable[[str, "int | None"], "dict | None"]   # (ip, ifIndex) -> amostra ou None
WINDOWS = sys.platform.startswith("win")


def ping(ip: str, timeout_ms: int = 1000) -> bool:
    """Envia um ICMP echo. True só se o próprio destino respondeu."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if addr.version != 4 or addr.is_unspecified or addr.is_multicast:
        return False
    if shutil.which("ping") is None:
        raise RuntimeError("O comando 'ping' não foi encontrado neste computador.")
    destino = str(addr)
    if WINDOWS:
        cmd = ["ping", "-n", "1", "-w", str(timeout_ms), destino]
    else:
        cmd = ["ping", "-c", "1", "-W", str(max(1, math.ceil(timeout_ms / 1000))), destino]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout_ms / 1000 + 3)
    except subprocess.TimeoutExpired:
        return False
    # "Destination host unreachable" vindo de um roteador sai com código 0 no Windows.
    # Só vale a resposta que traz TTL, porque só o destino a devolve.
    return b"TTL=" in r.stdout.upper()


def snmp_padrao(ip: str, if_index: int | None = None) -> dict | None:
    """Consulta o uptime (e o estado da interface, se houver ifIndex) com a configuração do .env.

    Devolve {rtt_ms, uptime_s, if_status}, ou None se o SNMP está desligado ou o agente não respondeu.
    rtt_ms é o tempo de resposta do próprio SNMP, e não o do ICMP.
    """
    if not settings.snmp_community:
        return None
    oids = [snmp.SYS_UPTIME]
    oid_if = f"{snmp.IF_OPER_STATUS}.{int(if_index)}" if if_index else None
    if oid_if:
        oids.append(oid_if)
    try:
        valores, rtt = snmp.get(ip, oids, settings.snmp_community, settings.snmp_port,
                                settings.snmp_timeout)
    except snmp.SnmpError:
        return None
    ticks = valores.get(snmp.SYS_UPTIME)
    return {"rtt_ms": round(rtt, 2),
            "uptime_s": ticks // 100 if isinstance(ticks, int) else None,
            "if_status": valores.get(oid_if) if oid_if else None}


def inferir(alvos: list[dict], resultados: dict[str, bool]) -> dict[str, bool]:
    """Equipamentos sem IP (CTOs passivas) herdam a observação do pai."""
    pai = {a["name"]: a["parent"] for a in alvos}
    obs = dict(resultados)

    def resolver(nome: str, visto: tuple = ()) -> bool | None:
        if nome in obs:
            return obs[nome]
        if nome in visto or pai.get(nome) is None:
            return None
        v = resolver(pai[nome], visto + (nome,))
        if v is not None:
            obs[nome] = v
        return v

    for a in alvos:
        resolver(a["name"])
    return obs


def collect(engine: Engine, pinger: Pinger = ping, snmp_getter="auto", workers: int = 16):
    """Sonda os equipamentos com IP por ICMP e SNMP. Devolve (observações, resultados diretos, amostras).

    Um equipamento está no ar se respondeu a qualquer um dos dois.
    """
    getter = snmp_padrao if snmp_getter == "auto" else snmp_getter
    with engine.connect() as conn:
        alvos = [{"name": r.name, "ip": r.ip, "if_index": r.if_index, "parent": r.parent}
                 for r in conn.execute(text(
                     "SELECT d.name, host(d.ip) AS ip, d.snmp_if_index AS if_index, p.name AS parent "
                     "FROM devices d LEFT JOIN devices p ON p.id = d.parent_id ORDER BY d.name"))]
    com_ip = [a for a in alvos if a["ip"]]

    def sondar(a):
        icmp = bool(pinger(a["ip"]))
        amostra = getter(a["ip"], a["if_index"]) if getter else None
        return icmp, amostra

    with ThreadPoolExecutor(max_workers=workers) as pool:
        resultados = list(pool.map(sondar, com_ip))
    diretos = {a["name"]: icmp or amostra is not None for a, (icmp, amostra) in zip(com_ip, resultados)}
    amostras = {a["name"]: amostra for a, (_, amostra) in zip(com_ip, resultados) if amostra}
    return inferir(alvos, diretos), diretos, amostras


def collect_cycle(engine: Engine, pinger: Pinger = ping, snmp_getter="auto") -> list[str]:
    """Um ciclo com medições reais: coleta, aplica a histerese e sincroniza os incidentes."""
    obs, diretos, amostras = collect(engine, pinger, snmp_getter)
    if not diretos:
        return ["Nenhum equipamento com IP para coletar. Em laboratório: python -m app.cli lab preparar"]
    if len(diretos) >= 2 and not any(diretos.values()):
        return ["Coleta suspeita: nenhum equipamento respondeu; ciclo descartado"]
    return run_cycle(engine, obs, amostras)