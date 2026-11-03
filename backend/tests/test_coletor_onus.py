"""Coletor remoto lendo as ONUs: a plataforma diz quais OLTs ler, o coletor lê dentro da rede
do provedor e manda as leituras no lote."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import demo_ftth, remoto
from app.adaptadores import LeituraFalhou, LeituraOnu
from app.agente import ler_onus, montar_lote, rodar
from app.db import engine
from app.main import app

client = TestClient(app)
SLUG = "teste-coletor-onus"


@pytest.fixture
def prov():
    """Rede FTTH com 3 ONUs por CTO. OLT-A é lida por SNMP (pelo coletor); OLT-B, pelo simulador."""
    demo_ftth.apagar(engine, SLUG)
    pid = demo_ftth.criar(engine, 3, SLUG, "Teste coletor ONUs", [])["provedor"]
    with engine.begin() as conn:
        conn.execute(text("UPDATE devices SET ip = '10.77.0.1', adaptador = 'snmp-lab' WHERE provedor_id = :p "
                          "AND name = 'OLT-A'"), {"p": pid})
    _, token = remoto.registrar(engine, "coletor-onus", pid)
    yield pid, {"Authorization": f"Bearer {token}"}
    demo_ftth.apagar(engine, SLUG)


def series(pid, olt_prefixo):
    with engine.connect() as conn:
        return conn.execute(text("SELECT o.numero_serie FROM onus o JOIN devices d ON d.id = o.device_id "
                                 "WHERE o.provedor_id = :p AND d.name LIKE :n ORDER BY 1"),
                            {"p": pid, "n": f"CTO-{olt_prefixo}%"}).scalars().all()


def estado(pid, serie):
    with engine.connect() as conn:
        return conn.execute(text("SELECT status, motivo, rx_dbm FROM onus WHERE provedor_id = :p AND numero_serie = :s"),
                            {"p": pid, "s": serie}).one()


def lote(onus):
    return {"sent_at": datetime.now(timezone.utc).isoformat(),
            "items": [{"device": "OLT-A", "icmp": {"ok": True}}], "onus": onus}


def test_config_lista_so_as_olts_lidas_pelo_coletor(prov):
    pid, h = prov
    cfg = client.get("/collectors/config", headers=h).json()
    assert [o["nome"] for o in cfg["olts"]] == ["OLT-A"]          # a OLT-B é do simulador, na plataforma
    assert cfg["olts"][0]["ip"] == "10.77.0.1" and cfg["olts"][0]["adaptador"] == "snmp-lab"
    assert cfg["olts"][0]["onus"] == series(pid, "A") and len(cfg["olts"][0]["onus"]) == 24


def test_leituras_do_coletor_atualizam_as_onus(prov):
    pid, h = prov
    sa = series(pid, "A")
    leituras = [{"serie": s, "status": "online", "rx_dbm": -19.5} for s in sa]
    leituras[0] = {"serie": sa[0], "status": "offline", "motivo": "dying_gasp"}
    r = client.post("/collectors/ingest", headers=h, json=lote([{"olt": "OLT-A", "ok": True, "leituras": leituras}]))
    assert r.status_code == 200 and r.json()["aplicado"]
    assert estado(pid, sa[0])[:2] == ("offline", "dying_gasp")
    assert estado(pid, sa[1]) == ("online", None, -19.5)
    assert estado(pid, series(pid, "B")[0])[0] == "online"           # o simulador da OLT-B rodou aqui


def test_cto_cai_pelas_leituras_do_coletor(prov):
    pid, h = prov
    sa = series(pid, "A")
    cto = set(sa[:3])                                                 # as 3 ONUs da CTO-A1-1
    leituras = [{"serie": s, "status": "offline" if s in cto else "online", "motivo": "los" if s in cto else None,
                 "rx_dbm": None if s in cto else -18.0} for s in sa]
    for _ in range(3):
        client.post("/collectors/ingest", headers=h, json=lote([{"olt": "OLT-A", "ok": True, "leituras": leituras}]))
    with engine.connect() as conn:
        raizes = conn.execute(text("SELECT d.name FROM incidents i JOIN devices d ON d.id = i.root_device_id "
                                   "WHERE i.provedor_id = :p AND i.status = 'open'"), {"p": pid}).scalars().all()
    assert raizes == ["CTO-A1-1"]


def test_olt_que_o_coletor_nao_leu_fica_sem_leitura(prov):
    pid, h = prov
    sa = series(pid, "A")
    client.post("/collectors/ingest", headers=h, json=lote([{"olt": "OLT-A", "ok": True,
        "leituras": [{"serie": s, "status": "online", "rx_dbm": -20.0} for s in sa]}]))
    r = client.post("/collectors/ingest", headers=h, json=lote([{"olt": "OLT-A", "ok": False, "erro": "timeout"}]))
    assert estado(pid, sa[0])[0] == "sem_leitura"                     # cinza: sem conclusão
    assert any("OLT-A sem leitura" in m for m in r.json()["mudancas"])
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM incidents WHERE provedor_id = :p"), {"p": pid}).scalar() == 0


def test_leitura_invalida_e_recusada(prov):
    _, h = prov
    ruim = lote([{"olt": "OLT-A", "ok": True, "leituras": [{"serie": "abc; drop", "status": "online"}]}])
    assert client.post("/collectors/ingest", headers=h, json=ruim).status_code == 422
    ruim = lote([{"olt": "OLT-A", "ok": True, "leituras": [{"serie": "ABCD00000001", "status": "talvez"}]}])
    assert client.post("/collectors/ingest", headers=h, json=ruim).status_code == 422


# ---------- agente ----------
class Adaptador:
    def __init__(self, falhar=False):
        self.falhar = falhar

    def ler(self, olt):
        if self.falhar:
            raise LeituraFalhou("sem resposta")
        return [LeituraOnu(o.serie, "online", None, -21.0) for o in olt.onus] + [LeituraOnu("NAOCADASTRADA1", "online")]


def test_agente_le_e_manda_so_as_onus_cadastradas():
    olts = [{"nome": "OLT-1", "ip": "10.0.0.1", "adaptador": "snmp-lab", "onus": ["ABCD00000001"]},
            {"nome": "OLT-2", "ip": "10.0.0.2", "adaptador": "snmp-lab", "onus": []},
            {"nome": "OLT-3", "ip": "10.0.0.3", "adaptador": "outro", "onus": []}]
    fabrica = {"snmp-lab": Adaptador()}.get
    saida = ler_onus(olts[:1] + olts[2:], fabrica)
    assert saida[0] == {"olt": "OLT-1", "ok": True, "leituras": [
        {"serie": "ABCD00000001", "status": "online", "motivo": None, "rx_dbm": -21.0}]}
    assert saida[1]["ok"] is False and "não lê" in saida[1]["erro"]
    assert ler_onus(olts[1:2], {"snmp-lab": Adaptador(falhar=True)}.get)[0] == {"olt": "OLT-2", "ok": False,
                                                                              "erro": "sem resposta"}
    remoto.Lote.model_validate(montar_lote([], [], saida))           # o que o agente monta, a plataforma aceita


def test_laco_do_agente_manda_as_onus_no_lote():
    enviados = []

    class Cliente:
        def get(self, caminho):
            return {"intervalo": 60, "alvos": [], "olts": [
                {"nome": "OLT-1", "ip": "10.0.0.1", "adaptador": "snmp-lab", "onus": ["ABCD00000001"]}]}

        def post(self, caminho, corpo):
            enviados.append(corpo)
            return {}
    linhas = []
    rodar(Cliente(), n=1, saida=linhas.append, fabrica_olt={"snmp-lab": Adaptador()}.get)
    assert enviados[0]["onus"][0]["leituras"][0]["serie"] == "ABCD00000001"
    assert "ONUs de 1/1 OLT(s) lidas" in linhas[0]


def test_so_o_snmp_vai_para_o_coletor():
    from app.adaptadores import Snmp, para_coletor
    a = para_coletor("snmp-lab", "comunidade-do-coletor", 1161, 2.0)
    assert isinstance(a, Snmp) and a._credencial == "comunidade-do-coletor" and a._porta == 1161
    assert para_coletor("simulado", "x", 161, 1.0) is None          # o simulador usa o banco: fica na plataforma
