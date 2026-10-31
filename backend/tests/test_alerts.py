import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.cycle import DOWN_AFTER, inject_fault, run_cycle
from app.db import engine
from app.incidents import metricas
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


def contar(tabela, onde=""):
    """Conta só as linhas do provedor da plataforma (o banco de desenvolvimento pode ter outros)."""
    da_plataforma = "device_id IN (SELECT id FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma))"
    onde = f"{onde} AND {da_plataforma}" if onde else f"WHERE {da_plataforma}"
    with engine.connect() as conn:
        return conn.execute(text(f"SELECT count(*) FROM {tabela} {onde}")).scalar_one()


def ciclos(n=DOWN_AFTER):
    for _ in range(n):
        run_cycle(engine)


def test_alertas_por_mudanca_de_estado(banco):
    inject_fault(engine, "OLT-02")
    ciclos()
    assert contar("alerts") == 5
    assert contar("alerts", "WHERE suppressed") == 4
    assert contar("alerts", "WHERE incident_id IS NULL") == 0
    m = metricas(engine)
    assert (m["alertas_em_incidentes"], m["incidentes"], m["alertas_suprimidos"],
            m["reducao_percentual"]) == (5, 1, 4, 80.0)


def test_sem_falha_nao_ha_alertas_mas_ha_medicoes(banco):
    ciclos()
    assert contar("alerts") == 0
    assert contar("measurements") == 18 * DOWN_AFTER
    assert contar("measurements", "WHERE NOT ok") == 0


def test_falhas_independentes_nao_reduzem(banco):
    inject_fault(engine, "CTO-04")
    inject_fault(engine, "CTO-09")
    ciclos()
    m = metricas(engine)
    assert (m["alertas_em_incidentes"], m["incidentes"], m["reducao_percentual"]) == (2, 2, 0.0)


def test_uniao_move_os_alertas_para_o_incidente_maior(banco):
    inject_fault(engine, "CTO-05")
    ciclos()
    assert metricas(engine)["incidentes"] == 1
    inject_fault(engine, "OLT-02")
    ciclos()
    m = metricas(engine)
    assert (m["alertas_em_incidentes"], m["incidentes"], m["alertas_suprimidos"]) == (5, 1, 4)


def test_restaurar_apaga_o_historico(banco):
    inject_fault(engine, "OLT-02")
    ciclos()
    restore_all(engine)
    assert contar("alerts") == 0 and contar("measurements") == 0


def test_api_metricas_e_permissoes(banco, autenticar):
    inject_fault(engine, "OLT-02")
    ciclos()
    client = TestClient(app)
    assert client.get("/metrics/correlation").status_code == 401
    assert client.get("/metrics/correlation", headers=autenticar("tecnico")).status_code == 403
    r = client.get("/metrics/correlation", headers=autenticar("gestor"))
    assert r.status_code == 200
    d = r.json()
    assert (d["alertas_em_incidentes"], d["incidentes"], d["reducao_percentual"]) == (5, 1, 80.0)
    assert d["por_incidente"] == [{"code": "INC-0001", "alertas": 5, "suprimidos": 4}]