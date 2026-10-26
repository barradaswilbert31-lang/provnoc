import random
import socket
import threading

import pytest

from app import snmp
from app.snmpsim import Agente, responder

COMUNIDADE = "comunidade-de-teste-1"

# Pedido gerado pelo snmpget (net-snmp 5.9) e resposta do snmpd, capturados de verdade.
PEDIDO_NET_SNMP = bytes.fromhex(
    "30440201010411636f6d756e69646164652d7265616c2d31a02c02043bf1cdc9020100020100"
    "301e300c06082b060102010103000500300e060a2b0601020102020108010500")
RESPOSTA_NET_SNMP = bytes.fromhex(
    "305f02010104147365677265646f2d64652d74657374652d313233a2440204012345670201000201003036"
    "301506082b0601020101050004094f4c542d5445535445300f060a2b060102010202010801020101300c06"
    "082b06010201636300" "8000")


def resolver(oid):
    return {snmp.SYS_UPTIME: ("ticks", 123456), snmp.SYS_NAME: ("str", "OLT-02"),
            snmp.IF_OPER_STATUS + ".1": ("int", 1), snmp.IF_OPER_STATUS + ".2": ("int", 2)}.get(oid)


@pytest.fixture
def agente():
    ag = Agente("127.0.0.1", 0, COMUNIDADE, resolver)
    ag.start()
    yield ag
    ag.parar()


# ---------- codificação ----------
def test_oid_conhecido_e_ida_e_volta():
    assert snmp.codificar_oid("1.3.6.1.2.1.1.3.0") == bytes.fromhex("06082b06010201010300")
    for oid in ["1.3.6.1.2.1.1.3.0", "1.3.6.1.4.1.9999.1", "1.3.6.1.4.1.2021.10.1.3.1", "2.100.3"]:
        _, corpo, _ = snmp.ler_tlv(snmp.codificar_oid(oid), 0)
        assert snmp.decodificar_oid(corpo) == oid


@pytest.mark.parametrize("oid", ["", "1", "x.y", "3.1.2", "1.40.2", "1.3.-6"])
def test_oid_invalido_e_rejeitado(oid):
    with pytest.raises(snmp.SnmpError):
        snmp.codificar_oid(oid)


@pytest.mark.parametrize("n", [0, 1, 127, 128, 255, 256, -1, -128, -129, 2**31 - 1, -2**31])
def test_inteiros_com_sinal(n):
    _, corpo, _ = snmp.ler_tlv(snmp.codificar_inteiro(n), 0)
    assert snmp._inteiro(corpo) == n


@pytest.mark.parametrize("n", [0, 127, 128, 255, 2**32 - 1, 2**63, 2**64 - 1])
def test_inteiros_sem_sinal(n):
    _, corpo, _ = snmp.ler_tlv(snmp.codificar_sem_sinal(snmp.COUNTER64, n), 0)
    assert snmp._sem_sinal(corpo) == n


def test_tamanhos_longos():
    for tam in (127, 128, 255, 256, 70000):
        _, corpo, fim = snmp.ler_tlv(snmp.tlv(snmp.OCTETS, b"a" * tam), 0)
        assert len(corpo) == tam


# ---------- contra o net-snmp real ----------
def test_meu_pedido_e_identico_ao_do_snmpget():
    msg = snmp.decodificar_mensagem(PEDIDO_NET_SNMP)
    assert msg["tipo_pdu"] == snmp.GET_REQUEST and msg["comunidade"] == "comunidade-real-1"
    igual = snmp.montar_get(msg["request_id"], "comunidade-real-1",
                            [snmp.SYS_UPTIME, snmp.IF_OPER_STATUS + ".1"])
    assert igual == PEDIDO_NET_SNMP


def test_decodifica_resposta_real_do_snmpd():
    msg = snmp.decodificar_mensagem(RESPOSTA_NET_SNMP)
    assert msg["request_id"] == 0x1234567 and msg["erro"] == 0
    assert msg["varbinds"] == [("1.3.6.1.2.1.1.5.0", "OLT-TESTE"),
                               ("1.3.6.1.2.1.2.2.1.8.1", 1),
                               ("1.3.6.1.2.1.99.99.0", None)]


