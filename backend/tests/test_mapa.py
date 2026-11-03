"""Mapa da rede: posição dos equipamentos e as posições da rede de demonstração."""
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import demo_ftth
from app.db import engine
from app.main import CSP, app

client = TestClient(app)


def test_posicionar_e_tirar_do_mapa(autenticar):
    noc = autenticar("noc")
    r = client.put("/devices/OLT-01/posicao", headers=noc, json={"latitude": -1.4365, "longitude": -48.4705})
    assert r.status_code == 200
    olt = next(n for n in client.get("/topology", headers=noc).json() if n["name"] == "OLT-01")
    assert (olt["latitude"], olt["longitude"]) == (-1.4365, -48.4705)
    assert client.put("/devices/OLT-01/posicao", headers=noc, json={"latitude": -1.4}).status_code == 422
    assert client.put("/devices/OLT-01/posicao", headers=noc, json={"latitude": 91, "longitude": 0}).status_code == 422
    assert client.put("/devices/NAO-EXISTE/posicao", headers=noc, json={"latitude": 0, "longitude": 0}).status_code == 404
    assert client.put("/devices/OLT-01/posicao", headers=autenticar("tecnico"), json={}).status_code == 403
    assert client.put("/devices/OLT-01/posicao", headers=noc, json={}).status_code == 200      # tira do mapa
    olt = next(n for n in client.get("/topology", headers=noc).json() if n["name"] == "OLT-01")
    assert olt["latitude"] is None
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM audit_log WHERE action = 'equipamento_posicao' "
                                 "AND object = 'OLT-01'")).scalar() >= 2


def test_posicoes_da_demonstracao_cobrem_a_rede():
    pos = demo_ftth.posicoes()
    assert set(pos) == {n for n, _, _ in demo_ftth.rede()}
    assert all(-1.5 < la < -1.35 and -48.52 < lo < -48.4 for la, lo in pos.values())   # região de Belém


def test_mapa_so_libera_imagens_do_openstreetmap():
    assert "img-src 'self' data: https://tile.openstreetmap.org;" in CSP
    assert "script-src 'self';" in CSP
