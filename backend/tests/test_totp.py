"""TOTP contra os vetores oficiais das RFCs 4226 (HOTP) e 6238 (TOTP)."""
import base64

import pytest

from app import totp

SEMENTE = b"12345678901234567890"           # chave dos apêndices das duas RFCs
SEGREDO = base64.b32encode(SEMENTE).decode()


@pytest.mark.parametrize("contador, esperado", list(enumerate(
    ["755224", "287082", "359152", "969429", "338314", "254676", "287922", "162583", "399871", "520489"])))
def test_hotp_rfc4226_apendice_d(contador, esperado):
    assert totp.hotp(SEMENTE, contador) == esperado


@pytest.mark.parametrize("instante, esperado", [
    (59, "94287082"), (1111111109, "07081804"), (1111111111, "14050471"),
    (1234567890, "89005924"), (2000000000, "69279037"), (20000000000, "65353130")])
def test_totp_rfc6238_apendice_b_sha1(instante, esperado):
    assert totp.hotp(SEMENTE, instante // 30, digitos=8) == esperado


def test_codigo_de_6_digitos_e_o_final_do_de_8():
    assert totp.codigo(SEGREDO, agora=59) == "287082"


def test_aceita_o_intervalo_vizinho_e_recusa_os_mais_distantes():
    agora = 1_000_000_000
    for desvio, aceita in [(-60, False), (-30, True), (0, True), (30, True), (60, False)]:
        c = totp.codigo(SEGREDO, agora=agora + desvio)
        assert (totp.verificar(SEGREDO, c, agora=agora) is not None) is aceita, desvio


def test_codigo_ja_usado_e_recusado():
    agora = 1_000_000_000
    c = totp.codigo(SEGREDO, agora=agora)
    passo = totp.verificar(SEGREDO, c, agora=agora)
    assert passo == agora // 30
    assert totp.verificar(SEGREDO, c, ultimo_passo=passo, agora=agora) is None


@pytest.mark.parametrize("ruim", ["", "12345", "1234567", "abcdef", "12 34 5x"])
def test_formato_invalido(ruim):
    assert totp.verificar(SEGREDO, ruim, agora=59) is None


def test_espacos_sao_ignorados():
    assert totp.verificar(SEGREDO, "287 082", agora=59) is not None


def test_segredo_novo_tem_160_bits_em_base32():
    s = totp.gerar_segredo()
    assert len(s) == 32 and len(base64.b32decode(s)) == 20
    assert totp.gerar_segredo() != s


def test_uri_para_o_app():
    u = totp.uri("JBSWY3DPEHPK3PXP", "noc1")
    assert u.startswith("otpauth://totp/ProvNOC%3Anoc1?")
    assert "secret=JBSWY3DPEHPK3PXP" in u and "issuer=ProvNOC" in u and "digits=6" in u and "period=30" in u


def test_qr_code_em_svg():
    qr = totp.qr_svg(totp.uri("JBSWY3DPEHPK3PXP", "noc1"))
    assert qr.startswith("data:image/svg+xml;base64,")
    svg = base64.b64decode(qr.split(",", 1)[1]).decode()
    assert "<svg" in svg and "<path" in svg and "<script" not in svg


def test_sem_o_pacote_qrcode_a_tela_usa_so_a_chave(monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "qrcode", None)      # simula o pacote ausente
    assert totp.qr_svg("otpauth://totp/x?secret=A") is None


def test_codigos_de_recuperacao():
    codigos = totp.gerar_recuperacao()
    assert len(codigos) == 8 and len(set(codigos)) == 8
    assert all(len(c) == 9 and c[4] == "-" for c in codigos)
    # digitado com maiúsculas e espaço, o código ainda confere
    assert totp.hash_recuperacao("ABCD EFGH") == totp.hash_recuperacao("abcd-efgh")
