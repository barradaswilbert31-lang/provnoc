"""Roteadores dos clientes pela gerência TR-069: leitura do GenieACS (NBI), simulador, ficha,
reinício e o caminho pelo coletor remoto."""
import json
import threading
import urllib.parse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import acs, demo_ftth, remoto
from app.agente import ler_acs
from app.config import settings
from app.cycle import run_cycle
from app.db import engine
from app.main import app
from app.security import create_token

client = TestClient(app)
SLUG = "teste-acs"

TR098 = {
    "_id": "00259E-HG8145V5-ABCD00000001",
    "_deviceId": {"_Manufacturer": "Huawei", "_OUI": "00259E", "_ProductClass": "HG8145V5", "_SerialNumber": "ABCD00000001"},
    "_lastInform": "2026-11-03T10:00:00.000Z",
    "InternetGatewayDevice": {
        "DeviceInfo": {"UpTime": {"_value": 86400, "_type": "xsd:unsignedInt"}, "SoftwareVersion": {"_value": "V5R020C10S115"}},
        "LANDevice": {"1": {
            "WLANConfiguration": {"1": {"Enable": {"_value": True}, "Standard": {"_value": "b,g,n"}, "SSID": {"_value": "Casa da Maria"}},
                                  "5": {"Enable": {"_value": False}, "OperatingFrequencyBand": {"_value": "5GHz"}}},
            "Hosts": {"HostNumberOfEntries": {"_value": 7}, "Host": {"1": {"HostName": {"_value": "celular-da-maria"}}}}}}},
}
TR181 = {
    "_id": "A1B2C3-F670L-ZTEG00000002",
    "_deviceId": {"_Manufacturer": "ZTE", "_ProductClass": "F670L", "_SerialNumber": "ZTEG00000002"},
    "_lastInform": "2026-11-03T09:00:00Z",
    "Device": {"DeviceInfo": {"UpTime": {"_value": 120}, "SoftwareVersion": {"_value": "V9.0"}},
               "WiFi": {"Radio": {"1": {"OperatingFrequencyBand": {"_value": "2.4GHz"}},
                                  "2": {"OperatingFrequencyBand": {"_value": "5GHz"}}},
                        "SSID": {"1": {"Enable": {"_value": True}, "LowerLayers": {"_value": "Device.WiFi.Radio.1."}},
                                 "2": {"Enable": {"_value": True}, "LowerLayers": {"_value": "Device.WiFi.Radio.2."}}}},
               "Hosts": {"HostNumberOfEntries": {"_value": 2}}},
}


# ---------- leitura do documento da NBI ----------
def test_interpretar_tr098_sem_dados_pessoais():
    l = acs.interpretar(TR098)
    assert (l.serie, l.modelo, l.fabricante, l.uptime_s, l.aparelhos) == ("ABCD00000001", "HG8145V5", "Huawei", 86400, 7)
    assert l.wifi == [{"banda": "2,4 GHz", "ativo": True}, {"banda": "5 GHz", "ativo": False}]
    assert l.ultimo_contato == datetime(2026, 11, 3, 10, 0, tzinfo=timezone.utc)
    assert "Maria" not in json.dumps(l.__dict__, default=str)          # nem o nome da rede, nem o do aparelho


def test_interpretar_tr181():
    l = acs.interpretar(TR181)
    assert l.wifi == [{"banda": "2,4 GHz", "ativo": True}, {"banda": "5 GHz", "ativo": True}]
    assert (l.uptime_s, l.aparelhos, l.firmware) == (120, 2, "V9.0")


