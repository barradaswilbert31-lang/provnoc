"""Agente SNMP simulado, para o laboratório (sem equipamento real).

Responde a GET de SNMPv2c ou de SNMPv3 (authNoPriv), em Python puro. Cada equipamento do laboratório tem o próprio
endereço de loopback (127.0.0.x), então há um socket por endereço, para a resposta sair
do mesmo endereço consultado.

Uso:  python -m app.snmpsim        (no .env: SNMP_PORT, por exemplo 1161, e SNMP_COMMUNITY ou
                                   SNMP_VERSION=3 com SNMP_USER e SNMP_AUTH_PASSWORD)
"""
import json
import socket
import threading
import time
from pathlib import Path
from typing import Callable

from . import snmp, snmpv3
from .snmpv3 import UsuarioV3

ESTADO = Path(__file__).resolve().parent.parent / ".snmpsim.json"   # {"OLT-02": {"if_status": 2}}
Valor = tuple  # ("int", n) | ("ticks", n) | ("gauge", n) | ("str", s) | None (= noSuchObject)


def codificar_valor(valor: Valor | None) -> bytes:
    if valor is None:
        return snmp.tlv(snmp.SEM_OBJETO, b"")
    tipo, v = valor
    if tipo == "int":
        return snmp.codificar_inteiro(v)
    if tipo == "ticks":
        return snmp.codificar_sem_sinal(snmp.TIMETICKS, v)
    if tipo == "gauge":
        return snmp.codificar_sem_sinal(snmp.GAUGE32, v)
    if tipo == "str":
        return snmp.tlv(snmp.OCTETS, v.encode())
    raise ValueError(tipo)


def responder(dados: bytes, comunidade: str, resolver: Callable[[str], Valor | None]) -> bytes | None:
    """Monta a resposta a um GET. Devolve None para o que um agente real também descartaria."""
    try:
        msg = snmp.decodificar_mensagem(dados)
    except snmp.SnmpError:
        return None
    if msg["tipo_pdu"] != snmp.GET_REQUEST or msg["comunidade"] != comunidade or msg["versao"] not in (0, 1):
        return None
    varbinds = b"".join(
        snmp.tlv(snmp.SEQUENCIA, snmp.codificar_oid(oid) + codificar_valor(resolver(oid)))
        for oid, _ in msg["varbinds"])
    pdu = snmp.tlv(snmp.GET_RESPONSE, snmp.codificar_inteiro(msg["request_id"]) + snmp.codificar_inteiro(0)
                   + snmp.codificar_inteiro(0) + snmp.tlv(snmp.SEQUENCIA, varbinds))
    return snmp.tlv(snmp.SEQUENCIA, snmp.codificar_inteiro(msg["versao"])
                    + snmp.tlv(snmp.OCTETS, comunidade.encode()) + pdu)


# ---------------- SNMPv3 ----------------
def engine_id_lab(ip: str) -> bytes:
    """engineID no formato da RFC 3411: empresa com o bit alto ligado, formato 4 (texto), texto."""
    return (0x80000000 | 99999).to_bytes(4, "big") + b"" + f"provnoc-{ip}".encode()


def responder_v3(dados: bytes, usuario: UsuarioV3, engine_id: bytes, boots: int, inicio: float,
                 resolver: Callable[[str], Valor | None]) -> bytes | None:
    """Como um snmpd com um único usuário em nível auth: descoberta, verificação e resposta assinada."""
    try:
        m = snmpv3.decodificar_v3(dados)
    except snmp.SnmpError:
        return None
    if m["tipo_pdu"] != snmp.GET_REQUEST:
        return None
    tempo = int(time.monotonic() - inicio)
    chave = snmpv3.chave_local(usuario, engine_id)

    def report(oid: str, assinar: bool = False) -> bytes | None:
        if not m["flags"] & snmpv3.FLAG_REPORTAVEL:
            return None
        vb = snmp.tlv(snmp.SEQUENCIA, snmp.codificar_oid(oid) + snmp.codificar_sem_sinal(snmp.COUNTER32, 1))
        pdu = snmpv3.montar_pdu(snmp.REPORT, m["request_id"], vb)
        if assinar:
            return snmpv3.montar_v3(m["msg_id"], snmpv3.FLAG_AUTH, engine_id, boots, tempo, usuario.nome,
                                    pdu, chave, usuario.protocolo)
        return snmpv3.montar_v3(m["msg_id"], 0, engine_id, boots, tempo, m["usuario"], pdu)

    if not m["engine_id"]:
        return report(snmpv3.ENGINE_DESCONHECIDO)                 # descoberta
    if m["usuario"] != usuario.nome.encode():
        return report(snmpv3.USM_STATS + "3.0")
    if m["engine_id"] != engine_id:
        return report(snmpv3.ENGINE_DESCONHECIDO)
    if not m["flags"] & snmpv3.FLAG_AUTH:
        return report(snmpv3.USM_STATS + "1.0")
    if not snmpv3.assinatura_confere(dados, m, chave, usuario.protocolo):
        return report(snmpv3.USM_STATS + "5.0")
    if m["boots"] != boots or abs(m["tempo"] - tempo) > snmpv3.JANELA:
        return report(snmpv3.FORA_DA_JANELA, assinar=True)
    varbinds = b"".join(snmp.tlv(snmp.SEQUENCIA, snmp.codificar_oid(oid) + codificar_valor(resolver(oid)))
                        for oid, _ in m["varbinds"])
    pdu = snmpv3.montar_pdu(snmp.GET_RESPONSE, m["request_id"], varbinds)
    return snmpv3.montar_v3(m["msg_id"], snmpv3.FLAG_AUTH, engine_id, boots, tempo, usuario.nome,
                            pdu, chave, usuario.protocolo)


