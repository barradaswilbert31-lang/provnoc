import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.db import engine
from app.main import app
from app.repository import load_rede, restore_all

client = TestClient(app)


def _limpar():
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))


@pytest.fixture(autouse=True)
def ambiente(monkeypatch, autenticar):
    monkeypatch.setattr(settings, "enable_simulation", True)
    try:
        restore_all(engine)
        _limpar()
        n = len(load_rede(engine))
    except SQLAlchemyError:
        pytest.skip("banco indisponível ou migração não aplicada")
    if n != 18:
        pytest.skip("rode simulator/seed.py antes")
    client.headers.update(autenticar("noc"))
    yield
    restore_all(engine)
    _limpar()


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_topologia_normal():
    dados = client.get("/topology").json()
    assert len(dados) == 18
    assert all(d["role"] is None for d in dados)
    assert next(d for d in dados if d["name"] == "Backbone")["clients_total"] == 800


def test_simulacao_desativada_retorna_404(monkeypatch):
    monkeypatch.setattr(settings, "enable_simulation", False)
    assert client.post("/simulate/queda/OLT-02").status_code == 404


def test_equipamento_inexistente():
    assert client.post("/simulate/queda/XYZ").status_code == 404


def test_queda_da_olt_02_pela_api():
    r = client.post("/simulate/queda/OLT-02")
    assert r.status_code == 200
    [inc] = client.get("/incidents").json()
    assert (inc["code"], inc["priority"], inc["clients"]) == ("INC-0001", "Crítica", 240)

    d = client.get("/incidents/1").json()
    assert len(d["affected"]) == 5
    assert d["suppressed"] == ["CTO-05", "CTO-06", "CTO-07", "CTO-08"]
    assert d["root"]["parent"] == "POP-A" and d["root"]["parent_status"] == "up"
    assert len(d["timeline"]) >= 4

    papeis = {t["name"]: t["role"] for t in client.get("/topology").json()}
    assert papeis["OLT-02"] == "causa_raiz" and papeis["CTO-05"] == "suprimido"


def test_fluxo_de_estados_do_chamado():
    client.post("/simulate/queda/OLT-02")
    assert client.patch("/incidents/1", json={"status": "in_progress"}).status_code == 200
    # não pode resolver com o equipamento ainda fora do ar
    assert client.patch("/incidents/1", json={"status": "resolved"}).status_code == 409
    # não pode pular etapas
    assert client.patch("/incidents/1", json={"status": "closed"}).status_code == 409
    r = client.patch("/incidents/1", json={"assigned_to": "Técnico de campo"})
    assert r.json()["assigned_to"] == "Técnico de campo"
    # valores fora da lista são rejeitados
    assert client.patch("/incidents/1", json={"status": "merged"}).status_code == 422

    client.post("/simulate/restaurar")
    assert client.get("/incidents/1").json()["status"] == "resolved"
    assert client.patch("/incidents/1", json={"status": "closed"}).status_code == 200