def test_tabela_dos_roteadores_nao_guarda_dados_pessoais():
    with engine.connect() as conn:
        colunas = set(conn.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'cpes'")).scalars())
    assert not colunas & {"ssid", "mac", "hostname", "ip", "senha", "wifi_senha"}


# ---------- cliente da NBI contra um GenieACS falso ----------
@pytest.fixture
def nbi():
    pedidos = []

    class Nbi(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            u = urllib.parse.urlsplit(self.path)
            q = json.loads(urllib.parse.parse_qs(u.query)["query"][0])
            pedidos.append(("GET", u.path, q, self.headers.get("Authorization")))
            series = set(q["_deviceId._SerialNumber"]["$in"])
            corpo = json.dumps([d for d in (TR098, TR181) if d["_deviceId"]["_SerialNumber"] in series]).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(corpo)

        def do_POST(self):
            corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            pedidos.append(("POST", self.path, corpo, None))
            self.send_response(200 if "HG8145V5" in self.path else 202)
            self.end_headers()

    srv = HTTPServer(("127.0.0.1", 0), Nbi)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", pedidos
    srv.shutdown()


def test_genieacs_le_e_reinicia(nbi):
    url, pedidos = nbi
    g = acs.GenieAcs(url, "acs-leitor", "segredo")
    lidas = g.ler([acs.CpeEsperado("ABCD00000001"), acs.CpeEsperado("ZTEG00000002"), acs.CpeEsperado("NAOEXISTE001")])
    assert sorted(l.serie for l in lidas) == ["ABCD00000001", "ZTEG00000002"]
    assert pedidos[0][3].startswith("Basic ")
    assert g.reiniciar(TR098["_id"]) == (True, "O roteador recebeu o pedido e está reiniciando")
    ok, msg = g.reiniciar(TR181["_id"])
    assert ok and "próxima vez" in msg
    assert pedidos[1][2] == {"name": "reboot"} and "connection_request" in pedidos[1][1]


def test_genieacs_fora_do_ar():
    with pytest.raises(acs.AcsFalhou):
        acs.GenieAcs("http://127.0.0.1:9", timeout=0.5).ler([acs.CpeEsperado("ABCD00000001")])
    with pytest.raises(ValueError):
        acs.GenieAcs("ftp://acs")
    with pytest.raises(ValueError):
        acs.GenieAcs("http://usuario:senha@acs:7557")


# ---------- simulador, ficha e reinício ----------
@pytest.fixture
def prov():
    demo_ftth.apagar(engine, SLUG)
    pid = demo_ftth.criar(engine, 3, SLUG, "Teste ACS", [("teste_acs_noc", "N", "noc"), ("teste_acs_gestor", "G", "gestor")])["provedor"]
    yield pid
    demo_ftth.apagar(engine, SLUG)


def h(u="teste_acs_noc"):
    return {"Authorization": f"Bearer {create_token(u)}"}


def cliente(pid, codigo="100001"):
    with engine.connect() as conn:
        return conn.execute(text("SELECT id FROM clientes WHERE provedor_id = :p AND codigo = :c"), {"p": pid, "c": codigo}).scalar_one()


def test_roteador_simulado_na_ficha_e_reinicio(prov, monkeypatch):
    monkeypatch.setattr(settings, "enable_simulation", True)
    cid = cliente(prov)
    r = client.get(f"/clientes/{cid}", headers=h()).json()["roteador"]
    assert r["modo"] == "simulado" and r["cpe"]["aparelhos"] >= 1 and len(r["cpe"]["wifi"]) == 2
    t = client.post(f"/clientes/{cid}/roteador/reiniciar", headers=h()).json()
    assert t["estado"] == "feita"
    assert client.get(f"/clientes/{cid}", headers=h()).json()["roteador"]["cpe"]["uptime_s"] == 0
    assert client.post(f"/clientes/{cid}/roteador/reiniciar", headers={"Authorization": "x"}).status_code == 401
    # Wi-Fi desligado: a sugestão para um cliente verde muda
    client.post(f"/simulate/roteador/{cid}/wifi_desligado", headers=h())
    run_cycle(engine, provedor=prov)
    f = client.get(f"/clientes/{cid}", headers=h()).json()
    assert f["cor"] == "verde" and "Wi-Fi do roteador está desligado" in f["sugestao"]["texto"]
    client.post(f"/simulate/roteador/{cid}/sem_contato", headers=h())
    run_cycle(engine, provedor=prov)
    assert client.get(f"/clientes/{cid}", headers=h()).json()["roteador"]["cpe"]["sem_contato"] is True


def test_so_o_gestor_escolhe_o_modo_e_sem_url(prov):
    assert client.put("/acesso/acs", headers=h(), json={"acs": "genieacs"}).status_code == 403
    assert client.put("/acesso/acs", headers=h("teste_acs_gestor"), json={"acs": "http://10.0.0.1"}).status_code == 422
    r = client.put("/acesso/acs", headers=h("teste_acs_gestor"), json={"acs": "genieacs"}).json()
    assert r["acs"] == "genieacs" and r["acs_onde"] == "coletor"


# ---------- caminho pelo coletor remoto ----------
def test_coletor_le_o_acs_e_executa_o_reinicio(prov, monkeypatch):
    monkeypatch.setattr(settings, "acs_url", None)
    with engine.begin() as conn:
        conn.execute(text("UPDATE provedores SET acs = 'genieacs' WHERE id = :p"), {"p": prov})
        conn.execute(text("UPDATE devices SET ip = '10.88.0.1' WHERE provedor_id = :p AND name = 'Borda-FTTH'"), {"p": prov})
    _, token = remoto.registrar(engine, "coletor-acs", prov)
    hc = {"Authorization": f"Bearer {token}"}
    cid = cliente(prov)
    with engine.connect() as conn:
        serie = conn.execute(text("SELECT numero_serie FROM onus WHERE cliente_id = :c"), {"c": cid}).scalar_one()
    cfg = client.get("/collectors/config", headers=hc).json()
    assert serie in cfg["acs"]["series"] and cfg["tarefas_acs"] == []
    agora = datetime.now(timezone.utc).isoformat()
    leitura = {"serie": serie, "acs_id": "DEV-" + serie, "modelo": "HG8145V5", "ultimo_contato": agora, "uptime_s": 500,
               "wifi": [{"banda": "2,4 GHz", "ativo": True}], "aparelhos": 4}
    lote = {"sent_at": agora, "items": [{"device": "Borda-FTTH", "icmp": {"ok": True}}],
            "acs": {"ok": True, "leituras": [leitura]}}
    assert client.post("/collectors/ingest", headers=hc, json=lote).status_code == 200
    assert client.get(f"/clientes/{cid}", headers=h()).json()["roteador"]["cpe"]["aparelhos"] == 4
    # o reinício fica pendente até o coletor buscar
    t = client.post(f"/clientes/{cid}/roteador/reiniciar", headers=h()).json()
    assert t["estado"] == "pendente"
    assert client.post(f"/clientes/{cid}/roteador/reiniciar", headers=h()).status_code == 409
    cfg = client.get("/collectors/config", headers=hc).json()
    assert cfg["tarefas_acs"] == [{"id": t["id"], "tipo": "reiniciar", "acs_id": "DEV-" + serie}]
    lote = {"sent_at": datetime.now(timezone.utc).isoformat(), "items": [{"device": "Borda-FTTH", "icmp": {"ok": True}}],
            "acs": {"ok": False, "erro": "timeout"}, "tarefas_acs": [{"id": t["id"], "ok": True, "resultado": "reiniciando"}]}
    r = client.post("/collectors/ingest", headers=hc, json=lote).json()
    assert any("Roteadores sem leitura: timeout" in m for m in r["mudancas"])
    tarefas = client.get(f"/clientes/{cid}", headers=h()).json()["roteador"]["tarefas"]
    assert tarefas[0]["estado"] == "feita" and tarefas[0]["resultado"] == "reiniciando"


def test_agente_le_o_acs_e_reinicia():
    class Falso:
        def ler(self, esperados):
            return [acs.LeituraCpe(e.serie, "ID-" + e.serie, uptime_s=10) for e in esperados] + [acs.LeituraCpe("OUTRA0000001")]

        def reiniciar(self, acs_id):
            return True, "ok " + acs_id
    cfg = {"acs": {"series": ["ABCD00000001"]}, "tarefas_acs": [{"id": 3, "tipo": "reiniciar", "acs_id": "ID-X"}]}
    lido, feitas = ler_acs(cfg, Falso())
    assert [x["serie"] for x in lido["leituras"]] == ["ABCD00000001"] and feitas == [{"id": 3, "ok": True, "resultado": "ok ID-X"}]
    lido, feitas = ler_acs(cfg, None)
    assert lido["ok"] is False and feitas[0]["ok"] is False
    assert ler_acs({}, None) == (None, [])
    remoto.Lote.model_validate({"sent_at": datetime.now(timezone.utc).isoformat(), "acs": ler_acs(cfg, Falso())[0]})
