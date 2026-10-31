import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.cycle import DOWN_AFTER, UP_AFTER, inject_fault, next_state, repair_fault, run_cycle
from app.db import engine
from app.main import app
from app.repository import load_rede, restore_all


def _limpar():
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))


@pytest.fixture
def banco():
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


def estado(nome):
    with engine.connect() as conn:
        return conn.execute(text(
            "SELECT status, fail_streak, ok_streak FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name = :n"),
            {"n": nome}).one()


def incidentes():
    with engine.connect() as conn:
        return conn.execute(text(
            "SELECT i.id, d.name AS root, i.status, i.priority, i.clients, i.suppressed_count "
            "FROM incidents i JOIN devices d ON d.id = i.root_device_id ORDER BY i.id")).all()


# ---------- regra de histerese (sem banco) ----------
def test_next_state_derruba_e_recupera():
    s = ("up", 0, 0)
    for _ in range(DOWN_AFTER - 1):
        s = next_state(*s, False)
        assert s[0] == "up"
    s = next_state(*s, False)
    assert s[0] == "down"
    for _ in range(UP_AFTER - 1):
        s = next_state(*s, True)
        assert s[0] == "down"
    s = next_state(*s, True)
    assert s[0] == "up"


def test_falha_isolada_nao_derruba():
    s = ("up", 0, 0)
    for ok in [False, True, False, True, False, True, False, False]:
        s = next_state(*s, ok)
        assert s[0] == "up"


def test_desconhecido_resolve_na_primeira_observacao():
    assert next_state("unknown", 0, 0, True)[0] == "up"
    assert next_state("unknown", DOWN_AFTER - 1, 0, False)[0] == "down"


# ---------- com banco ----------
def test_tres_ciclos_abrem_o_incidente(banco):
    assert inject_fault(engine, "OLT-02") == 5          # a OLT e as 4 CTOs
    for _ in range(DOWN_AFTER - 1):
        run_cycle(engine)
        assert incidentes() == []
        assert estado("OLT-02").status == "up"
    assert estado("OLT-02").fail_streak == DOWN_AFTER - 1
    run_cycle(engine)
    [inc] = incidentes()
    assert (inc.root, inc.clients, inc.priority, inc.suppressed_count) == ("OLT-02", 240, "Crítica", 4)
    assert estado("OLT-02").status == "down"


def test_recuperacao_exige_dois_ciclos(banco):
    inject_fault(engine, "OLT-02")
    for _ in range(DOWN_AFTER):
        run_cycle(engine)
    repair_fault(engine, "OLT-02")
    for _ in range(UP_AFTER - 1):
        run_cycle(engine)
        assert estado("OLT-02").status == "down"
        assert incidentes()[0].status == "open"
    run_cycle(engine)
    assert estado("OLT-02").status == "up"
    assert incidentes()[0].status == "resolved"


def test_falhas_independentes_apos_tres_ciclos(banco):
    inject_fault(engine, "CTO-04")
    inject_fault(engine, "CTO-09")
    for _ in range(DOWN_AFTER):
        run_cycle(engine)
    assert [(i.root, i.clients) for i in incidentes()] == [("CTO-04", 55), ("CTO-09", 75)]


# ---------- API ----------
def test_api_ciclos(banco, autenticar, monkeypatch):
    monkeypatch.setattr(settings, "enable_simulation", True)
    client = TestClient(app)
    client.headers.update(autenticar("noc"))
    assert client.post("/simulate/falha/OLT-02").status_code == 200
    assert client.post("/simulate/ciclo?n=2").status_code == 200
    assert client.get("/incidents").json() == []
    topo = {t["name"]: t for t in client.get("/topology").json()}
    assert topo["OLT-02"]["fail_streak"] == 2 and topo["OLT-02"]["down_after"] == DOWN_AFTER
    assert client.post("/simulate/ciclo").status_code == 200
    [inc] = client.get("/incidents").json()
    assert (inc["root"], inc["clients"]) == ("OLT-02", 240)


def test_api_simulacao_exige_noc(banco, autenticar, monkeypatch):
    monkeypatch.setattr(settings, "enable_simulation", True)
    client = TestClient(app)
    tec = autenticar("tecnico")
    assert client.post("/simulate/ciclo", headers=tec).status_code == 403
    assert client.post("/simulate/falha/OLT-02", headers=tec).status_code == 403
    assert client.post("/simulate/ciclo").status_code == 401