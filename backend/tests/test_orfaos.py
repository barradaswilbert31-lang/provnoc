"""Equipamento órfão: sem pai cadastrado e sem ser a raiz da rede. Aparece para revisão, e o
chamado de uma queda nele avisa que o impacto pode estar errado."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.correlation import raiz_e_orfaos
from app.cycle import DOWN_AFTER, inject_fault, run_cycle
from app.db import engine
from app.main import app
from app.repository import restore_all
from app.topology_import import carregar_existentes, desfazer, importar, previa

client = TestClient(app)


def _tipos(pais):
    return {n: ("router" if n.startswith("R") else "cto" if n.startswith("CTO") else "olt") for n in pais}


# ---------- regra ----------
def test_a_raiz_e_a_maior_arvore_e_os_outros_sem_pai_sao_orfaos():
    pais = {"R1": None, "OLT-A": "R1", "CTO-A": "OLT-A", "OLT-X": None, "CTO-X": "OLT-X", "CTO-SOLTA": None}
    assert raiz_e_orfaos(pais, _tipos(pais)) == ("R1", ["CTO-SOLTA", "OLT-X"])


def test_rede_com_uma_raiz_so_nao_tem_orfao():
    pais = {"OLT-1": None, "CTO-1": "OLT-1"}             # provedor pequeno: a OLT é a raiz
    assert raiz_e_orfaos(pais, _tipos(pais)) == ("OLT-1", [])


def test_empate_fica_com_o_roteador():
    pais = {"OLT-9": None, "CTO-9": "OLT-9", "R2": None, "OLT-R": "R2"}
    assert raiz_e_orfaos(pais, _tipos(pais)) == ("R2", ["OLT-9"])


# ---------- com o banco ----------
@pytest.fixture
def banco():
    with engine.connect() as conn:
        if len(carregar_existentes(conn)) != 18:
            pytest.skip("rode simulator/seed.py antes")
        ultimo = conn.execute(text("SELECT coalesce(max(id), 0) FROM topology_imports")).scalar()
        desde = conn.execute(text("SELECT coalesce(max(id), 0) FROM notificacoes")).scalar()
    restore_all(engine)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))
    yield desde
    restore_all(engine)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))
        conn.execute(text("DELETE FROM devices WHERE name IN ('CTO-ORF', 'OLT-ORF') "
                          "AND provedor_id = (SELECT id FROM provedores WHERE plataforma)"))
        conn.execute(text("DELETE FROM topology_imports WHERE id > :u"), {"u": ultimo})


CSV = "nome,tipo,pai,ip,clientes\nOLT-ORF,olt,,10.20.0.99,\nCTO-ORF,cto,OLT-ORF,,40\n"


def test_previa_avisa_e_a_topologia_marca_o_orfao(banco, autenticar):
    linhas = {l["nome"]: l for l in previa(engine, CSV)["linhas"]}
    assert linhas["OLT-ORF"]["acao"] == "criar"                           # aviso, não erro
    assert any("fica como órfão (a raiz da rede é Backbone)" in a for a in linhas["OLT-ORF"]["avisos"])
    assert linhas["CTO-ORF"]["avisos"] == []
    importar(engine, CSV, "teste")
    topo = {n["name"]: n["orfao"] for n in client.get("/topology", headers=autenticar("noc")).json()}
    assert topo["OLT-ORF"] is True and topo["Backbone"] is False and topo["CTO-ORF"] is False


def test_chamado_de_um_orfao_avisa_que_o_impacto_pode_estar_errado(banco, autenticar):
    imp = importar(engine, CSV, "teste")
    inject_fault(engine, "OLT-ORF")
    for _ in range(DOWN_AFTER):
        run_cycle(engine)
    with engine.connect() as conn:
        [inc] = conn.execute(text("SELECT id, clients FROM incidents")).all()
        eventos = conn.execute(text("SELECT description FROM incident_events WHERE incident_id = :i"),
                               {"i": inc.id}).scalars().all()
        aviso = conn.execute(text("SELECT texto FROM notificacoes WHERE id > :d AND tipo = 'chamado_aberto'"),
                             {"d": banco}).scalar()
    assert inc.clients == 40
    assert any("não tem pai cadastrado (órfão)" in e for e in eventos)
    assert "Atenção: equipamento sem pai cadastrado" in aviso
    d = client.get(f"/incidents/{inc.id}", headers=autenticar("noc")).json()
    assert d["root"]["orfao"] is True
    # um chamado comum (equipamento com pai) não traz o aviso
    restore_all(engine)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))
    assert desfazer(engine, imp["importacao"], "teste")["removidos"] == 2
    inject_fault(engine, "OLT-02")
    for _ in range(DOWN_AFTER):
        run_cycle(engine)
    with engine.connect() as conn:
        assert not any("órfão" in e for e in conn.execute(text("SELECT description FROM incident_events")).scalars())
