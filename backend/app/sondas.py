"""Medições de rede (ICMP e SNMP) sem depender do banco nem do .env da plataforma.

Usado pelo coletor local (app.collector) e pelo agente remoto (app.agente), que roda
em outra máquina, dentro da rede do provedor, sem acesso ao banco.
"""
import ipaddress
import math
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from . import snmp
from .snmpv3 import UsuarioV3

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


def comunidade_valida(v: str | None) -> str | None:
    """Vazio desliga o SNMP. Recusa comunidade curta ou padrão de fábrica."""
    if v is None or v == "":
        return None
    if v.lower() in {"public", "private"} or len(v) < 12:
        raise ValueError("SNMP_COMMUNITY precisa ter 12 caracteres ou mais e não pode ser "
                         "'public' nem 'private'")
    return v


def credencial_snmp(versao: str | None, comunidade: str | None = None, usuario: str | None = None,
                    protocolo: str | None = None, senha: str | None = None, senha_priv: str | None = None,
                    protocolo_priv: str | None = None) -> "str | UsuarioV3 | None":
    """O que o cliente SNMP usa: a comunidade (v2c), um usuário SNMPv3 ou None (SNMP desligado).
    Com senha_priv, o SNMPv3 vai cifrado (authPriv, AES), o que exige a biblioteca cryptography."""
    versao = (versao or "2c").strip().lower()
    if versao == "2c":
        return comunidade_valida(comunidade)
    if versao == "3":
        if not usuario or not senha:
            raise ValueError("SNMP_VERSION=3 exige SNMP_USER e SNMP_AUTH_PASSWORD")
        u = UsuarioV3(usuario, senha, (protocolo or "SHA-256").strip().upper(), senha_priv or None,
                      (protocolo_priv or "AES").strip().upper())
        if u.cifra:
            from .snmpv3 import criptografia_disponivel
            if not criptografia_disponivel():
                raise ValueError("SNMP_PRIV_PASSWORD exige a biblioteca cryptography (pip install cryptography); "
                                 "sem ela, deixe SNMP_PRIV_PASSWORD vazio (authNoPriv)")
        return u
    raise ValueError("SNMP_VERSION precisa ser 2c ou 3")


def amostra_snmp(ip: str, if_index: int | None, credencial: "str | UsuarioV3 | None", porta: int,
                 timeout: float) -> dict | None:
    """Lê o uptime (e o estado da interface, se houver ifIndex).

    Devolve {rtt_ms, uptime_s, if_status}, ou None se o SNMP está desligado ou o agente não respondeu.
    rtt_ms é o tempo de resposta do próprio SNMP, e não o do ICMP.
    """
    if not credencial:
        return None
    oids = [snmp.SYS_UPTIME]
    oid_if = f"{snmp.IF_OPER_STATUS}.{int(if_index)}" if if_index else None
    if oid_if:
        oids.append(oid_if)
    try:
        valores, rtt = snmp.get(ip, oids, credencial, porta, timeout)
    except snmp.SnmpError:
        return None
    ticks = valores.get(snmp.SYS_UPTIME)
    return {"rtt_ms": round(rtt, 2),
            "uptime_s": ticks // 100 if isinstance(ticks, int) else None,
            "if_status": valores.get(oid_if) if oid_if else None}


def sondar(com_ip: list[dict], pinger: Pinger, getter: SnmpGetter | None,
           workers: int = 16) -> list[tuple[bool, dict | None]]:
    """Para cada alvo {ip, if_index}, devolve (respondeu ao ping, amostra SNMP ou None), em paralelo."""
    def um(a):
        icmp = bool(pinger(a["ip"]))
        amostra = getter(a["ip"], a["if_index"]) if getter else None
        return icmp, amostra

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(um, com_ip))
