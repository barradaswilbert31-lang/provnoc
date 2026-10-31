import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

import app.main as main
from app.db import engine
from app.locks import trava
from app.scheduler import Agendador, criar_agendador

client = TestClient(main.app)


@pytest.fixture
def banco():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError:
        pytest.skip("banco indisponível")


def _agendador(ciclo, intervalo=60, retencao_dias=0):
    return Agendador(engine, ciclo, "simulacao", intervalo, retencao_dias)


# ---------- validação da configuração (sem banco) ----------
@pytest.mark.parametrize("kwargs, trecho", [
    ({"modo": "rapido"}, "SCHEDULER_MODE"),
    ({"modo": "simulacao"}, "ENABLE_SIMULATION"),
    ({"intervalo": 5}, "SCHEDULER_INTERVAL"),
    ({"intervalo": 7200}, "SCHEDULER_INTERVAL"),
    ({"retencao_dias": -1}, "RETENTION_DAYS"),
])
def test_configuracao_ruim_e_recusada_na_partida(kwargs, trecho):
    params = {"modo": "coleta", "intervalo": 60, "retencao_dias": 30} | kwargs
    with pytest.raises(ValueError, match=trecho):
        criar_agendador(engine, **params)


def test_modos_validos_escolhem_o_ciclo_certo():
    from app.collector import collect_cycle_todos
    from app.cycle import run_cycle_todos
    assert criar_agendador(engine, "coleta", 60, 30).ciclo is collect_cycle_todos
    assert criar_agendador(engine, "simulacao", 60, 0, simulacao_habilitada=True).ciclo is run_cycle_todos


# ---------- execução ----------
def test_ciclo_bem_sucedido_e_registrado(banco):
    ag = _agendador(lambda e: ["OLT-02: up → down"])
    ag.rodar_uma_vez()
    e = ag.estado()
    assert e["ciclos"] == 1 and e["falhas"] == 0
    assert e["ultimo_resultado"] == ["OLT-02: up → down"]
    assert e["ultimo_ciclo"] is not None and e["ultimo_erro"] is None


def test_ciclo_com_erro_nao_derruba_o_agendador(banco):
    def quebra(_):
        raise RuntimeError("O comando 'ping' não foi encontrado neste computador.")
    ag = _agendador(quebra)
    ag.rodar_uma_vez()
    ag.rodar_uma_vez()
    e = ag.estado()
    assert e["falhas"] == 2 and e["ciclos"] == 0
    assert "ping" in e["ultimo_erro"]


def test_thread_roda_e_para_rapido(banco):
    chamadas = []
    ag = _agendador(lambda e: chamadas.append(1) or [], intervalo=60)
    ag.start()
    for _ in range(50):
        if chamadas:
            break
        time.sleep(0.05)
    assert ag.estado()["ativo"]
    inicio = time.monotonic()
    ag.parar()
    assert time.monotonic() - inicio < 5, "parar() não pode esperar o intervalo inteiro"
    assert not ag.estado()["ativo"]
    assert len(chamadas) == 1


def test_ciclo_e_pulado_quando_outro_processo_tem_a_trava(banco):
    chamadas = []
    ag = _agendador(lambda e: chamadas.append(1) or [])
    with trava(engine, "ciclo") as consegui:
        assert consegui
        ag.rodar_uma_vez()
    assert chamadas == []
    assert ag.estado()["pulados"] == 1
    ag.rodar_uma_vez()   # trava liberada: agora roda
    assert chamadas == [1]


# ---------- rota /scheduler ----------
def test_rota_mostra_agendador_desligado(autenticar, monkeypatch):
    monkeypatch.setattr(main, "agendador", None)
    r = client.get("/scheduler", headers=autenticar("noc"))
    assert r.status_code == 200
    assert r.json()["ativo"] is False


def test_rota_mostra_estado_do_agendador(autenticar, monkeypatch):
    ag = _agendador(lambda e: [], intervalo=30, retencao_dias=7)
    monkeypatch.setattr(main, "agendador", ag)
    r = client.get("/scheduler", headers=autenticar("gestor"))
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["modo"] == "simulacao" and corpo["intervalo"] == 30 and corpo["retencao_dias"] == 7


def test_rota_exige_perfil_noc_ou_gestor(autenticar):
    assert client.get("/scheduler", headers=autenticar("tecnico")).status_code == 403
    assert client.get("/scheduler").status_code == 401
    with engine.connect() as conn:
        negado = conn.execute(text(
            "SELECT count(*) FROM audit_log WHERE action = 'acesso_negado' "
            "AND username = 'teste_tecnico' AND object = '/scheduler'")).scalar()
    assert negado >= 1, "tentativa negada precisa ficar na auditoria"
