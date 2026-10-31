import random

import pytest
from pydantic import ValidationError

from app import snmp, snmpsim, snmpv3
from app.config import Settings
from app.snmpsim import Agente
from app.sondas import amostra_snmp, credencial_snmp
from app.snmpv3 import UsuarioV3

# Capturados do net-snmp 5.9.4 (snmpd em contêiner Alpine), usuário provnoc256 / SHA-256,
# senha "senha-de-teste-256". REPORT: resposta à descoberta. PEDIDO: GET assinado por este
# cliente e aceito pelo snmpd. RESPOSTA: a resposta assinada do snmpd (sysName = OLT-DOCKER).
ENGINE_NET_SNMP = bytes.fromhex("80001f88803f6d2e01cf10e46a00000000")
REPORT_NET_SNMP = bytes.fromhex(
    "30710201033011020402dc28a6020300ffe30401000201030421301f041180001f88803f6d2e01cf10e46a0000"
    "00000201010201180400040004003036041180001f88803f6d2e01cf10e46a000000000400a81f020427997670"
    "0201000201003011300f060a2b060106030f01010400410102")
PEDIDO_ACEITO = bytes.fromhex(
    "308190020103301102040106dd88020300ffe304010502010304433041041180001f88803f6d2e01cf10e46a00"
    "000000020101020118040a70726f766e6f63323536041842ecb9f6052c8adc8e2813f60b82be748a47a7b41188"
    "ed6204003033041180001f88803f6d2e01cf10e46a000000000400a01c0204709d0f5f020100020100300e300c"
    "06082b060102010105000500")
RESPOSTA_NET_SNMP = bytes.fromhex(
    "30819a020103301102040106dd88020300ffe304010102010304433041041180001f88803f6d2e01cf10e46a00"
    "000000020101020118040a70726f766e6f633235360418ee35a0c285c350fcd283f22b96c320c20faecd618df5"
    "a2bc0400303d041180001f88803f6d2e01cf10e46a000000000400a2260204709d0f5f0201000201003018301606"
    "082b06010201010500040a4f4c542d444f434b4552")
USUARIO_NET_SNMP = UsuarioV3("provnoc256", "senha-de-teste-256", "SHA-256")

USUARIO = UsuarioV3("lab", "senha-do-laboratorio", "SHA-256")
VALORES = {snmp.SYS_NAME: ("str", "OLT-02"), snmp.SYS_UPTIME: ("ticks", 123456),
           snmp.IF_OPER_STATUS + ".1": ("int", 2)}


@pytest.fixture(autouse=True)
def sem_cache_de_motores():
    snmpv3._motores.clear()
    yield
    snmpv3._motores.clear()


@pytest.fixture
def agente():
    ag = Agente("127.0.0.1", 0, USUARIO, VALORES.get)
    ag.start()
    yield ag
    ag.parar()


# ---------- chaves (RFC 3414, A.3.2) ----------
def test_chave_do_vetor_oficial_da_rfc():
    ku = snmpv3.chave_mestra("maplesyrup", "SHA")
    assert ku.hex() == "9fb5cc0381497b3793528939ff788d5d79145211"
    kul = snmpv3.localizar(ku, bytes.fromhex("000000000000000000000002"), "SHA")
    assert kul.hex() == "6695febc9288e36282235fc7151f128497b38f3f"


def test_chave_muda_com_o_equipamento():
    assert snmpv3.chave_local(USUARIO, b"\x80\x00\x00\x01\x01") != snmpv3.chave_local(USUARIO, b"\x80\x00\x00\x01\x02")


@pytest.mark.parametrize("kwargs", [dict(nome="", senha="x" * 12), dict(nome="u" * 33, senha="x" * 12),
                                    dict(nome="u", senha="curta"), dict(nome="u", senha="x" * 12, protocolo="MD5")])
def test_usuario_invalido_e_recusado(kwargs):
    with pytest.raises(ValueError):
        UsuarioV3(**kwargs)


def test_senha_nao_aparece_no_repr():
    assert "senha-do-laboratorio" not in repr(USUARIO)


# ---------- pacotes reais do net-snmp ----------
def test_decodifica_a_descoberta_do_snmpd():
    m = snmpv3.decodificar_v3(REPORT_NET_SNMP)
    assert m["tipo_pdu"] == snmp.REPORT and m["engine_id"] == ENGINE_NET_SNMP and m["boots"] == 1
    assert m["varbinds"][0][0] == snmpv3.ENGINE_DESCONHECIDO


