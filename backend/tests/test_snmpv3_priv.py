"""SNMPv3 cifrado (authPriv, AES-128-CFB, RFC 3826).

O AES vem da biblioteca cryptography, que é binária: no Windows de desenvolvimento ela não está
instalada, e os testes que cifram são pulados. Eles rodam no contêiner Linux do agente
(ver README, "SNMPv3 cifrado"), inclusive contra o snmpd do net-snmp.
"""
import os
import socket
import threading
import time

import pytest

from app import snmp, snmpv3
from app.snmpv3 import FLAG_AUTH, FLAG_PRIV, FLAG_REPORTAVEL, UsuarioV3
from app.sondas import amostra_snmp, credencial_snmp

TEM_AES = snmpv3.criptografia_disponivel()
precisa_aes = pytest.mark.skipif(not TEM_AES, reason="biblioteca cryptography não instalada (roda no contêiner Linux)")
USUARIO = UsuarioV3("lab", "senha-do-laboratorio", "SHA-256", "segredo-do-aes-123")
ENGINE = (0x80000000 | 99999).to_bytes(4, "big") + b"\x04provnoc-teste"


# ---------- sem a biblioteca ----------
def test_senha_de_privacidade_curta_ou_protocolo_desconhecido_sao_recusados():
    with pytest.raises(ValueError, match="SNMP_PRIV_PASSWORD"):
        UsuarioV3("lab", "senha-do-laboratorio", "SHA-256", "curta")
    with pytest.raises(ValueError, match="SNMP_PRIV_PROTOCOL"):
        UsuarioV3("lab", "senha-do-laboratorio", "SHA-256", "segredo-do-aes-123", "DES")
    assert UsuarioV3("lab", "senha-do-laboratorio").nivel == "authNoPriv"
    assert "segredo" not in repr(USUARIO)                     # a senha não aparece em log


@pytest.mark.skipif(TEM_AES, reason="só vale onde a cryptography não está instalada")
def test_sem_a_biblioteca_a_criptografia_e_recusada_com_aviso_claro():
    with pytest.raises(ValueError, match="cryptography"):
        credencial_snmp("3", None, "lab", "SHA-256", "senha-do-laboratorio", "segredo-do-aes-123")
    with pytest.raises(snmp.SnmpError, match="cryptography"):
        snmpv3.aes_cfb(b"k" * 16, 0, 0, b"s" * 8, b"dados", cifrar=True)
    # sem senha de privacidade, nada muda (authNoPriv)
    assert not credencial_snmp("3", None, "lab", "SHA-256", "senha-do-laboratorio", "").cifra


# ---------- vetores conhecidos ----------
@precisa_aes
def test_aes_cfb_confere_com_o_vetor_do_nist():
    # NIST SP 800-38A, F.3.13 (CFB128-AES128.Encrypt), bloco 1. O IV do USM é boots | tempo | sal.
    chave = bytes.fromhex("2b7e151628aed2a6abf7158809cf4f3c")
    claro = bytes.fromhex("6bc1bee22e409f96e93d7e117393172a")
    cifrado = snmpv3.aes_cfb(chave, 0x00010203, 0x04050607, bytes.fromhex("08090a0b0c0d0e0f"), claro, cifrar=True)
    assert cifrado.hex() == "3b3fd92eb72dad20333449f8e83cfb4a"
    assert snmpv3.aes_cfb(chave, 0x00010203, 0x04050607, bytes.fromhex("08090a0b0c0d0e0f"), cifrado, cifrar=False) == claro


def test_chave_de_privacidade_usa_a_localizacao_da_rfc_3414():
    # RFC 3414, A.3.2: "maplesyrup", SHA-1, engineID 00..02 -> 6695febc...; o AES-128 usa 16 bytes
    u = UsuarioV3("u", "maplesyrup-longa", "SHA", "maplesyrup-longa")
    ku = snmpv3.chave_mestra("maplesyrup", "SHA")
    kul = snmpv3.localizar(ku, bytes.fromhex("000000000000000000000002"), "SHA")
    assert kul.hex() == "6695febc9288e36282235fc7151f128497b38f3f"
    assert len(snmpv3.chave_priv(u, ENGINE)) == 16


# ---------- mensagem cifrada ----------
def _pedido(oids, sal=b"\x01" * 8, usuario=USUARIO):
    chave = snmpv3.chave_local(usuario, ENGINE)
    priv = (snmpv3.chave_priv(usuario, ENGINE), sal)
    return snmpv3.montar_v3(42, FLAG_AUTH | FLAG_PRIV | FLAG_REPORTAVEL, ENGINE, 3, 1000, usuario.nome,
                            snmpv3.pdu_get(7, oids), chave, usuario.protocolo, priv=priv), chave