class Agente(threading.Thread):
    """Um agente em ip:porta (porta 0 escolhe uma livre; veja .porta)."""

    def __init__(self, ip: str, porta: int, credencial: "str | UsuarioV3",
                 resolver: Callable[[str], Valor | None], boots: int = 1):
        super().__init__(daemon=True)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((ip, porta))
        self.sock.settimeout(0.2)
        self.porta = self.sock.getsockname()[1]
        self.credencial, self.resolver = credencial, resolver
        self.engine_id, self.boots, self.inicio = engine_id_lab(ip), boots, time.monotonic()
        self._parar = threading.Event()

    def run(self) -> None:
        while not self._parar.is_set():
            try:
                dados, origem = self.sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                if self._parar.is_set():
                    return
                continue   # ex.: ICMP de um cliente que sumiu (Windows)
            if isinstance(self.credencial, UsuarioV3):
                resposta = responder_v3(dados, self.credencial, self.engine_id, self.boots, self.inicio,
                                        self.resolver)
            else:
                resposta = responder(dados, self.credencial, self.resolver)
            if resposta:
                try:
                    self.sock.sendto(resposta, origem)
                except OSError:
                    pass

    def parar(self) -> None:
        self._parar.set()
        self.join(timeout=2)
        self.sock.close()


# ---------------- estado das interfaces (arquivo) ----------------
def _ler_estado() -> dict:
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def definir_interface(nome: str, status: int | None) -> None:
    """status 2 = interface caída; None = volta ao normal (1, no ar)."""
    estado = _ler_estado()
    if status is None:
        estado.pop(nome, None)
    else:
        estado[nome] = {"if_status": status}
    ESTADO.write_text(json.dumps(estado), encoding="utf-8")


def resolver_do_equipamento(nome: str, inicio: float, base_ticks: int = 360000):
    """Valores de um equipamento do laboratório: uptime, nome e estado das interfaces 1 a 4."""
    def resolver(oid: str) -> Valor | None:
        if oid == snmp.SYS_UPTIME:
            return ("ticks", base_ticks + int((time.time() - inicio) * 100))
        if oid == snmp.SYS_NAME:
            return ("str", nome)
        prefixo = snmp.IF_OPER_STATUS + "."
        if oid.startswith(prefixo) and oid[len(prefixo):] in ("1", "2", "3", "4"):
            return ("int", _ler_estado().get(nome, {}).get("if_status", 1))
        return None
    return resolver


def main() -> None:
    from sqlalchemy import text

    from .config import settings
    from .db import engine

    credencial = settings.credencial_snmp
    if getattr(credencial, "cifra", False):
        raise SystemExit("O agente simulado só faz SNMPv3 com autenticação (authNoPriv): deixe SNMP_PRIV_PASSWORD "
                         "vazio para usá-lo. A criptografia é validada contra o snmpd do net-snmp (README).")
    if not credencial:
        raise SystemExit("Defina SNMP_PORT (por exemplo 1161) e SNMP_COMMUNITY, ou SNMP_VERSION=3 "
                         "com SNMP_USER e SNMP_AUTH_PASSWORD, no .env.")
    with engine.connect() as conn:
        alvos = conn.execute(text(
            "SELECT name, host(ip) AS ip FROM devices WHERE ip IS NOT NULL AND ip << '127.0.0.0/8'")).all()
    if not alvos:
        raise SystemExit("Nenhum equipamento com endereço 127.0.0.x. Rode: python -m app.cli lab preparar")
    inicio, agentes = time.time(), []
    for a in alvos:
        agentes.append(Agente(a.ip, settings.snmp_port, credencial,
                              resolver_do_equipamento(a.name, inicio)))
        agentes[-1].start()
        print(f"agente SNMP de {a.name} em {a.ip}:{settings.snmp_port}")
    print("Ctrl+C para encerrar.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        for ag in agentes:
            ag.parar()


if __name__ == "__main__":
    main()