def test_confere_a_assinatura_da_resposta_do_snmpd():
    m = snmpv3.decodificar_v3(RESPOSTA_NET_SNMP)
    chave = snmpv3.chave_local(USUARIO_NET_SNMP, m["engine_id"])
    assert m["tipo_pdu"] == snmp.GET_RESPONSE and dict(m["varbinds"]) == {snmp.SYS_NAME: "OLT-DOCKER"}
    assert snmpv3.assinatura_confere(RESPOSTA_NET_SNMP, m, chave, "SHA-256")
    errada = snmpv3.chave_local(UsuarioV3("provnoc256", "outra-senha-qualquer", "SHA-256"), m["engine_id"])
    assert not snmpv3.assinatura_confere(RESPOSTA_NET_SNMP, m, errada, "SHA-256")
    adulterada = RESPOSTA_NET_SNMP[:-1] + b"X"   # troca a última letra de "OLT-DOCKER"
    assert not snmpv3.assinatura_confere(adulterada, snmpv3.decodificar_v3(adulterada), chave, "SHA-256")


def test_o_pedido_aceito_pelo_snmpd_e_reproduzido_byte_a_byte():
    m = snmpv3.decodificar_v3(PEDIDO_ACEITO)
    refeito = snmpv3.montar_v3(m["msg_id"], m["flags"], m["engine_id"], m["boots"], m["tempo"],
                               "provnoc256", snmpv3.pdu_get(m["request_id"], [snmp.SYS_NAME]),
                               snmpv3.chave_local(USUARIO_NET_SNMP, m["engine_id"]), "SHA-256")
    assert refeito == PEDIDO_ACEITO


def test_mensagens_adulteradas_so_levantam_snmperror():
    rng = random.Random(4321)
    amostras = [bytes(rng.randrange(256) for _ in range(rng.randrange(0, 120))) for _ in range(1000)]
    for base in (RESPOSTA_NET_SNMP, REPORT_NET_SNMP, PEDIDO_ACEITO):
        for _ in range(1000):
            b = bytearray(base)
            for _ in range(rng.randrange(1, 4)):
                b[rng.randrange(len(b))] = rng.randrange(256)
            amostras.append(bytes(b))
        amostras += [base[:i] for i in range(len(base))]
    for dados in amostras:
        try:
            snmpv3.decodificar_v3(dados)
        except snmp.SnmpError:
            pass


def test_mensagem_marcada_como_cifrada_sem_texto_cifrado_e_recusada():
    m = bytearray(RESPOSTA_NET_SNMP)
    pos = RESPOSTA_NET_SNMP.index(bytes.fromhex("040101"))   # msgFlags = auth
    m[pos + 2] = 0x03                                          # auth + priv
    with pytest.raises(snmp.SnmpError, match="encryptedPDU"):        # o ScopedPDU veio em claro
        snmpv3.decodificar_v3(bytes(m))


# ---------- cliente e agente simulado ----------
def test_get_autenticado(agente):
    valores, rtt = snmp.get("127.0.0.1", list(VALORES), USUARIO, agente.porta, 2.0)
    assert valores == {snmp.SYS_NAME: "OLT-02", snmp.SYS_UPTIME: 123456, snmp.IF_OPER_STATUS + ".1": 2}
    assert rtt > 0


@pytest.mark.parametrize("usuario, motivo", [
    (UsuarioV3("lab", "senha-errada-123", "SHA-256"), "senha"),
    (UsuarioV3("lab", "senha-do-laboratorio", "SHA"), "senha"),
    (UsuarioV3("outro", "senha-do-laboratorio", "SHA-256"), "usuário desconhecido"),
])
def test_credencial_errada_e_recusada_com_motivo(agente, usuario, motivo):
    with pytest.raises(snmp.SnmpError, match=motivo):
        snmp.get("127.0.0.1", [snmp.SYS_NAME], usuario, agente.porta, 2.0)


def test_resposta_adulterada_e_descartada(agente, monkeypatch):
    original = snmpsim.responder_v3

    def adulterar(*a, **k):
        r = original(*a, **k)
        m = snmpv3.decodificar_v3(r)
        if m["tipo_pdu"] == snmp.GET_RESPONSE:
            return r[:-1] + bytes([r[-1] ^ 0x01])   # muda o valor sem refazer a assinatura
        return r
    monkeypatch.setattr(snmpsim, "responder_v3", adulterar)
    with pytest.raises(snmp.SnmpTimeout):
        snmp.get("127.0.0.1", [snmp.SYS_NAME], USUARIO, agente.porta, 1.0)


