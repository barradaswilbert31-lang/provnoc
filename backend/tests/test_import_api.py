import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.correlation import descendants
from app.cycle import run_cycle
from app.db import engine
from app.main import app
from app.repository import load_rede, restore_all
from app.topology_import import ImportacaoInvalida, importar, previa

CAB = "nome;tipo;pai;ip;clientes\n"
NOVO = CAB + "IMP-OLT;olt;POP-B;127.0.0.50;\nIMP-CTO-1;cto;IMP-OLT;;10\nIMP-CTO-2;cto;IMP-OLT;;15\n"
client = TestClient(app)


def _limpar_importados():
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name LIKE 'IMP-%'"))
        conn.execute(text("DELETE FROM topology_imports WHERE changes::text LIKE '%IMP-%'"))


@pytest.fixture
def banco():
    try:
        restore_all(engine)
        _limpar_importados()
        n = len(load_rede(engine))
    except SQLAlchemyError:
        pytest.skip("banco indisponível ou migração não aplicada")
    if n != 18:
        pytest.skip("rode simulator/seed.py antes")
    yield
    restore_all(engine)
    _limpar_importados()


def total():
    with engine.connect() as conn:
        return conn.execute(text("SELECT count(*) FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma)")).scalar_one()


def test_previa_nao_grava_nada(banco):
    r = previa(engine, NOVO)
    assert r["valido"] and r["resumo"]["criar"] == 3
    assert total() == 18


def test_importar_cria_com_status_desconhecido_e_pais(banco):
    r = importar(engine, NOVO)
    assert (r["criados"], r["atualizados"], r["iguais"]) == (3, 0, 0) and r["importacao"]
    with engine.connect() as conn:
        linhas = {r.name: (r.status, r.parent, r.clients) for r in conn.execute(text(
            "SELECT d.name, d.status, p.name AS parent, d.clients FROM devices d "
            "LEFT JOIN devices p ON p.id = d.parent_id WHERE d.provedor_id = (SELECT id FROM provedores WHERE plataforma) AND d.name LIKE 'IMP-%'"))}
    assert linhas == {"IMP-OLT": ("unknown", "POP-B", 0),
                      "IMP-CTO-1": ("unknown", "IMP-OLT", 10),
                      "IMP-CTO-2": ("unknown", "IMP-OLT", 15)}
    rede = load_rede(engine)
    assert sum(rede[x].clients for x in ["POP-B"] + descendants(rede, "POP-B")) == 335


def test_importar_de_novo_e_idempotente_e_atualiza(banco):
    importar(engine, NOVO)
    r = importar(engine, NOVO)
    assert (r["criados"], r["atualizados"], r["iguais"]) == (0, 0, 3)
    assert r["importacao"] is None   # nada mudou: nada a desfazer
    alterado = NOVO.replace("IMP-CTO-1;cto;IMP-OLT;;10", "IMP-CTO-1;cto;IMP-OLT;;12")
    r = previa(engine, alterado)
    assert [l["mudancas"] for l in r["linhas"] if l["acao"] == "atualizar"] == [["clientes: 10 → 12"]]
    assert importar(engine, alterado)["atualizados"] == 1


def test_arquivo_com_erro_nao_grava_nada(banco):
    with pytest.raises(ImportacaoInvalida) as e:
        importar(engine, NOVO + "IMP-X;olt;NAO-EXISTE;;\n")
    assert e.value.relatorio["resumo"]["erro"] == 1
    assert total() == 18


def test_primeira_coleta_promove_equipamento_importado(banco):
    importar(engine, NOVO)
    run_cycle(engine)
    with engine.connect() as conn:
        estados = {r.status for r in conn.execute(text(
            "SELECT status FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name LIKE 'IMP-%'"))}
    assert estados == {"up"}


def test_api_exige_perfil(banco, autenticar):
    corpo = {"conteudo": NOVO}
    assert client.post("/topology/import/preview", json=corpo).status_code == 401
    tec = autenticar("tecnico")
    assert client.post("/topology/import/preview", json=corpo, headers=tec).status_code == 403
    assert client.post("/topology/import", json=corpo, headers=tec).status_code == 403
    assert total() == 18


def test_api_previa_importacao_e_auditoria(banco, autenticar):
    noc, ges = autenticar("noc"), autenticar("gestor")
    r = client.post("/topology/import/preview", json={"conteudo": NOVO}, headers=noc)
    assert r.status_code == 200 and r.json()["valido"] is True
    r = client.post("/topology/import", json={"conteudo": NOVO}, headers=ges)
    assert r.status_code == 200 and r.json()["criados"] == 3
    acoes = [a["action"] for a in client.get("/audit", headers=ges).json()]
    assert "topologia_importada" in acoes
    topo = {t["name"]: t for t in client.get("/topology", headers=noc).json()}
    assert topo["IMP-OLT"]["parent"] == "POP-B" and topo["POP-B"]["clients_total"] == 335


def test_api_arquivo_com_erro_retorna_422(banco, autenticar):
    ruim, h = NOVO + "IMP-X;olt;NAO-EXISTE;;\n", autenticar("noc")
    assert client.post("/topology/import/preview", json={"conteudo": ruim}, headers=h).json()["valido"] is False
    assert client.post("/topology/import", json={"conteudo": ruim}, headers=h).status_code == 422
    assert total() == 18


def test_api_tamanho_maximo(banco, autenticar):
    h = autenticar("noc")
    assert client.post("/topology/import/preview", json={"conteudo": "x" * 262145}, headers=h).status_code == 422