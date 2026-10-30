import pytest
from pydantic import ValidationError

from app.config import Settings

BASE = dict(database_url="postgresql+pg8000://u:p@localhost/db", jwt_secret="x" * 32)


@pytest.fixture(autouse=True)
def sem_snmp_no_ambiente(monkeypatch):
    """Isola o teste do .env e das variáveis de ambiente de quem está desenvolvendo."""
    for nome in ("SNMP_COMMUNITY", "SNMP_PORT", "SNMP_TIMEOUT", "SNMP_VERSION", "SNMP_USER",
                 "SNMP_AUTH_PROTOCOL", "SNMP_AUTH_PASSWORD"):
        monkeypatch.delenv(nome, raising=False)


def nova(**campos):
    return Settings(_env_file=None, **BASE, **campos)


@pytest.mark.parametrize("fraca", ["public", "PUBLIC", "private", "curta", "abcdefghijk"])
def test_comunidade_fraca_e_recusada(fraca):
    with pytest.raises(ValidationError):
        nova(snmp_community=fraca)


def test_comunidade_vazia_desliga_o_snmp_e_forte_e_aceita():
    assert nova(snmp_community="").snmp_community is None
    assert nova().snmp_community is None
    assert nova(snmp_community="uma-comunidade-longa-1").snmp_community == "uma-comunidade-longa-1"


def test_valores_padrao_do_snmp():
    s = nova()
    assert (s.snmp_port, s.snmp_timeout) == (161, 1.0)


@pytest.mark.parametrize("porta", [0, 70000])
def test_porta_invalida(porta):
    with pytest.raises(ValidationError):
        nova(snmp_port=porta)