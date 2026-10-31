"""Agente SNMP simulado, para o laboratório (sem equipamento real).

Responde a GET e GETNEXT (walk) de SNMPv2c ou de SNMPv3 (authNoPriv), em Python puro. Cada equipamento do laboratório tem o próprio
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
Proximo = Callable[[str], "tuple[str, Valor] | None"]   # GETNEXT: o OID seguinte e o valor (None: fim da MIB)


def proximo_em(oids: list[str], resolver: Callable[[str], "Valor | None"]) -> Proximo:
    """GETNEXT sobre uma lista fixa de OIDs (a MIB do equipamento), com os valores do resolver."""
    ordem = sorted(oids, key=lambda o: tuple(int(x) for x in o.split(".")))
    chaves = [tuple(int(x) for x in o.split(".")) for o in ordem]

    def proximo(oid: str):
        alvo = tuple(int(x) for x in oid.strip(".").split("."))
        for chave, o in zip(chaves, ordem):
            if chave > alvo:
                return o, resolver(o)
        return None
    return proximo


def _varbinds(msg: dict, resolver, proximo: "Proximo | None") -> bytes:
    saida = b""
    for oid, _ in msg["varbinds"]:
        if msg["tipo_pdu"] == snmp.GET_NEXT:
            achado = proximo(oid) if proximo else None
            if achado is None:                       # endOfMibView, com o próprio OID pedido
                saida += snmp.tlv(snmp.SEQUENCIA, snmp.codificar_oid(oid) + snmp.tlv(snmp.FIM_DA_MIB, b""))
                continue
            oid, valor = achado
        else:
            valor = resolver(oid)
        saida += snmp.tlv(snmp.SEQUENCIA, snmp.codificar_oid(oid) + codificar_valor(valor))
    return saida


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


def responder(dados: bytes, comunidade: str, resolver: Callable[[str], Valor | None],
              proximo: Proximo | None = None) -> bytes | None:
    """Monta a resposta a um GET ou GETNEXT. Devolve None para o que um agente real também descartaria."""
    try:
        msg = snmp.decodificar_mensagem(dados)
    except snmp.SnmpError:
        return None
    if msg["tipo_pdu"] not in (snmp.GET_REQUEST, snmp.GET_NEXT) or msg["comunidade"] != comunidade \
            or msg["versao"] not in (0, 1):
        return None
    varbinds = _varbinds(msg, resolver, proximo)
    pdu = snmp.tlv(snmp.GET_RESPONSE, snmp.codificar_inteiro(msg["request_id"]) + snmp.codificar_inteiro(0)
                   + snmp.codificar_inteiro(0) + snmp.tlv(snmp.SEQUENCIA, varbinds))
    return snmp.tlv(snmp.SEQUENCIA, snmp.codificar_inteiro(msg["versao"])
                    + snmp.tlv(snmp.OCTETS, comunidade.encode()) + pdu)


# ---------------- SNMPv3 ----------------
def engine_id_lab(ip: str) -> bytes:
    """engineID no formato da RFC 3411: empresa com o bit alto ligado, formato 4 (texto), texto."""
    return (0x80000000 | 99999).to_bytes(4, "big") + b"" + f"provnoc-{ip}".encode()


def responder_v3(dados: bytes, usuario: UsuarioV3, engine_id: bytes, boots: int, inicio: float,
                 resolver: Callable[[str], Valor | None], proximo: Proximo | None = None) -> bytes | None:
    """Como um snmpd com um único usuário em nível auth: descoberta, verificação e resposta assinada."""
    try:
        m = snmpv3.decodificar_v3(dados)
    except snmp.SnmpError:
        return None
    if m["tipo_pdu"] not in (snmp.GET_REQUEST, snmp.GET_NEXT):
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
    varbinds = _varbinds(m, resolver, proximo)
    pdu = snmpv3.montar_pdu(snmp.GET_RESPONSE, m["request_id"], varbinds)
    return snmpv3.montar_v3(m["msg_id"], snmpv3.FLAG_AUTH, engine_id, boots, tempo, usuario.nome,
                            pdu, chave, usuario.protocolo)


class Agente(threading.Thread):
    """Um agente em ip:porta (porta 0 escolhe uma livre; veja .porta)."""

    def __init__(self, ip: str, porta: int, credencial: "str | UsuarioV3",
                 resolver: Callable[[str], Valor | None], boots: int = 1, proximo: Proximo | None = None):
        super().__init__(daemon=True)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((ip, porta))
        self.sock.settimeout(0.2)
        self.porta = self.sock.getsockname()[1]
        self.credencial, self.resolver, self.proximo = credencial, resolver, proximo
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
                                        self.resolver, self.proximo)
            else:
                resposta = responder(dados, self.credencial, self.resolver, self.proximo)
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


# ---------------- LLDP do laboratório ----------------
def vizinhos_do_lab(equipamentos: list[tuple[str, str | None, str | None]]) -> dict[str, list[tuple]]:
    """equipamentos: (nome, ip, pai). Só quem tem IP fala LLDP (CTOs são passivas).
    Devolve nome -> [(porta local, vizinho, porta do vizinho, ip do vizinho)]: o pai na ether1,
    os filhos a partir da ether2, os dois lados com as mesmas portas."""
    ips = {n: ip for n, ip, _ in equipamentos if ip}
    filhos: dict[str, list[str]] = {}
    for n, ip, pai in sorted(equipamentos):
        if ip and pai in ips:
            filhos.setdefault(pai, []).append(n)
    porta_no_pai = {f: k + 2 for p, fs in filhos.items() for k, f in enumerate(fs)}
    saida: dict[str, list[tuple]] = {}
    for n, ip, pai in sorted(equipamentos):
        if not ip:
            continue
        lista = []
        if pai in ips:
            lista.append((1, pai, f"ether{porta_no_pai[n]}", ips[pai]))
        for f in filhos.get(n, []):
            lista.append((porta_no_pai[f], f, "ether1", ips[f]))
        saida[n] = lista
    return saida


def mib_lldp(vizinhos: list[tuple]) -> dict[str, Valor]:
    """As linhas da LLDP-MIB de um equipamento (lldpLocPortId, lldpRemPortId, lldpRemSysName e o
    endereço de gerência no índice de lldpRemManAddrTable), com timeMark 0 e índice 1."""
    base = "1.0.8802.1.1.2.1"
    mib: dict[str, Valor] = {}
    for porta, nome, porta_viz, ip in vizinhos:
        mib[f"{base}.3.7.1.3.{porta}"] = ("str", f"ether{porta}")
        mib[f"{base}.4.1.1.7.0.{porta}.1"] = ("str", porta_viz)
        mib[f"{base}.4.1.1.9.0.{porta}.1"] = ("str", nome)
        if ip:
            mib[f"{base}.4.2.1.3.0.{porta}.1.1.4.{ip}"] = ("int", 2)
    return mib


def resolver_do_equipamento(nome: str, inicio: float, base_ticks: int = 360000, extra: dict | None = None):
    """Valores de um equipamento do laboratório: uptime, nome, estado das interfaces 1 a 4 e,
    em extra, outras linhas fixas (a LLDP-MIB)."""
    extra = extra or {}

    def resolver(oid: str) -> Valor | None:
        if oid in extra:
            return extra[oid]
        if oid == snmp.SYS_UPTIME:
            return ("ticks", base_ticks + int((time.time() - inicio) * 100))
        if oid == snmp.SYS_NAME:
            return ("str", nome)
        prefixo = snmp.IF_OPER_STATUS + "."
        if oid.startswith(prefixo) and oid[len(prefixo):] in ("1", "2", "3", "4"):
            return ("int", _ler_estado().get(nome, {}).get("if_status", 1))
        return None
    return resolver


def oids_do_equipamento(extra: dict | None = None) -> list[str]:
    """Os OIDs que o agente simulado tem, para o GETNEXT (walk)."""
    return ([snmp.SYS_UPTIME, snmp.SYS_NAME] + [f"{snmp.IF_OPER_STATUS}.{i}" for i in range(1, 5)]
            + list(extra or {}))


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
    from .provedores import principal
    with engine.connect() as conn:
        rede = conn.execute(text(
            "SELECT d.name, host(d.ip) AS ip, p.name AS pai FROM devices d LEFT JOIN devices p ON p.id = d.parent_id "
            "WHERE d.provedor_id = :p"), {"p": principal(conn)}).all()
    alvos = [r for r in rede if r.ip and r.ip.startswith("127.")]
    if not alvos:
        raise SystemExit("Nenhum equipamento com endereço 127.0.0.x. Rode: python -m app.cli lab preparar")
    vizinhos = vizinhos_do_lab([(r.name, r.ip, r.pai) for r in rede])
    inicio, agentes = time.time(), []
    for a in alvos:
        extra = mib_lldp(vizinhos.get(a.name, []))
        resolver = resolver_do_equipamento(a.name, inicio, extra=extra)
        agentes.append(Agente(a.ip, settings.snmp_port, credencial, resolver,
                              proximo=proximo_em(oids_do_equipamento(extra), resolver)))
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