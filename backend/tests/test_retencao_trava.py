import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db import engine
from app.locks import trava
from app.retention import limpar

MARCA = -424242   # uptime_s impossível, só para achar e apagar as linhas deste teste


@pytest.fixture
def equipamento():
    try:
        with engine.connect() as conn:
            dev = conn.execute(text("SELECT id FROM devices ORDER BY name LIMIT 1")).scalar()
    except SQLAlchemyError:
        pytest.skip("banco indisponível ou migração não aplicada")
    if dev is None:
        pytest.skip("rode simulator/seed.py antes")
    yield str(dev)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM measurements WHERE uptime_s = :m"), {"m": MARCA})
        conn.execute(text("DELETE FROM audit_log WHERE action = 'retencao' AND username = 'sistema' "
                          "AND at > now() - interval '5 minutes'"))


def _medicao(dev: str, dias_atras: int) -> None:
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO measurements (device_id, at, ok, uptime_s) "
            "VALUES (CAST(:d AS uuid), now() - make_interval(days => :n), true, :m)"),
            {"d": dev, "n": dias_atras, "m": MARCA})


def _restantes() -> list[int]:
    with engine.connect() as conn:
        return sorted(conn.execute(text(
            "SELECT extract(day FROM now() - at)::int FROM measurements WHERE uptime_s = :m"),
            {"m": MARCA}).scalars())


# ---------- retenção ----------
def test_limpeza_apaga_so_o_que_passou_do_prazo(equipamento):
    for dias in (0, 29, 31, 90):
        _medicao(equipamento, dias)
    assert limpar(engine, 30) >= 2
    assert _restantes() == [0, 29]


def test_retencao_zero_nao_apaga_nada(equipamento):
    _medicao(equipamento, 400)
    assert limpar(engine, 0) == 0
    assert _restantes() == [400]


def test_retencao_negativa_e_recusada():
    with pytest.raises(ValueError):
        limpar(engine, -1)


def test_limpeza_fica_registrada_na_auditoria(equipamento):
    _medicao(equipamento, 60)
    limpar(engine, 30)
    with engine.connect() as conn:
        n = conn.execute(text("SELECT count(*) FROM audit_log WHERE action = 'retencao' "
                              "AND at > now() - interval '1 minute'")).scalar()
    assert n >= 1


# ---------- trava ----------
def test_trava_e_exclusiva_e_liberada_ao_sair(equipamento):
    with trava(engine, "ciclo") as primeiro:
        assert primeiro
        with trava(engine, "ciclo") as segundo:
            assert not segundo, "duas conexões não podem rodar o ciclo ao mesmo tempo"
        with trava(engine, "limpeza") as outra:
            assert outra, "travas diferentes não se bloqueiam"
    with trava(engine, "ciclo") as depois:
        assert depois


def test_trava_e_liberada_mesmo_com_erro(equipamento):
    with pytest.raises(RuntimeError):
        with trava(engine, "ciclo") as consegui:
            assert consegui
            raise RuntimeError("ciclo quebrou")
    with trava(engine, "ciclo") as consegui:
        assert consegui