def test_agente_reiniciado_e_ressincronizado(agente):
    snmp.get("127.0.0.1", [snmp.SYS_NAME], USUARIO, agente.porta, 2.0)
    agente.boots = 2                       # reinício: o contador de boots sobe
    valores, _ = snmp.get("127.0.0.1", [snmp.SYS_NAME], USUARIO, agente.porta, 2.0)
    assert valores[snmp.SYS_NAME] == "OLT-02"
    assert snmpv3._motores[("127.0.0.1", agente.porta)].boots == 2


def test_equipamento_trocado_e_redescoberto(agente):
    snmpv3._motores[("127.0.0.1", agente.porta)] = snmpv3.Motor(b"\x80\x00\x00\x09\x09", 1, 10, 0)
    valores, _ = snmp.get("127.0.0.1", [snmp.SYS_NAME], USUARIO, agente.porta, 2.0)
    assert valores[snmp.SYS_NAME] == "OLT-02"
    assert snmpv3._motores[("127.0.0.1", agente.porta)].engine_id == agente.engine_id


def test_v2c_nao_responde_a_agente_v3(agente):
    with pytest.raises(snmp.SnmpTimeout):
        snmp.get("127.0.0.1", [snmp.SYS_NAME], "comunidade-de-teste-1", agente.porta, 0.5)


def test_amostra_do_coletor_em_v3(agente):
    assert amostra_snmp("127.0.0.1", 1, USUARIO, agente.porta, 2.0)["if_status"] == 2


# ---------- configuração ----------
BASE = dict(database_url="postgresql+pg8000://u:p@localhost/db", jwt_secret="x" * 32)


@pytest.fixture
def isolado(monkeypatch):
    for nome in ("SNMP_COMMUNITY", "SNMP_VERSION", "SNMP_USER", "SNMP_AUTH_PROTOCOL", "SNMP_AUTH_PASSWORD"):
        monkeypatch.delenv(nome, raising=False)


def test_config_v3(isolado):
    s = Settings(_env_file=None, **BASE, snmp_version="3", snmp_user="coletor",
                 snmp_auth_password="senha-longa-de-teste")
    assert s.credencial_snmp == UsuarioV3("coletor", "senha-longa-de-teste", "SHA-256")
    assert "senha-longa-de-teste" not in repr(s)


@pytest.mark.parametrize("campos", [dict(snmp_version="3"), dict(snmp_version="3", snmp_user="c"),
                                    dict(snmp_version="3", snmp_user="c", snmp_auth_password="curta"),
                                    dict(snmp_version="1")])
def test_config_v3_incompleta_e_recusada_na_partida(isolado, campos):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **BASE, **campos)


def test_credencial_do_agente_remoto():
    assert credencial_snmp(None) is None
    assert credencial_snmp("2c", "uma-comunidade-longa") == "uma-comunidade-longa"
    assert credencial_snmp("3", usuario="c", protocolo="sha", senha="senha-longa-de-teste").protocolo == "SHA"
    for ruim in (("3",), ("3", None, "c"), ("4", "uma-comunidade-longa")):
        with pytest.raises(ValueError):
            credencial_snmp(*ruim)


# ---------- snmpd real (opcional: contêiner provnoc-snmpd, ver README) ----------
def _snmpd_no_ar() -> bool:
    try:
        snmpv3.descobrir("127.0.0.1", 1161, 0.5)
        return True
    except snmp.SnmpError:
        return False


@pytest.mark.skipif(not _snmpd_no_ar(), reason="snmpd do net-snmp não está no ar em 127.0.0.1:1161")
@pytest.mark.parametrize("usuario", [USUARIO_NET_SNMP, UsuarioV3("provnocsha", "senha-de-teste-sha1", "SHA")])
def test_contra_o_snmpd_real(usuario):
    valores, _ = snmp.get("127.0.0.1", [snmp.SYS_NAME, snmp.SYS_UPTIME], usuario, 1161, 3.0)
    assert valores[snmp.SYS_NAME] == "OLT-DOCKER" and valores[snmp.SYS_UPTIME] > 0
    with pytest.raises(snmp.SnmpError, match="senha"):
        snmp.get("127.0.0.1", [snmp.SYS_NAME], UsuarioV3(usuario.nome, "senha-errada-123", usuario.protocolo),
                 1161, 3.0)