@precisa_aes
def test_pdu_vai_cifrado_e_volta_igual():
    pedido, chave = _pedido([snmp.SYS_UPTIME, snmp.SYS_NAME])
    assert snmp.codificar_oid(snmp.SYS_UPTIME) not in pedido          # o OID não aparece na rede
    m = snmpv3.decodificar_v3(pedido)
    assert m["tipo_pdu"] is None and m["priv"] == b"\x01" * 8
    assert snmpv3.assinatura_confere(pedido, m, chave, USUARIO.protocolo)
    aberto = snmpv3.decifrar(m, snmpv3.chave_priv(USUARIO, ENGINE))
    assert aberto["tipo_pdu"] == snmp.GET_REQUEST and aberto["request_id"] == 7
    assert [o for o, _ in aberto["varbinds"]] == [snmp.SYS_UPTIME, snmp.SYS_NAME]


@precisa_aes
def test_enchimento_no_fim_como_o_routeros_e_ignorado():
    """O RouterOS 7 completa o bloco depois do ScopedPDU (ex.: 7 bytes 0x05). O net-snmp ignora;
    aqui também, até um bloco do AES. Mais que isso continua sendo erro de decifragem."""
    escopo = snmp.tlv(snmp.SEQUENCIA, snmp.tlv(snmp.OCTETS, ENGINE) + snmp.tlv(snmp.OCTETS, b"")
                      + snmpv3.pdu_get(7, [snmp.SYS_NAME]))
    chave, sal = snmpv3.chave_priv(USUARIO, ENGINE), b"\x09" * 8

    def mensagem(sobra):
        return {"boots": 3, "tempo": 1000, "priv": sal,
                "cifrado": snmpv3.aes_cfb(chave, 3, 1000, sal, escopo + sobra, cifrar=True)}
    assert snmpv3.decifrar(mensagem(b"\x05" * 7), chave)["request_id"] == 7
    with pytest.raises(snmp.SnmpError, match="decifragem"):
        snmpv3.decifrar(mensagem(b"\x05" * 17), chave)


@precisa_aes
def test_sal_diferente_muda_o_texto_cifrado():
    a, _ = _pedido([snmp.SYS_UPTIME], b"\x01" * 8)
    b, _ = _pedido([snmp.SYS_UPTIME], b"\x02" * 8)
    assert snmpv3.decodificar_v3(a)["cifrado"] != snmpv3.decodificar_v3(b)["cifrado"]


@precisa_aes
def test_texto_cifrado_adulterado_quebra_a_assinatura():
    pedido, chave = _pedido([snmp.SYS_UPTIME])
    adulterado = pedido[:-3] + bytes([pedido[-3] ^ 0xFF]) + pedido[-2:]
    assert not snmpv3.assinatura_confere(adulterado, snmpv3.decodificar_v3(adulterado), chave, USUARIO.protocolo)


@precisa_aes
def test_chave_de_privacidade_errada_nao_abre():
    pedido, _ = _pedido([snmp.SYS_UPTIME, snmp.SYS_NAME, snmp.SYS_UPTIME])
    outra = UsuarioV3("lab", "senha-do-laboratorio", "SHA-256", "outra-senha-do-aes")
    with pytest.raises(snmp.SnmpError):
        snmpv3.decifrar(snmpv3.decodificar_v3(pedido), snmpv3.chave_priv(outra, ENGINE))


# ---------- cliente contra um agente cifrado falso ----------
class AgenteCifrado(threading.Thread):
    """Responde como um snmpd com um usuário authPriv. em_claro=True responde sem cifrar (ataque de rebaixamento)."""

    def __init__(self, em_claro=False):
        super().__init__(daemon=True)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.porta = self.sock.getsockname()[1]
        self.em_claro = em_claro
        self.inicio = time.monotonic()
        self.pedidos = []

    def run(self):
        while True:
            try:
                dados, de = self.sock.recvfrom(65535)
            except OSError:
                return
            self.pedidos.append(dados)
            m = snmpv3.decodificar_v3(dados)
            tempo = int(time.monotonic() - self.inicio) + 500
            if not m["engine_id"]:                                  # descoberta
                vb = snmp.tlv(snmp.SEQUENCIA, snmp.codificar_oid(snmpv3.ENGINE_DESCONHECIDO)
                              + snmp.codificar_sem_sinal(snmp.COUNTER32, 1))
                pdu = snmpv3.montar_pdu(snmp.REPORT, m["request_id"], vb)
                self.sock.sendto(snmpv3.montar_v3(m["msg_id"], 0, ENGINE, 3, tempo, b"", pdu), de)
                continue
            chave = snmpv3.chave_local(USUARIO, ENGINE)
            assert snmpv3.assinatura_confere(dados, m, chave, USUARIO.protocolo)
            aberto = snmpv3.decifrar(m, snmpv3.chave_priv(USUARIO, ENGINE))
            vbs = b"".join(snmp.tlv(snmp.SEQUENCIA, snmp.codificar_oid(o)
                                    + snmp.codificar_sem_sinal(snmp.TIMETICKS, 987654)) for o, _ in aberto["varbinds"])
            pdu = snmpv3.montar_pdu(snmp.GET_RESPONSE, aberto["request_id"], vbs)
            if self.em_claro:
                resp = snmpv3.montar_v3(m["msg_id"], FLAG_AUTH, ENGINE, 3, tempo, USUARIO.nome, pdu, chave, USUARIO.protocolo)
            else:
                resp = snmpv3.montar_v3(m["msg_id"], FLAG_AUTH | FLAG_PRIV, ENGINE, 3, tempo, USUARIO.nome, pdu, chave,
                                        USUARIO.protocolo, priv=(snmpv3.chave_priv(USUARIO, ENGINE), os.urandom(8)))
            self.sock.sendto(resp, de)


