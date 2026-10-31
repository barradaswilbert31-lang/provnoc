"""Janela de manutenção programada: mede e registra, mas não abre chamado nem avisa."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import manutencao
from app.cycle import DOWN_AFTER, UP_AFTER, inject_fault, repair_fault, run_cycle
from app.db import engine
from app.main import app
from app.provedores import principal
from app.repository import load_rede, restore_all

client = TestClient(app)
AGORA = lambda: datetime.now(timezone.utc)  # noqa: E731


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
        conn.execute(text("DELETE FROM manutencoes WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma)"))


def janela(nome, comeca_em=timedelta(0), dura=timedelta(hours=1)):
    inicio = AGORA() + comeca_em
    return manutencao.criar(engine, principal(engine), nome, inicio, inicio + dura, "troca de placa", "teste")


def cai(nome="OLT-02"):
    inject_fault(engine, nome)
    resumo = []
    for _ in range(DOWN_AFTER):
        resumo += run_cycle(engine)
    return resumo


def chamados():
    with engine.connect() as conn:
        return conn.execute(text("SELECT id, status FROM incidents ORDER BY id")).all()


def contar(sql):
    with engine.connect() as conn:
        return conn.execute(text(sql)).scalar()


def test_queda_na_janela_nao_abre_chamado_nem_avisa(rede):
    janela("OLT-02")
    resumo = cai()
    assert chamados() == []
    assert "OLT-02 fora do ar em manutenção programada (sem chamado)" in resumo
    assert load_rede(engine)["OLT-02"].status == "down"            # a medição continua
    assert contar("SELECT count(*) FROM alerts") == 5               # e os alertas também
    assert contar(f"SELECT count(*) FROM notificacoes WHERE id > {rede}") == 0


def test_janela_no_pop_cobre_tudo_abaixo(rede):
    janela("POP-A")
    cai("OLT-02")
    assert chamados() == []
    cai("OLT-03")                                                    # o POP-B não está em manutenção
    assert len(chamados()) == 1


def test_queda_que_continua_depois_da_janela_abre_chamado(rede):
    m = janela("OLT-02")
    cai()
    assert chamados() == []
    manutencao.encerrar(engine, principal(engine), m["id"], "teste")
    run_cycle(engine)
    assert [c.status for c in chamados()] == ["open"]
    assert contar(f"SELECT count(*) FROM notificacoes WHERE id > {rede} AND tipo = 'chamado_aberto'") == 1


def test_janela_futura_ou_cancelada_nao_vale(rede):
    janela("OLT-02", comeca_em=timedelta(hours=2))
    cancelada = janela("OLT-03")
    manutencao.encerrar(engine, principal(engine), cancelada["id"], "teste")
    cai("OLT-02")
    cai("OLT-03")
    assert len(chamados()) == 2


def test_chamado_aberto_antes_da_janela_segue_normal(rede):
    cai()
    janela("OLT-02")
    run_cycle(engine)
    assert [c.status for c in chamados()] == ["open"]
    repair_fault(engine, "OLT-02")
    for _ in range(UP_AFTER):
        run_cycle(engine)
    assert [c.status for c in chamados()] == ["resolved"]


def test_validacoes():
    p = principal(engine)
    agora = AGORA()
    casos = [(agora, agora - timedelta(minutes=1), "depois do início"),
             (agora - timedelta(hours=3), agora - timedelta(hours=1), "já passou"),
             (agora, agora + timedelta(hours=80), "72 horas"),
             (agora + timedelta(days=100), agora + timedelta(days=100, hours=1), "90 dias")]
    for inicio, fim, trecho in casos:
        with pytest.raises(manutencao.ManutencaoInvalida, match=trecho):
            manutencao.criar(engine, p, "OLT-02", inicio, fim, "motivo", "teste")
    with pytest.raises(manutencao.ManutencaoInvalida, match="motivo"):
        manutencao.criar(engine, p, "OLT-02", agora, agora + timedelta(hours=1), " ", "teste")
    with pytest.raises(LookupError):
        manutencao.criar(engine, p, "NAO-EXISTE", agora, agora + timedelta(hours=1), "motivo", "teste")


def test_api(rede, autenticar):
    noc, tec = autenticar("noc"), autenticar("tecnico")
    fim = (AGORA() + timedelta(hours=2)).isoformat()
    r = client.post("/manutencoes", json={"equipamento": "OLT-02", "fim": fim, "motivo": "troca de placa PON"}, headers=noc)
    assert r.status_code == 201
    ativa = r.json()["id"]
    futura = client.post("/manutencoes", json={"equipamento": "POP-B", "motivo": "migração de fibra",
                                               "inicio": (AGORA() + timedelta(hours=5)).isoformat(),
                                               "fim": (AGORA() + timedelta(hours=6)).isoformat()}, headers=noc).json()["id"]
    assert client.post("/manutencoes", json={"equipamento": "OLT-02", "fim": fim, "motivo": "x y"}, headers=tec).status_code == 403
    assert client.post("/manutencoes", json={"equipamento": "NAO-EXISTE", "fim": fim, "motivo": "abc"}, headers=noc).status_code == 404
    assert client.post("/manutencoes", json={"equipamento": "OLT-02", "fim": AGORA().isoformat(), "motivo": "abc"},
                       headers=noc).status_code == 422
    lista = {m["id"]: m["situacao"] for m in client.get("/manutencoes", headers=tec).json()}   # o técnico vê
    assert lista == {ativa: "ativa", futura: "agendada"}
    topo = {n["name"]: n["manutencao"] for n in client.get("/topology", headers=noc).json()}
    assert topo["OLT-02"] and topo["CTO-05"] and not topo["OLT-01"]
    assert client.get("/devices/CTO-06", headers=noc).json()["manutencao"] is True
    assert client.post(f"/manutencoes/{futura}/encerrar", headers=noc).json()["acao"] == "cancelada"
    assert client.post(f"/manutencoes/{ativa}/encerrar", headers=noc).json()["acao"] == "encerrada"
    assert client.post(f"/manutencoes/{ativa}/encerrar", headers=noc).status_code == 409
    assert client.post("/manutencoes/999999/encerrar", headers=noc).status_code == 404
    assert client.get("/devices/CTO-06", headers=noc).json()["manutencao"] is False
    acoes = contar("SELECT string_agg(action, ',' ORDER BY id) FROM audit_log WHERE username = 'teste_noc' "
                   "AND action LIKE 'manutencao%'")
    assert acoes == "manutencao_agendada,manutencao_agendada,manutencao_cancelada,manutencao_encerrada"
