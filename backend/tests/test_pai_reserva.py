"""Caminho redundante: com um pai reserva, o equipamento só cai junto se os dois pais caírem."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.correlation import Node, correlate, descendants, fail, isolados, root_causes
from app.cycle import DOWN_AFTER, inject_fault, run_cycle
from app.db import engine
from app.main import app
from app.repository import load_rede, restore_all
from app.topology_import import ImportacaoInvalida, carregar_existentes, desfazer, importar, previa

client = TestClient(app)
PLAT = "(SELECT id FROM provedores WHERE plataforma)"


def _rede():
    """Backbone -> POP-A e POP-B; OLT-1 só no POP-A; OLT-X no POP-A com reserva no POP-B."""
    nos = [Node("Backbone", "router"), Node("POP-A", "pop", "Backbone"), Node("POP-B", "pop", "Backbone"),
           Node("OLT-1", "olt", "POP-A"), Node("CTO-1", "cto", "OLT-1", 50),
           Node("OLT-X", "olt", "POP-A", reserva="POP-B"), Node("CTO-X", "cto", "OLT-X", 100)]
    return {n.name: n for n in nos}


# ---------- correlação ----------
def test_sem_reserva_isolados_e_o_mesmo_que_descendentes():
    rede = {n.name: n for n in [Node("A", "router"), Node("B", "pop", "A"), Node("C", "cto", "B", 10)]}
    assert isolados(rede, {"B"}) == sorted(["B"] + descendants(rede, "B"))


def test_pai_principal_cai_e_quem_tem_reserva_segue_no_ar():
    rede = _rede()
    assert isolados(rede, {"POP-A"}) == ["CTO-1", "OLT-1", "POP-A"]
    fail(rede, "POP-A")
    assert rede["OLT-X"].status == "up" and rede["CTO-X"].status == "up"
    [inc] = correlate(rede)
    assert (inc.root, inc.clients, sorted(inc.suppressed)) == ("POP-A", 50, ["CTO-1", "OLT-1"])


def test_os_dois_pais_caem_e_o_ramo_inteiro_cai():
    rede = _rede()
    fail(rede, "POP-A")
    fail(rede, "POP-B")
    assert rede["OLT-X"].status == "down"
    impacto = {i.root: (i.clients, sorted(i.suppressed)) for i in correlate(rede)}
    assert impacto == {"POP-A": (150, ["CTO-1", "CTO-X", "OLT-1", "OLT-X"]), "POP-B": (0, [])}


def test_com_o_reserva_no_ar_a_queda_do_equipamento_e_dele_mesmo():
    rede = _rede()
    fail(rede, "POP-A")
    for n in ("OLT-X", "CTO-X"):                   # a OLT-X caiu de verdade, com o POP-B no ar
        rede[n].status = "down"
    assert root_causes(rede) == ["OLT-X", "POP-A"]
    impacto = {i.root: i.clients for i in correlate(rede)}
    assert impacto == {"POP-A": 50, "OLT-X": 100}  # sem contar duas vezes


# ---------- com o banco ----------
@pytest.fixture
def banco():
    with engine.connect() as conn:
        if len(carregar_existentes(conn)) != 18:
            pytest.skip("rode simulator/seed.py antes")
        ultimo = conn.execute(text("SELECT coalesce(max(id), 0) FROM topology_imports")).scalar()
    restore_all(engine)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))
    yield
    restore_all(engine)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))
        conn.execute(text(f"UPDATE devices SET backup_parent_id = NULL WHERE provedor_id = {PLAT}"))
        conn.execute(text(f"DELETE FROM devices WHERE provedor_id = {PLAT} AND name LIKE 'RES-%'"))
        conn.execute(text("DELETE FROM topology_imports WHERE id > :u"), {"u": ultimo})


def test_reserva_pelo_csv_na_simulacao_e_na_correlacao(banco):
    csv = "nome,tipo,pai,pai_reserva\nOLT-02,olt,POP-A,POP-B\n"
    linha = previa(engine, csv)["linhas"][0]
    assert (linha["acao"], linha["mudancas"]) == ("atualizar", ["pai reserva: — → POP-B"])
    imp = importar(engine, csv, "teste")
    assert load_rede(engine)["OLT-02"].reserva == "POP-B"
    assert inject_fault(engine, "POP-A") == 6        # POP-A, OLT-01 e as 4 CTOs; a OLT-02 tem outro caminho
    for _ in range(DOWN_AFTER):
        run_cycle(engine)
    rede = load_rede(engine)
    assert rede["OLT-02"].status == "up" and rede["OLT-01"].status == "down"
    with engine.connect() as conn:
        [inc] = conn.execute(text("SELECT d.name, i.clients FROM incidents i JOIN devices d ON d.id = i.root_device_id")).all()
    assert tuple(inc) == ("POP-A", 250)               # só as CTOs da OLT-01 (65+70+60+55)
    restore_all(engine)
    assert desfazer(engine, imp["importacao"], "teste")["restaurados"] == 1
    assert load_rede(engine)["OLT-02"].reserva is None


@pytest.mark.parametrize("csv, erro", [
    ("nome,tipo,pai,pai_reserva\nOLT-02,olt,POP-A,POP-A\n", "diferente do pai"),
    ("nome,tipo,pai,pai_reserva\nOLT-02,olt,POP-A,OLT-02\n", "próprio pai reserva"),
    ("nome,tipo,pai,pai_reserva\nOLT-02,olt,POP-A,CTO-05\n", "laço"),
    ("nome,tipo,pai,pai_reserva\nOLT-02,olt,POP-A,NAO-EXISTE\n", "não existe"),
    ("nome,tipo,pai,pai_reserva\nBackbone,router,,POP-A\n", "raiz"),
])
def test_validacoes_do_pai_reserva(banco, csv, erro):
    r = previa(engine, csv)
    assert not r["valido"] and any(erro in e for e in r["linhas"][0]["erros"])
    with pytest.raises(ImportacaoInvalida):
        importar(engine, csv, "teste")


def test_desfazer_nao_apaga_quem_e_reserva_de_outro(banco):
    imp = importar(engine, "nome,tipo,pai\nRES-POP,pop,Backbone\n", "teste")
    importar(engine, "nome,tipo,pai,pai_reserva\nOLT-03,olt,POP-B,RES-POP\n", "teste")
    with engine.begin() as conn:      # só a última pode ser desfeita: tira a segunda do caminho sem desfazer
        conn.execute(text("UPDATE topology_imports SET undone_at = now() WHERE id > :i"), {"i": imp["importacao"]})
    from app.topology_import import DesfazerRecusado
    with pytest.raises(DesfazerRecusado, match="OLT-03"):
        desfazer(engine, imp["importacao"], "teste")


def test_api_mostra_o_reserva(banco, autenticar):
    importar(engine, "nome,tipo,pai,pai_reserva\nOLT-02,olt,POP-A,POP-B\n", "teste")
    noc = autenticar("noc")
    topo = {n["name"]: n["reserva"] for n in client.get("/topology", headers=noc).json()}
    assert topo["OLT-02"] == "POP-B" and topo["OLT-01"] is None
    assert client.get("/devices/OLT-02", headers=noc).json()["reserva"] == "POP-B"
