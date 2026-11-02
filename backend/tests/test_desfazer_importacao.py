import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db import engine
from app.main import app
from app.repository import load_rede, restore_all
from app.topology_import import (DesfazerRecusado, ImportacaoInexistente, carregar_existentes, desfazer,
                                 importar, listar_importacoes)

client = TestClient(app)
NOVO = "nome;tipo;pai;ip;clientes\nIMP-OLT;olt;POP-B;127.0.0.50;\nIMP-CTO-1;cto;IMP-OLT;;10\n"


def topologia() -> dict:
    with engine.connect() as conn:
        return carregar_existentes(conn)


@pytest.fixture
def banco():
    try:
        restore_all(engine)
        n = len(load_rede(engine))
    except SQLAlchemyError:
        pytest.skip("banco indisponível ou migração não aplicada")
    if n != 18:
        pytest.skip("rode simulator/seed.py antes")
    foto = topologia()
    with engine.connect() as conn:
        ultimo = conn.execute(text("SELECT coalesce(max(id), 0) FROM topology_imports")).scalar()
    yield foto
    # devolve a rede simulada exatamente como estava, mesmo se o teste falhou no meio
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM alerts WHERE device_id IN (SELECT id FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name LIKE 'IMP-%')"))
        for nome, a in foto.items():
            conn.execute(text("UPDATE devices SET type = :t, ip = CAST(:ip AS inet), clients = :c, "
                              "parent_id = (SELECT id FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name = :p) WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name = :n"),
                         {"t": a["type"], "ip": a["ip"], "c": a["clients"], "p": a["parent"], "n": nome})
        conn.execute(text("DELETE FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name LIKE 'IMP-%'"))
        conn.execute(text("DELETE FROM topology_imports WHERE id > :u"), {"u": ultimo})
    restore_all(engine)
    assert topologia() == foto


def test_desfazer_criacao_apaga_os_criados(banco):
    r = importar(engine, NOVO, "teste_noc")
    assert "IMP-OLT" in topologia()
    assert desfazer(engine, r["importacao"], "teste_noc") == {"importacao": r["importacao"],
                                                               "removidos": 2, "restaurados": 0}
    assert topologia() == banco


def test_desfazer_atualizacao_volta_ao_estado_anterior(banco):
    alvo = next(n for n, a in banco.items() if a["type"] == "cto" and a["clients"] > 0)
    a = banco[alvo]
    csv = f"nome;tipo;pai;clientes\n{alvo};cto;{a['parent']};{a['clients'] + 7}\n"
    r = importar(engine, csv, "teste_noc")
    assert topologia()[alvo]["clients"] == a["clients"] + 7
    desfazer(engine, r["importacao"])
    assert topologia() == banco


def test_desfazer_devolve_quem_foi_pendurado_num_equipamento_criado(banco):
    cto = sorted(n for n, a in banco.items() if a["type"] == "cto")[-1]
    csv = f"nome;tipo;pai\nIMP-OLT;olt;POP-B\n{cto};cto;IMP-OLT\n"
    r = importar(engine, csv)
    assert topologia()[cto]["parent"] == "IMP-OLT"
    assert desfazer(engine, r["importacao"])["restaurados"] == 1
    assert topologia() == banco


def test_so_a_ultima_importacao_pode_ser_desfeita(banco):
    r1 = importar(engine, NOVO)
    r2 = importar(engine, "nome;tipo;pai\nIMP-CTO-2;cto;IMP-OLT\n")
    with pytest.raises(DesfazerRecusado, match="mais recente"):
        desfazer(engine, r1["importacao"])
    desfazer(engine, r2["importacao"])
    desfazer(engine, r1["importacao"])
    with pytest.raises(DesfazerRecusado, match="já foi desfeita"):
        desfazer(engine, r1["importacao"])
    assert topologia() == banco


def test_mudanca_depois_da_importacao_bloqueia(banco):
    r = importar(engine, NOVO)
    with engine.begin() as conn:   # como o "lab derrubar", que troca o IP
        conn.execute(text("UPDATE devices SET ip = '192.0.2.50' WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name = 'IMP-OLT'"))
    with pytest.raises(DesfazerRecusado, match="IMP-OLT"):
        desfazer(engine, r["importacao"])
    assert "IMP-OLT" in topologia()


def test_equipamento_criado_com_alerta_bloqueia(banco):
    r = importar(engine, NOVO)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO alerts (device_id) SELECT id FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name = 'IMP-CTO-1'"))
    with pytest.raises(DesfazerRecusado, match="alertas, chamados ou ONUs de clientes: IMP-CTO-1"):
        desfazer(engine, r["importacao"])


def test_importacao_sem_mudanca_nao_entra_no_historico(banco):
    importar(engine, NOVO)
    antes = len(listar_importacoes(engine, 1000))
    assert importar(engine, NOVO)["importacao"] is None
    assert len(listar_importacoes(engine, 1000)) == antes


def test_inexistente(banco):
    with pytest.raises(ImportacaoInexistente):
        desfazer(engine, 99_999_999)


# ---------- API ----------
def test_api_historico_e_desfazer_com_auditoria(banco, autenticar):
    noc = autenticar("noc")
    r = client.post("/topology/import", json={"conteudo": NOVO}, headers=noc).json()
    hist = client.get("/topology/imports", headers=noc).json()
    assert hist[0]["id"] == r["importacao"] and hist[0]["desfazivel"] is True
    assert hist[0]["usuario"] == "teste_noc" and hist[0]["equipamentos"] == ["IMP-CTO-1", "IMP-OLT"]
    d = client.post(f"/topology/imports/{r['importacao']}/desfazer", headers=noc)
    assert d.status_code == 200 and d.json()["removidos"] == 2
    again = client.post(f"/topology/imports/{r['importacao']}/desfazer", headers=noc)
    assert again.status_code == 409 and "já foi desfeita" in again.json()["detail"]
    hist = client.get("/topology/imports", headers=noc).json()
    assert hist[0]["desfeita_por"] == "teste_noc" and hist[0]["desfazivel"] is False
    acoes = [a["action"] for a in client.get("/audit", headers=autenticar("gestor")).json()]
    assert "importacao_desfeita" in acoes
    assert client.post("/topology/imports/99999999/desfazer", headers=noc).status_code == 404


def test_api_tecnico_nao_desfaz(banco, autenticar):
    r = importar(engine, NOVO)
    tec = autenticar("tecnico")
    assert client.get("/topology/imports", headers=tec).status_code == 403
    assert client.post(f"/topology/imports/{r['importacao']}/desfazer", headers=tec).status_code == 403
    assert "IMP-OLT" in topologia()