# ---------- robustez ----------
def test_lixo_e_mensagens_adulteradas_so_levantam_snmperror():
    rng = random.Random(1234)
    base = RESPOSTA_NET_SNMP
    amostras = [bytes(rng.randrange(256) for _ in range(rng.randrange(0, 80))) for _ in range(1500)]
    for _ in range(1500):
        b = bytearray(base)
        for _ in range(rng.randrange(1, 4)):
            b[rng.randrange(len(b))] = rng.randrange(256)
        amostras.append(bytes(b))
    amostras += [base[:i] for i in range(len(base))]
    for dados in amostras:
        try:
            snmp.decodificar_mensagem(dados)
        except snmp.SnmpError:
            pass


@pytest.mark.parametrize("dados", [b"", b"\x30", b"\x30\x80", b"\x30\x84\xff\xff\xff\xff",
                                   b"\x30\x03\x02\x01", b"\x04\x00"])
def test_estruturas_malformadas(dados):
    with pytest.raises(snmp.SnmpError):
        snmp.decodificar_mensagem(dados)


# ---------- cliente e agente simulado (UDP em loopback) ----------
def test_get_devolve_valores_e_tempo(agente):
    valores, rtt = snmp.get("127.0.0.1", [snmp.SYS_UPTIME, snmp.SYS_NAME, snmp.IF_OPER_STATUS + ".2",
                                          "1.3.6.1.2.1.99.99.0"], COMUNIDADE, agente.porta)
    assert valores == {snmp.SYS_UPTIME: 123456, snmp.SYS_NAME: "OLT-02",
                       snmp.IF_OPER_STATUS + ".2": 2, "1.3.6.1.2.1.99.99.0": None}
    assert 0 < rtt < 500


def test_comunidade_errada_nao_recebe_resposta(agente):
    with pytest.raises(snmp.SnmpTimeout):
        snmp.get("127.0.0.1", [snmp.SYS_UPTIME], "comunidade-errada-1", agente.porta, timeout=0.4)


def test_porta_sem_agente_falha_sem_travar():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        porta_livre = s.getsockname()[1]
    with pytest.raises(snmp.SnmpTimeout):
        snmp.get("127.0.0.1", [snmp.SYS_UPTIME], COMUNIDADE, porta_livre, timeout=0.4)


def test_agente_ignora_lixo_e_continua_respondendo(agente):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        for lixo in (b"", b"\x00" * 10, b"GET / HTTP/1.1\r\n\r\n", RESPOSTA_NET_SNMP):
            s.sendto(lixo, ("127.0.0.1", agente.porta))
    valores, _ = snmp.get("127.0.0.1", [snmp.SYS_NAME], COMUNIDADE, agente.porta)
    assert valores[snmp.SYS_NAME] == "OLT-02"


def test_cliente_ignora_resposta_com_request_id_errado():
    """Um servidor malicioso que responde com outro request-id não engana o cliente."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    srv.bind(("127.0.0.1", 0))
    porta = srv.getsockname()[1]

    def falso():
        dados, origem = srv.recvfrom(65535)
        id_certo = snmp.decodificar_mensagem(dados)["request_id"]
        pedido_errado = snmp.montar_get((id_certo + 1) & 0x7FFFFFFF, COMUNIDADE, [snmp.SYS_NAME])
        srv.sendto(responder(pedido_errado, COMUNIDADE, resolver), origem)
    t = threading.Thread(target=falso, daemon=True)
    t.start()
    with pytest.raises(snmp.SnmpTimeout):
        snmp.get("127.0.0.1", [snmp.SYS_NAME], COMUNIDADE, porta, timeout=0.5)
    t.join(timeout=2)
    srv.close()


def test_limite_de_oids():
    with pytest.raises(snmp.SnmpError):
        snmp.get("127.0.0.1", [], COMUNIDADE)
    with pytest.raises(snmp.SnmpError):
        snmp.get("127.0.0.1", [snmp.SYS_UPTIME] * 21, COMUNIDADE)