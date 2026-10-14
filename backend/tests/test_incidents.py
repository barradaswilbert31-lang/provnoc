import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.correlation import fail
from app.db import engine
from app.incidents import sync_incidents
from app.repository import load_rede, restore_all, save_status


def _limpar():
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))


@pytest.fixture(autouse=True)
def ambiente():
    try:
        restore_all(engine)
        _limpar()
        n = len(load_rede(engine))
    except SQLAlchemyError:
        pytest.skip("banco indisponível ou migração não aplicada")
    if n != 18:
        pytest.skip("rode simulator/seed.py antes")
    yield
    restore_all(engine)
    _limpar()


def queda(nome):
    rede = load_rede(engine)
    fail(rede, nome)
    save_status(engine, rede)


def incidentes():
    with engine.connect() as conn:
        return conn.execute(text(
            "SELECT i.id, d.name AS root, i.status, i.priority, i.clients, "
            "i.suppressed_count, i.merged_into_id, i.resolved_at "
            "FROM incidents i JOIN devices d ON d.id = i.root_device_id ORDER BY i.id"
        )).all()


def test_queda_abre_um_incidente_com_linha_do_tempo():
    queda("OLT-02")
    sync_incidents(engine)
    [inc] = incidentes()
    assert (inc.root, inc.status, inc.priority, inc.clients, inc.suppressed_count) == \
        ("OLT-02", "open", "Crítica", 240, 4)
    with engine.connect() as conn:
        n = conn.execute(text("SELECT count(*) FROM incident_events")).scalar_one()
    assert n >= 4


def test_sincronizar_de_novo_nao_duplica():
    queda("OLT-02")
    sync_incidents(engine)
    sync_incidents(engine)
    assert len(incidentes()) == 1


def test_pai_cai_depois_une_o_incidente_do_filho():
    queda("CTO-05")
    sync_incidents(engine)
    queda("OLT-02")
    sync_incidents(engine)
    filho, pai = incidentes()
    assert (filho.root, filho.status, filho.merged_into_id) == ("CTO-05", "merged", pai.id)
    assert (pai.root, pai.status, pai.clients) == ("OLT-02", "open", 240)


def test_recuperacao_resolve_o_incidente():
    queda("OLT-02")
    sync_incidents(engine)
    restore_all(engine)
    sync_incidents(engine)
    [inc] = incidentes()
    assert inc.status == "resolved" and inc.resolved_at is not None