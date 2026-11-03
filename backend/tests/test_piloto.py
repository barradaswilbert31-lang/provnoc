"""Piloto: avaliação do chamado pelo NOC, relatório P1 a P6 e o piloto de laboratório."""
import random

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import demo_ftth, piloto, piloto_lab
from app.cycle import run_cycle
from app.db import engine
from app.main import app
from app.repository import load_rede
from app.security import create_token

client = TestClient(app)
SLUG = "teste-piloto"


@pytest.fixture
def prov():
    """Rede FTTH pequena (3 ONUs por CTO) num provedor temporário, com NOC e técnico."""
    demo_ftth.apagar(engine, SLUG)
    r = demo_ftth.criar(engine, 3, SLUG, "Teste piloto",
                        [("teste_pil_noc", "N", "noc"), ("teste_pil_tec", "T", "tecnico")])
    yield r["provedor"]
    demo_ftth.apagar(engine, SLUG)


def h(u="teste_pil_noc"):
    return {"Authorization": f"Bearer {create_token(u)}"}


def queda(pid, nome, ciclos=3):
    from app.clientes import _subarvore
    nomes = sorted(_subarvore(load_rede(engine, pid), nome))
    with engine.begin() as conn:
        conn.execute(text("UPDATE devices SET sim_fault = true WHERE provedor_id = :p AND name = ANY(CAST(:n AS text[]))"),
                     {"p": pid, "n": nomes})
    for _ in range(ciclos):
        run_cycle(engine, provedor=pid)
    with engine.connect() as conn:
        return conn.execute(text("SELECT i.id FROM incidents i JOIN devices d ON d.id = i.root_device_id "
                                 "WHERE i.provedor_id = :p AND d.name = :n"), {"p": pid, "n": nome}).scalar_one()


def test_avaliacao_pela_api(prov):
    iid = queda(prov, "PON-A1")
    assert client.post(f"/incidents/{iid}/avaliacao", headers=h("teste_pil_tec"),
                       json={"avaliacao": "correta"}).status_code == 403
    r = client.post(f"/incidents/{iid}/avaliacao", headers=h(), json={"avaliacao": "incorreta"})
    assert r.status_code == 422 and "causa raiz de verdade" in r.json()["detail"]
    assert client.post(f"/incidents/{iid}/avaliacao", headers=h(),
                       json={"avaliacao": "correta", "clientes": 5, "nota": "conferido no ERP"}).status_code == 200
    d = client.get(f"/incidents/{iid}", headers=h()).json()
    assert d["avaliacao"]["valor"] == "correta" and d["avaliacao"]["clientes"] == 5
    assert any("Avaliação do NOC: Causa raiz correta" in e["description"] for e in d["timeline"])


def test_outro_provedor_nao_avalia(prov, autenticar):
    iid = queda(prov, "CTO-A1-1")
    r = client.post(f"/incidents/{iid}/avaliacao", headers=autenticar("noc"), json={"avaliacao": "falso_alarme"})
    assert r.status_code == 404


def test_relatorio_mede_as_perguntas(prov):
    iid = queda(prov, "PON-A1")                       # 2 CTOs e 6 ONUs abaixo
    piloto.avaliar(engine, prov, iid, "correta", 5, None, "t")
    rel = client.get("/piloto/relatorio", headers=h()).json()
    p = {q["codigo"]: q for q in rel["perguntas"]}
    c = rel["chamados"][0]
    assert c["alertas_brutos"] >= 3 + 6 and c["ciclos"] == 3     # PON, 2 CTOs e as 6 ONUs; 3 ciclos até abrir
    assert p["P1"]["situacao"] == "atingida" and p["P2"]["valor"] == 100.0 and p["P3"]["valor"] == 3
    assert p["P5"]["valor"] == 20.0 and p["P5"]["situacao"] == "nao_atingida"   # o chamado diz 6, o NOC confirmou 5
    md = client.get("/piloto/relatorio.md", headers=h())
    assert md.status_code == 200 and "| P1 |" in md.text and "attachment" in md.headers["content-disposition"]
    assert client.get("/piloto/relatorio", headers=h("teste_pil_tec")).status_code == 403


def test_sorteio_e_reproduzivel(prov):
    rede = load_rede(engine, prov)
    a = piloto_lab.sortear(random.Random(5), 300, {n: v for n, v in rede.items()})
    b = piloto_lab.sortear(random.Random(5), 300, {n: v for n, v in rede.items()})
    assert [(o.tipo, o.alvo, o.inicio) for o in a] == [(o.tipo, o.alvo, o.inicio) for o in b]


def test_piloto_de_laboratorio(monkeypatch):
    monkeypatch.setattr(piloto_lab, "SLUG", "teste-piloto-lab")
    monkeypatch.setattr(piloto_lab, "USUARIOS", [])
    try:
        rel = piloto_lab.rodar(engine, ciclos=160, semente=11, onus_por_cto=5)   # 2 de 5 ONUs: menos da metade
        p = {q["codigo"]: q for q in rel["perguntas"]}
        tipos = {t["tipo"]: t for t in rel["laboratorio"]["por_tipo"]}
        for t in tipos.values():
            if t["abre"]:
                assert t["com_chamado"] == t["ocorrencias"] and t["raiz_certa"] == t["ocorrencias"], t
            else:
                assert t["chamados"] == 0, t                # ONU isolada, perda de pacote, manutenção: nada
        assert p["P2"]["situacao"] in ("atingida", "sem_dados") and p["P4"]["valor"] == 0
        assert "Ocorrências injetadas" in piloto_lab.markdown(rel)
    finally:
        demo_ftth.apagar(engine, "teste-piloto-lab")
