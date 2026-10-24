import ipaddress
import math
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from sqlalchemy import text
from sqlalchemy.engine import Engine

from .cycle import run_cycle

Pinger = Callable[[str], bool]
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


def collect(engine: Engine, pinger: Pinger = ping, workers: int = 16):
    """Faz o ping dos equipamentos com IP. Devolve (observações, resultados diretos)."""
    with engine.connect() as conn:
        alvos = [{"name": r.name, "ip": r.ip, "parent": r.parent} for r in conn.execute(text(
            "SELECT d.name, host(d.ip) AS ip, p.name AS parent FROM devices d "
            "LEFT JOIN devices p ON p.id = d.parent_id ORDER BY d.name"))]
    com_ip = [a for a in alvos if a["ip"]]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        respostas = list(pool.map(lambda a: pinger(a["ip"]), com_ip))
    diretos = {a["name"]: bool(ok) for a, ok in zip(com_ip, respostas)}
    return inferir(alvos, diretos), diretos


def collect_cycle(engine: Engine, pinger: Pinger = ping) -> list[str]:
    """Um ciclo com medições reais: coleta, aplica a histerese e sincroniza os incidentes."""
    obs, diretos = collect(engine, pinger)
    if not diretos:
        return ["Nenhum equipamento com IP para coletar. Em laboratório: python -m app.cli lab preparar"]
    if len(diretos) >= 2 and not any(diretos.values()):
        return ["Coleta suspeita: nenhum equipamento respondeu; ciclo descartado"]
    return run_cycle(engine, obs)