@pytest.fixture
def agente_cifrado():
    snmpv3._motores.clear()
    a = AgenteCifrado()
    a.start()
    yield a
    a.sock.close()


@precisa_aes
def test_cliente_le_o_agente_cifrado(agente_cifrado):
    valores, rtt = snmpv3.get("127.0.0.1", [snmp.SYS_UPTIME], USUARIO, agente_cifrado.porta, 2.0)
    assert valores == {snmp.SYS_UPTIME: 987654} and rtt > 0
    get_cifrado = agente_cifrado.pedidos[-1]
    assert snmpv3.decodificar_v3(get_cifrado)["flags"] & FLAG_PRIV
    assert snmp.codificar_oid(snmp.SYS_UPTIME) not in get_cifrado


@precisa_aes
def test_agente_coletor_le_com_a_credencial_cifrada(agente_cifrado):
    """O caminho do agente: variáveis de ambiente -> credencial -> amostra SNMP."""
    cred = credencial_snmp("3", None, "lab", "sha-256", "senha-do-laboratorio", "segredo-do-aes-123", "aes")
    assert cred.cifra and cred.nivel == "authPriv"
    amostra = amostra_snmp("127.0.0.1", None, cred, agente_cifrado.porta, 2.0)
    assert amostra["uptime_s"] == 9876


@precisa_aes
def test_resposta_em_claro_a_um_pedido_cifrado_e_descartada():
    snmpv3._motores.clear()
    a = AgenteCifrado(em_claro=True)
    a.start()
    try:
        with pytest.raises(snmp.SnmpError):
            snmpv3.get("127.0.0.1", [snmp.SYS_UPTIME], USUARIO, a.porta, 0.5)
    finally:
        a.sock.close()


# ---------- snmpd do net-snmp (contêiner; ver README) ----------
SNMPD = os.environ.get("PROVNOC_SNMPD_PRIV", "")          # host:porta


def _snmpd():
    host, _, porta = SNMPD.partition(":")
    return socket.gethostbyname(host), int(porta or 161)


@pytest.mark.skipif(not (TEM_AES and SNMPD), reason="defina PROVNOC_SNMPD_PRIV (snmpd com usuário authPriv) e instale cryptography")
def test_contra_o_snmpd_do_net_snmp():
    ip, porta = _snmpd()
    snmpv3._motores.clear()
    certo = UsuarioV3("provnocpriv", "senha-de-teste-256", "SHA-256", "senha-do-aes-teste")
    valores, _ = snmp.get(ip, [snmp.SYS_NAME, snmp.SYS_UPTIME], certo, porta, 3.0)
    assert valores[snmp.SYS_NAME] == "OLT-DOCKER" and valores[snmp.SYS_UPTIME] > 0
    # senha do AES errada: o snmpd não consegue decifrar e descarta o pedido, sem avisar
    errado = UsuarioV3("provnocpriv", "senha-de-teste-256", "SHA-256", "senha-do-aes-errada")
    with pytest.raises(snmp.SnmpError, match="senha de privacidade errada"):
        snmp.get(ip, [snmp.SYS_NAME], errado, porta, 1.0)
    # o usuário exige criptografia: pedir só com autenticação é recusado
    sem_priv = UsuarioV3("provnocpriv", "senha-de-teste-256", "SHA-256")
    with pytest.raises(snmp.SnmpError, match="acesso negado"):
        snmp.get(ip, [snmp.SYS_NAME], sem_priv, porta, 3.0)
