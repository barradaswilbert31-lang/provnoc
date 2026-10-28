import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.collector import collect_cycle
from app.cycle import DOWN_AFTER, inject_fault, run_cycle
from app.db import engine
from app.lab import desfazer, preparar
from app.main import app
from app.repository import load_rede, restore_all

client = TestClient(app)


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
    desfazer(engine)          # endereços do seed.py (10.20.0.x) e sem interface monitorada
    yield
    restore_all(engine)
    _limpar()
    desfazer(engine)


def test_exige_login_e_equipamento_inexistente(banco, autenticar):
    assert client.get("/devices/OLT-02").status_code == 401
    assert client.get("/devices/NAO-EXISTE", headers=autenticar("noc")).status_code == 404


def test_detalhe_e_hierarquia(banco, autenticar):
    h = autenticar("noc")
    d = client.get("/devices/OLT-02", headers=h).json()
    assert (d["type"], d["parent"], d["clients"], d["clients_total"]) == ("olt", "POP-A", 0, 240)
    assert [f["name"] for f in d["children"]] == ["CTO-05", "CTO-06", "CTO-07", "CTO-08"]
    assert d["incident"] is None and d["ip"] == "10.20.0.12" and d["down_after"] == DOWN_AFTER
    cto = client.get("/devices/CTO-05", headers=h).json()
    assert (cto["children"], cto["parent"], cto["ip"], cto["clients_total"]) == ([], "OLT-02", None, 60)
    raiz = client.get("/devices/Backbone", headers=h).json()
    assert raiz["parent"] is None and raiz["clients_total"] == 800


def test_tecnico_nao_ve_o_ip(banco, autenticar):
    assert client.get("/devices/OLT-02", headers=autenticar("tecnico")).json()["ip"] is None
    assert client.get("/devices/OLT-02", headers=autenticar("gestor")).json()["ip"] == "10.20.0.12"


def test_incidente_ativo_segue_a_visibilidade_do_perfil(banco, autenticar):
    noc, tec = autenticar("noc"), autenticar("tecnico")
    inject_fault(engine, "OLT-02")
    for _ in range(DOWN_AFTER):
        run_cycle(engine)
    d = client.get("/devices/OLT-02", headers=noc).json()
    assert d["status"] == "down" and d["incident"]["code"] == "INC-0001"
    assert d["incident"]["priority"] == "Crítica"
    assert client.get("/devices/OLT-02", headers=tec).json()["incident"] is None   # não é dele
    client.patch("/incidents/1", json={"assigned_to": "Técnico de campo"}, headers=noc)
    assert client.get("/devices/OLT-02", headers=tec).json()["incident"]["code"] == "INC-0001"
    assert client.get("/devices/CTO-05", headers=noc).json()["incident"] is None   # suprimida: sem incidente próprio


def test_ultima_medicao_snmp_no_detalhe(banco, autenticar):
    preparar(engine)
    collect_cycle(engine, lambda ip: True, lambda ip, idx: {"rtt_ms": 2.5, "uptime_s": 4000, "if_status": 1})
    d = client.get("/devices/OLT-02", headers=autenticar("noc")).json()
    assert d["last"] == {"rtt_ms": 2.5, "uptime_s": 4000, "if_status": 1} and d["snmp_if_index"] == 1
    assert client.get("/devices/CTO-05", headers=autenticar("noc")).json()["last"]["rtt_ms"] is None