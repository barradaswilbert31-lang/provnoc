import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.collector import collect_cycle
from app.cycle import DOWN_AFTER
from app.db import engine
from app.lab import desfazer, preparar
from app.main import app
from app.repository import load_rede, restore_all

client = TestClient(app)
OK = {"rtt_ms": 2.5, "uptime_s": 1000, "if_status": 1}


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
    preparar(engine)
    yield
    restore_all(engine)
    _limpar()
    desfazer(engine)


def ciclos(pinger, snmp_getter, n=DOWN_AFTER):
    for _ in range(n):
        collect_cycle(engine, pinger, snmp_getter)


def incidentes():
    with engine.connect() as conn:
        return conn.execute(text(
            "SELECT d.name AS root, i.status FROM incidents i "
            "JOIN devices d ON d.id = i.root_device_id ORDER BY i.id")).all()


def medicoes(nome):
    with engine.connect() as conn:
        return conn.execute(text(
            "SELECT m.ok, m.rtt_ms, m.uptime_s, m.if_status FROM measurements m "
            "JOIN devices d ON d.id = m.device_id WHERE d.provedor_id = (SELECT id FROM provedores WHERE plataforma) AND d.name = :n ORDER BY m.id"), {"n": nome}).all()


def estado(nome):
    with engine.connect() as conn:
        return conn.execute(text("SELECT status FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name = :n"), {"n": nome}).scalar_one()


def test_amostras_snmp_sao_gravadas(banco):
    ciclos(lambda ip: True, lambda ip, idx: dict(OK), n=1)
    [m] = medicoes("OLT-02")
    assert (m.ok, float(m.rtt_ms), m.uptime_s, m.if_status) == (True, 2.5, 1000, 1)
    assert medicoes("CTO-05")[0].rtt_ms is None            # passiva: sem SNMP


def test_ping_falhando_mas_snmp_respondendo_mantem_no_ar(banco):
    ciclos(lambda ip: ip != "127.0.0.12", lambda ip, idx: dict(OK))
    assert incidentes() == [] and estado("OLT-02") == "up"
    assert all(m.ok for m in medicoes("OLT-02"))


def test_snmp_falhando_mas_ping_respondendo_mantem_no_ar(banco):
    ciclos(lambda ip: True, lambda ip, idx: None)
    assert incidentes() == [] and estado("OLT-02") == "up"
    assert medicoes("OLT-02")[0].rtt_ms is None


def test_sem_ping_e_sem_snmp_derruba_depois_de_tres_ciclos(banco):
    ciclos(lambda ip: ip != "127.0.0.12", lambda ip, idx: None if ip == "127.0.0.12" else dict(OK))
    assert [(i.root, i.status) for i in incidentes()] == [("OLT-02", "open")]


def test_interface_caida_com_o_equipamento_no_ar_abre_chamado_de_interface(banco):
    ciclos(lambda ip: True, lambda ip, idx: {**OK, "if_status": 2 if ip == "127.0.0.12" else 1})
    assert [tuple(i) for i in incidentes()] == [("OLT-02", "open")]      # a OLT responde; a interface caiu
    assert medicoes("OLT-02")[-1].if_status == 2 and medicoes("POP-A")[-1].if_status == 1


def test_snmp_desligado_nao_afeta_o_resultado(banco):
    ciclos(lambda ip: True, None, n=1)
    assert medicoes("OLT-02")[0].rtt_ms is None


def test_api_topologia_e_historico(banco, autenticar):
    h = autenticar("noc")
    assert client.get("/devices/OLT-02/measurements").status_code == 401
    ciclos(lambda ip: True, lambda ip, idx: dict(OK), n=3)
    topo = {t["name"]: t for t in client.get("/topology", headers=h).json()}
    assert topo["OLT-02"]["rtt_ms"] == 2.5 and topo["OLT-02"]["if_status"] == 1
    assert topo["CTO-05"]["rtt_ms"] is None
    r = client.get("/devices/OLT-02/measurements?limit=2", headers=h)
    assert r.status_code == 200 and len(r.json()) == 2
    assert r.json()[0]["at"] <= r.json()[1]["at"]
    assert client.get("/devices/NAO-EXISTE/measurements", headers=h).status_code == 404
    assert client.get("/devices/OLT-02/measurements?limit=0", headers=h).status_code == 422