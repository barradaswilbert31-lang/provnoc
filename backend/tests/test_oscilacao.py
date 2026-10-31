"""Equipamento oscilando (flapping): cair de novo logo depois de resolvido reabre o mesmo chamado,
e na 3ª reabertura os avisos de cada ida e volta param."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.cycle import DOWN_AFTER, UP_AFTER, inject_fault, repair_fault, run_cycle
from app.db import engine
from app.incidents import OSCILANDO_APOS, metricas
from app.main import app
from app.repository import load_rede, restore_all

client = TestClient(app)


@pytest.fixture
def rede():
    if len(load_rede(engine)) != 18:
        pytest.skip("rode simulator/seed.py antes")
    restore_all(engine)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))
        desde = conn.execute(text("SELECT coalesce(max(id), 0) FROM notificacoes")).scalar()
    yield desde
    restore_all(engine)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))


def cai():
    inject_fault(engine, "OLT-02")
    for _ in range(DOWN_AFTER):
        run_cycle(engine)


def volta():
    repair_fault(engine, "OLT-02")
    for _ in range(UP_AFTER):
        run_cycle(engine)


def chamados():
    with engine.connect() as conn:
        return conn.execute(text("SELECT id, status, reaberturas FROM incidents ORDER BY id")).all()


def avisos(desde):
    with engine.connect() as conn:
        return [r.tipo for r in conn.execute(text("SELECT tipo FROM notificacoes WHERE id > :d ORDER BY id"),
                                             {"d": desde})]


def eventos(i):
    with engine.connect() as conn:
        return [r.description for r in conn.execute(text(
            "SELECT description FROM incident_events WHERE incident_id = :i ORDER BY id"), {"i": i})]


def test_cair_logo_depois_de_resolvido_reabre_o_mesmo_chamado(rede):
    cai()
    volta()
    assert [(c.status, c.reaberturas) for c in chamados()] == [("resolved", 0)]
    cai()
    [c] = chamados()
    assert (c.status, c.reaberturas) == ("open", 1)
    assert any("chamado reaberto (1ª reabertura)" in e for e in eventos(c.id))
    with engine.connect() as conn:          # um chamado ativo, e ele de novo sem data de resolução
        assert conn.execute(text("SELECT resolved_at FROM incidents WHERE id = :i"), {"i": c.id}).scalar() is None


def test_na_terceira_reabertura_vira_oscilando_e_os_avisos_param(rede):
    cai()
    volta()
    for _ in range(OSCILANDO_APOS + 1):
        cai()
        volta()
    [c] = chamados()                        # cinco quedas, um chamado só
    assert c.reaberturas == OSCILANDO_APOS + 1
    assert avisos(rede) == ["chamado_aberto", "chamado_resolvido",
                            "chamado_reaberto", "chamado_resolvido",
                            "chamado_reaberto", "chamado_resolvido",
                            "equipamento_oscilando"]   # depois disso, nem reaberto nem resolvido
    assert any(e.startswith("Equipamento oscilando: 3 reaberturas") for e in eventos(c.id))
    m = metricas(engine)                    # 5 quedas x 5 alertas, todos no mesmo chamado
    assert (m["alertas_brutos"], m["incidentes"], m["reducao_percentual"]) == (25, 1, 96.0)


def test_chamado_fechado_ou_resolvido_ha_tempo_abre_um_novo(rede, autenticar):
    cai()
    volta()
    [c] = chamados()
    r = client.patch(f"/incidents/{c.id}", json={"status": "closed"}, headers=autenticar("noc"))
    assert r.status_code == 200
    cai()
    assert [x.status for x in chamados()] == ["closed", "open"]     # o técnico já tinha fechado: novo
    volta()
    with engine.begin() as conn:                                     # resolvido há mais de 30 min: novo
        conn.execute(text("UPDATE incidents SET resolved_at = now() - interval '1 hour' WHERE status = 'resolved'"))
    cai()
    assert [x.status for x in chamados()] == ["closed", "resolved", "open"]


def test_api_mostra_as_reaberturas(rede, autenticar):
    for _ in range(OSCILANDO_APOS + 1):
        cai()
        volta()
    cai()
    noc = autenticar("noc")
    [i] = client.get("/incidents", headers=noc).json()
    assert (i["reaberturas"], i["oscilando"], i["status"]) == (OSCILANDO_APOS + 1, True, "open")
    d = client.get(f"/incidents/{i['id']}", headers=noc).json()
    assert d["oscilando"] and d["reaberturas"] == OSCILANDO_APOS + 1
