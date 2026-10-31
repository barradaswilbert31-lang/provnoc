import shutil
import subprocess

import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.collector import collect_cycle, inferir, ping
from app.cycle import DOWN_AFTER, UP_AFTER
from app.db import engine
from app.lab import LAB_IPS, derrubar, desfazer, preparar, religar
from app.repository import load_rede, restore_all


def responde(ip):
    return not ip.startswith("192.0.2.")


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


def contar(tabela, onde=""):
    """Conta só as linhas do provedor da plataforma (o banco de desenvolvimento pode ter outros)."""
    da_plataforma = "device_id IN (SELECT id FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma))"
    onde = f"{onde} AND {da_plataforma}" if onde else f"WHERE {da_plataforma}"
    with engine.connect() as conn:
        return conn.execute(text(f"SELECT count(*) FROM {tabela} {onde}")).scalar_one()


def incidentes():
    with engine.connect() as conn:
        return conn.execute(text(
            "SELECT i.id, d.name AS root, i.status, i.priority, i.clients, i.suppressed_count "
            "FROM incidents i JOIN devices d ON d.id = i.root_device_id ORDER BY i.id")).all()


# ---------- sem banco ----------
def test_ping_rejeita_enderecos_invalidos(monkeypatch):
    def explode(*a, **k):
        raise AssertionError("não deveria executar nenhum comando")
    monkeypatch.setattr(subprocess, "run", explode)
    for ruim in ["10.0.0.1; dir", "10.0.0.1 && calc", "-n 100 10.0.0.1", "", "::1",
                 "0.0.0.0", "224.0.0.1", "abc"]:
        assert ping(ruim) is False


def test_ping_sem_o_comando_levanta_erro(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _: None)
    with pytest.raises(RuntimeError):
        ping("127.0.0.1")


@pytest.mark.skipif(shutil.which("ping") is None, reason="comando ping indisponível")
def test_ping_na_loopback_responde():
    assert ping("127.0.0.1") is True


def test_passivas_herdam_a_observacao_do_pai():
    alvos = [{"name": "OLT", "ip": "10.0.0.1", "parent": None},
             {"name": "CTO", "ip": None, "parent": "OLT"},
             {"name": "CTO2", "ip": None, "parent": "CTO"},
             {"name": "SOLTA", "ip": None, "parent": None}]
    assert inferir(alvos, {"OLT": False}) == {"OLT": False, "CTO": False, "CTO2": False}
    assert inferir(alvos, {"OLT": True})["CTO2"] is True


# ---------- com banco ----------
def test_pinga_so_quem_tem_endereco(banco):
    chamados = []

    def registra(ip):
        chamados.append(ip)
        return True
    collect_cycle(engine, registra)
    assert sorted(chamados) == sorted(LAB_IPS.values())


def test_sem_falha_nao_abre_chamado(banco):
    for _ in range(DOWN_AFTER):
        collect_cycle(engine, responde)
    assert incidentes() == []
    assert contar("measurements") == 18 * DOWN_AFTER
    assert contar("measurements", "WHERE NOT ok") == 0


def test_queda_da_olt_02_so_apos_tres_coletas(banco):
    derrubar(engine, "OLT-02")
    for _ in range(DOWN_AFTER - 1):
        collect_cycle(engine, responde)
        assert incidentes() == []
    collect_cycle(engine, responde)
    [inc] = incidentes()
    assert (inc.root, inc.clients, inc.priority, inc.suppressed_count) == ("OLT-02", 240, "Crítica", 4)
    assert contar("alerts") == 5


def test_recuperacao_apos_religar(banco):
    derrubar(engine, "OLT-02")
    for _ in range(DOWN_AFTER):
        collect_cycle(engine, responde)
    religar(engine, "OLT-02")
    for _ in range(UP_AFTER):
        collect_cycle(engine, responde)
    assert incidentes()[0].status == "resolved"


def test_ciclo_descartado_quando_nada_responde(banco):
    for _ in range(DOWN_AFTER):
        resumo = collect_cycle(engine, lambda ip: False)
        assert "suspeita" in resumo[0]
    assert incidentes() == []
    assert contar("measurements") == 0


def test_sem_enderecos_nao_coleta(banco):
    with engine.begin() as conn:
        conn.execute(text("UPDATE devices SET ip = NULL WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma)"))
    resumo = collect_cycle(engine, responde)
    assert "Nenhum equipamento com IP" in resumo[0]
    assert contar("measurements") == 0


def test_lab_recusa_equipamento_passivo(banco):
    with pytest.raises(ValueError):
        derrubar(engine, "CTO-05")