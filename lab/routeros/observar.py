"""Mostra, a cada 3 s, o que o ProvNOC lê dos dois CHR por SNMP: estado da ether2, uptime e o
vizinho LLDP. Mexa nos roteradores pela WebFig e veja a mudança aqui. Ctrl+C para sair.

Rode a partir de backend/:   python ../lab/routeros/observar.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from app import lldp, snmp  # noqa: E402
from app.sondas import amostra_snmp  # noqa: E402

COM = "comunidade-do-chr-123"
CHR = {"CHR-POP-A": 16101, "CHR-OLT-B": 16102}
ESTADO = {1: "no ar", 2: "CAÍDA"}

print("Lendo os CHR por SNMP (comunidade do laboratório). Ctrl+C para sair.\n")
try:
    while True:
        linha = [time.strftime("%H:%M:%S")]
        for nome, porta in CHR.items():
            try:
                a = amostra_snmp("127.0.0.1", 3, COM, porta, 2.0)    # ifIndex 3 = ether2 no RouterOS
                viz = lldp.ler_vizinhos("127.0.0.1", COM, porta, 2.0)
                vizinho = viz[0]["vizinho"] if viz else "nenhum"
                linha.append(f"{nome}: ether2 {ESTADO.get(a['if_status'], a['if_status'])}, "
                             f"uptime {a['uptime_s']} s, vizinho LLDP {vizinho}, {a['rtt_ms']:.0f} ms")
            except Exception as e:
                linha.append(f"{nome}: SEM RESPOSTA ({e})")
        print("  |  ".join(linha), flush=True)
        time.sleep(3)
except KeyboardInterrupt:
    print("\nfim.")
