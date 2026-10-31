"""Interface monitorada caída com o equipamento no ar: histerese, chamado do tipo "interface",
passagem para queda e de volta, manutenção e correlação."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import manutencao
from app.cycle import DOWN_AFTER, UP_AFTER, next_interface, run_cycle
from app.db import engine
from app.main import app
from app.provedores import principal
from app.repository import load_rede, restore_all

client = TestClient(app)
PLAT = "(SELECT id FROM provedores WHERE plataforma)"
TODOS = ["Backbone", "POP-A", "POP-B", "OLT-01", "OLT-02", "OLT-03"] + [f"CTO-{i:02d}" for i in range(1, 13)]


@pytest.fixture
def rede():
    if len(load_rede(engine)) != 18:
        pytest.skip("rode simulator/seed.py antes")
    restore_all(engine)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))
        conn.execute(text(f"UPDATE devices SET snmp_if_index = 1 WHERE provedor_id = {PLAT} AND name IN ('OLT-02', 'POP-A')"))
        desde = conn.execute(text("SELECT coalesce(max(id), 0) FROM notificacoes")).scalar()
    yield desde
    restore_all(engine)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))
        conn.execute(text(f"UPDATE devices SET snmp_if_index = NULL WHERE provedor_id = {PLAT}"))
        conn.execute(text(f"DELETE FROM manutencoes WHERE provedor_id = {PLAT}"))


def ciclo(n=1, interface=1, fora=()):
    """n ciclos: todos respondem (menos os de fora); a interface da OLT-02 com o estado dado."""
    resumo = []
    for _ in range(n):
        obs = {d: d not in fora for d in TODOS}
        amostras = {"OLT-02": {"rtt_ms": 2.0, "uptime_s": 100, "if_status": interface},
                    "POP-A": {"rtt_ms": 2.0, "uptime_s": 100, "if_status": 1}}
        resumo += run_cycle(engine, obs, amostras)
    return resumo


def chamados():
    with engine.connect() as conn:
        return [tuple(r) for r in conn.execute(text(
            "SELECT d.name, i.tipo, i.status, i.clients, i.priority FROM incidents i "
            "JOIN devices d ON d.id = i.root_device_id ORDER BY i.id"))]


def avisos(desde):
    with engine.connect() as conn:
        return [r.titulo for r in conn.execute(text("SELECT titulo FROM notificacoes WHERE id > :d ORDER BY id"), {"d": desde})]


def test_histerese_da_interface():
    estado = (False, 0, 0)
    for _ in range(DOWN_AFTER - 1):
        estado = next_interface(*estado, 2)
    assert estado[0] is False
    estado = next_interface(*estado, 2)
    assert estado[0] is True
    assert next_interface(*estado, None) == estado                 # sem leitura, nada muda
    estado = next_interface(*estado, 1)
    assert estado[0] is True                                       # 1 leitura boa não basta
    assert next_interface(*estado, 1)[0] is False


def test_interface_caida_abre_chamado_de_interface_e_resolve_quando_volta(rede):
    ciclo(DOWN_AFTER - 1, interface=2)
    assert chamados() == []
    resumo = ciclo(1, interface=2)
    assert "OLT-02: interface 1 caída" in resumo
    assert chamados() == [("OLT-02", "interface", "open", 240, "Crítica")]   # os clientes atrás da OLT
    with engine.connect() as conn:
        assert conn.execute(text("SELECT kind FROM alerts")).scalars().all() == ["interface_caida"]
    ciclo(UP_AFTER, interface=1)
    assert chamados() == [("OLT-02", "interface", "resolved", 240, "Crítica")]
    assert avisos(rede) == ["INC-0001 aberto: interface 1 de OLT-02 caída (Crítica)",
                            "INC-0001 resolvido: interface de OLT-02 voltou"]


def test_interface_vira_queda_e_queda_volta_a_ser_interface(rede):
    ciclo(DOWN_AFTER, interface=2)
    ciclo(DOWN_AFTER, interface=2, fora=("OLT-02", "CTO-05", "CTO-06", "CTO-07", "CTO-08"))
    assert chamados() == [("OLT-02", "queda", "open", 240, "Crítica")]      # o mesmo chamado
    ciclo(UP_AFTER, interface=2)                                            # a OLT voltou; a interface não
    assert chamados() == [("OLT-02", "interface", "open", 240, "Crítica")]
    ciclo(UP_AFTER, interface=1)
    assert chamados()[0][2] == "resolved"


def test_queda_do_pai_absorve_o_chamado_de_interface(rede):
    ciclo(DOWN_AFTER, interface=2)
    abaixo = ("POP-A", "OLT-01", "OLT-02") + tuple(f"CTO-{i:02d}" for i in range(1, 9))
    ciclo(DOWN_AFTER, interface=2, fora=abaixo)
    with engine.connect() as conn:
        linhas = conn.execute(text("SELECT d.name, i.status, i.merged_into_id FROM incidents i "
                                   "JOIN devices d ON d.id = i.root_device_id ORDER BY i.id")).all()
    assert [(r.name, r.status) for r in linhas] == [("OLT-02", "merged"), ("POP-A", "open")]


def test_manutencao_e_equipamento_sem_interface_monitorada(rede):
    agora = datetime.now(timezone.utc)
    manutencao.criar(engine, principal(engine), "OLT-02", agora, agora + timedelta(hours=1), "troca de módulo", "teste")
    ciclo(DOWN_AFTER, interface=2)
    assert chamados() == []                                        # em manutenção: sem chamado
    with engine.begin() as conn:
        conn.execute(text(f"DELETE FROM manutencoes WHERE provedor_id = {PLAT}"))
        conn.execute(text(f"UPDATE devices SET snmp_if_index = NULL, if_caida = false, if_fail_streak = 0 "
                          f"WHERE provedor_id = {PLAT} AND name = 'OLT-02'"))
    ciclo(DOWN_AFTER, interface=2)
    assert chamados() == []                                        # sem ifIndex configurado: não avalia


def test_api_mostra_o_tipo(rede, autenticar):
    ciclo(DOWN_AFTER, interface=2)
    noc = autenticar("noc")
    [i] = client.get("/incidents", headers=noc).json()
    assert i["tipo"] == "interface"
    assert client.get(f"/incidents/{i['id']}", headers=noc).json()["tipo"] == "interface"
