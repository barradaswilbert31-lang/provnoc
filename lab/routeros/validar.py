"""Valida o cliente SNMP e a leitura LLDP do ProvNOC contra dois RouterOS (CHR) de verdade.

Rode a partir de backend/, com os dois CHR no ar e configurados (ver lab/routeros/LEIA-ME.md):
    python ../lab/routeros/validar.py
"""
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from app import lldp, snmp  # noqa: E402
from app.sondas import amostra_snmp  # noqa: E402

COM = "comunidade-do-chr-123"
CHR = {"CHR-POP-A": (16101, 5001), "CHR-OLT-B": (16102, 5002)}
AQUI = Path(__file__).parent
falhas = []


def confere(rotulo, ok, extra=""):
    print(("OK   " if ok else "FALHA") + " " + rotulo + (f"  ({extra})" if extra else ""))
    if not ok:
        falhas.append(rotulo)


def console(porta, *cmds):
    subprocess.run([sys.executable, str(AQUI / "comando.py"), str(porta), *cmds], capture_output=True, timeout=120)


for nome, (porta, _) in CHR.items():
    v, rtt = snmp.get("127.0.0.1", [snmp.SYS_NAME, snmp.SYS_UPTIME], COM, porta, 5.0)
    confere(f"{nome}: SNMPv2c GET", v[snmp.SYS_NAME] == nome and v[snmp.SYS_UPTIME] > 0, f"{rtt:.0f} ms")
    descr = [x for _, x in snmp.walk("127.0.0.1", "1.3.6.1.2.1.2.2.1.2", COM, porta, 5.0)]
    confere(f"{nome}: walk das interfaces (ifIndex 1 = lo)", descr == ["lo", "ether1", "ether2"], ", ".join(descr))
    try:
        snmp.get("127.0.0.1", [snmp.SYS_NAME], "public", porta, 2.0)
        confere(f"{nome}: comunidade public recusada", False)
    except snmp.SnmpError:
        confere(f"{nome}: comunidade public recusada", True)

fim, leituras = time.time() + 120, {}
while time.time() < fim:
    leituras = {n: lldp.ler_vizinhos("127.0.0.1", COM, p, 5.0) for n, (p, _) in CHR.items()}
    if all(leituras.values()):
        break
    time.sleep(5)
confere("LLDP: CHR-POP-A vê o CHR-OLT-B na ether2",
        leituras["CHR-POP-A"][:1] == [{"porta_local": "ether2", "vizinho": "CHR-OLT-B", "porta_vizinho": "ether2", "ip_vizinho": None}])
confere("LLDP: CHR-OLT-B vê o CHR-POP-A na ether2",
        leituras["CHR-OLT-B"][:1] == [{"porta_local": "ether2", "vizinho": "CHR-POP-A", "porta_vizinho": "ether2", "ip_vizinho": None}])
existentes = {"CHR-POP-A": {"type": "router", "parent": None, "ip": None, "clients": 0},
              "CHR-OLT-B": {"type": "olt", "parent": None, "ip": None, "clients": 0}}
s = lldp.sugerir(leituras, existentes)
confere("sugestão: CHR-OLT-B com pai CHR-POP-A, confiança alta",
        "CHR-OLT-B,olt,CHR-POP-A," in s["conteudo"] and s["ligacoes"][0]["confianca"] == "alta")

porta_b, console_b = CHR["CHR-OLT-B"]
console(console_b, "/interface disable ether2")
fim, a = time.time() + 30, None
while time.time() < fim and not (a and a["if_status"] == 2):
    a = amostra_snmp("127.0.0.1", 3, COM, porta_b, 3.0)
    time.sleep(1)
confere("interface ether2 desligada lida como caída (ifOperStatus 2)", bool(a) and a["if_status"] == 2)
console(console_b, "/interface enable ether2")
fim = time.time() + 30
while time.time() < fim and not (a and a["if_status"] == 1):
    a = amostra_snmp("127.0.0.1", 3, COM, porta_b, 3.0)
    time.sleep(1)
confere("religada: ifOperStatus 1", bool(a) and a["if_status"] == 1)
print("\nfalhas:", falhas or "nenhuma")
