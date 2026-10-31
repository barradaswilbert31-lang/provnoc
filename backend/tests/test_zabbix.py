import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import zabbix
from app.config import Settings, settings
from app.db import engine
from app.main import app
from app.repository import load_rede, restore_all
from app.topology_import import carregar_existentes
from app.zabbix import ClienteZabbix, ZabbixErro, para_csv

# Resposta real do host.get de um Zabbix 7.0.32 (grupo ProvNOC do laboratório)
HOSTS_REAIS = json.loads((Path(__file__).parent / "dados" / "zabbix_7.0_host_get.json").read_text(encoding="utf-8"))
EXISTENTES = {"Backbone": {"type": "router", "parent": None, "ip": "10.20.0.1", "clients": 0},
              "POP-B": {"type": "pop", "parent": "Backbone", "ip": "10.20.0.3", "clients": 0},
              "OLT-03": {"type": "olt", "parent": "POP-B", "ip": "10.20.0.13", "clients": 0}}
client = TestClient(app)


def _linhas(csv_texto):
    return [linha.split(";") for linha in csv_texto.strip().splitlines()[1:]]


# ---------- conversão (sem rede) ----------
def test_hosts_reais_viram_csv_e_ignorados_com_motivo():
    conteudo, ignorados = para_csv(HOSTS_REAIS, EXISTENTES)
    assert conteudo.splitlines()[0] == "nome;tipo;pai;ip;clientes"
    assert _linhas(conteudo) == [
        ["OLT-03", "olt", "POP-B", "127.0.0.13", "0"],      # sem tag de pai: mantém o atual
        ["POP-B", "pop", "Backbone", "10.20.0.3", "0"],
        ["ZBX-CTO-13", "cto", "ZBX-OLT-04", "", "20"],      # passiva, sem interface
        ["ZBX-OLT-04", "olt", "POP-B", "127.0.0.14", ""]]
    assert {i["host"]: i["motivo"] for i in ignorados} == {
        "ZBX-DESATIVADO": "host desativado no Zabbix",
        "ZBX-SEM-PAI": "equipamento novo sem a tag provnoc:pai",
        "ZBX-SEM-TAG": "sem a tag provnoc:tipo"}


def _host(nome, tags, interfaces=(), status="0"):
    return {"host": nome, "status": status, "interfaces": list(interfaces),
            "tags": [{"tag": "provnoc:" + k, "value": v} for k, v in tags.items()]}


def test_tag_ausente_nao_apaga_dado_existente():
    existentes = {"CTO-05": {"type": "cto", "parent": "OLT-02", "ip": None, "clients": 60},
                  "OLT-02": {"type": "olt", "parent": "POP-A", "ip": "10.20.0.12", "clients": 0}}
    dns = {"ip": "", "dns": "olt02.provedor", "type": "2", "main": "1", "useip": "0"}
    conteudo, _ = para_csv([_host("CTO-05", {"tipo": "cto"}), _host("OLT-02", {"tipo": "olt"}, [dns])], existentes)
    assert _linhas(conteudo) == [["CTO-05", "cto", "OLT-02", "", "60"], ["OLT-02", "olt", "POP-A", "10.20.0.12", "0"]]


def test_interface_snmp_tem_prioridade():
    ifs = [{"ip": "10.0.0.1", "type": "1", "main": "1", "useip": "1"},
           {"ip": "10.0.0.2", "type": "2", "main": "1", "useip": "1"},
           {"ip": "10.0.0.3", "type": "2", "main": "0", "useip": "1"}]
    conteudo, _ = para_csv([_host("R1", {"tipo": "router", "pai": ""}, ifs)], {})
    assert _linhas(conteudo) == [["R1", "router", "", "10.0.0.2", ""]]


def test_limite_de_hosts():
    muitos = [_host(f"H{i}", {"tipo": "cto", "pai": "X"}) for i in range(501)]
    with pytest.raises(ZabbixErro, match="ZABBIX_GROUP"):
        para_csv(muitos, {})


def test_valores_estranhos_do_zabbix_viram_erro_na_analise_e_nao_no_banco(monkeypatch):
    from app.topology_import import analisar
    conteudo, _ = para_csv([_host("X;DROP", {"tipo": "olt", "pai": "POP-B"}),
                            _host("Y", {"tipo": "satelite", "pai": "POP-B"}),
                            _host("Z", {"tipo": "cto", "pai": "POP-B", "clientes": "-3"})], EXISTENTES)
    relatorio, aplicaveis = analisar(conteudo, EXISTENTES)
    assert not relatorio["valido"] and aplicaveis == [] and relatorio["resumo"]["erro"] == 3


# ---------- cliente JSON-RPC (servidor falso em loopback) ----------
class _ZabbixFalso(BaseHTTPRequestHandler):
    modo = "ok"
    recebido: list = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        pedido = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _ZabbixFalso.recebido.append((self.headers.get("Authorization"), pedido["method"], pedido["params"]))
        if _ZabbixFalso.modo == "http500":
            self.send_response(500)
            self.end_headers()
            return
        if _ZabbixFalso.modo == "lixo":
            corpo = b"<html>nao sou json</html>"
        elif self.headers.get("Authorization") != "Bearer token-certo":
            corpo = json.dumps({"jsonrpc": "2.0", "id": 1, "error": {
                "code": -32602, "message": "Invalid params.", "data": "Session terminated, re-login, please."}}).encode()
        elif pedido["method"] == "hostgroup.get":
            achou = pedido["params"]["filter"]["name"] == ["ProvNOC"]
            corpo = json.dumps({"jsonrpc": "2.0", "id": 1, "result": [{"groupid": "22"}] if achou else []}).encode()
        else:
            corpo = json.dumps({"jsonrpc": "2.0", "id": 1, "result": HOSTS_REAIS}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)


@pytest.fixture
def zabbix_falso():
    _ZabbixFalso.modo, _ZabbixFalso.recebido = "ok", []
    srv = HTTPServer(("127.0.0.1", 0), _ZabbixFalso)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_cliente_usa_o_token_e_filtra_o_grupo(zabbix_falso):
    hosts = ClienteZabbix(zabbix_falso, "token-certo").hosts("ProvNOC")
    assert len(hosts) == 7
    (auth, m1, p1), (_, m2, p2) = _ZabbixFalso.recebido
    assert auth == "Bearer token-certo" and m1 == "hostgroup.get" and m2 == "host.get"
    assert p2["groupids"] == ["22"]


@pytest.mark.parametrize("modo, token, grupo, trecho", [
    ("ok", "token-errado", None, "ZABBIX_TOKEN"),
    ("ok", "token-certo", "NAO-EXISTE", "não existe"),
    ("http500", "token-certo", None, "HTTP 500"),
    ("lixo", "token-certo", None, "não é JSON"),
])
def test_erros_do_zabbix_viram_mensagem_clara(zabbix_falso, modo, token, grupo, trecho):
    _ZabbixFalso.modo = modo
    with pytest.raises(ZabbixErro, match=trecho):
        ClienteZabbix(zabbix_falso, token).hosts(grupo)


def test_zabbix_fora_do_ar():
    with pytest.raises(ZabbixErro, match="sem conexão"):
        ClienteZabbix("http://127.0.0.1:9", "token-certo", timeout=2).hosts()


@pytest.mark.parametrize("url", ["http://zabbix.provedor.com.br", "ftp://x", "https://u:s@zabbix.x"])
def test_url_sem_https_e_recusada(url):
    with pytest.raises(ValueError):
        ClienteZabbix(url, "t")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="postgresql+pg8000://u:p@h/d", jwt_secret="x" * 32, zabbix_url=url)


def test_token_nao_aparece_na_configuracao():
    s = Settings(_env_file=None, database_url="postgresql+pg8000://u:p@h/d", jwt_secret="x" * 32,
                 zabbix_url="https://zabbix.provedor.com.br", zabbix_token="segredo-do-zabbix-123")
    assert s.zabbix_configurado and "segredo-do-zabbix-123" not in repr(s)


# ---------- API, com banco ----------
@pytest.fixture
def banco():
    try:
        restore_all(engine)
        n = len(load_rede(engine))
    except SQLAlchemyError:
        pytest.skip("banco indisponível ou migração não aplicada")
    if n != 18:
        pytest.skip("rode simulator/seed.py antes")
    with engine.connect() as conn:
        foto = carregar_existentes(conn)
        ultimo = conn.execute(text("SELECT coalesce(max(id), 0) FROM topology_imports")).scalar()
    yield
    with engine.begin() as conn:
        for nome, a in foto.items():
            conn.execute(text("UPDATE devices SET type = :t, ip = CAST(:ip AS inet), clients = :c, "
                              "parent_id = (SELECT id FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name = :p) WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name = :n"),
                         {"t": a["type"], "ip": a["ip"], "c": a["clients"], "p": a["parent"], "n": nome})
        conn.execute(text("DELETE FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name LIKE 'ZBX-%'"))
        conn.execute(text("DELETE FROM topology_imports WHERE id > :u"), {"u": ultimo})
        conn.execute(text("DELETE FROM audit_log WHERE action IN ('zabbix_falhou') AND at > now() - interval '5 minutes'"))
    restore_all(engine)


@pytest.fixture
def com_zabbix(monkeypatch, zabbix_falso):
    monkeypatch.setattr(settings, "zabbix_url", zabbix_falso)
    monkeypatch.setattr(settings, "zabbix_token", SecretStr("token-certo"))
    monkeypatch.setattr(settings, "zabbix_group", "ProvNOC")


def test_api_sem_zabbix_configurado(banco, autenticar, monkeypatch):
    monkeypatch.setattr(settings, "zabbix_url", None)
    noc = autenticar("noc")
    assert client.get("/topology/import/zabbix", headers=noc).json()["configurado"] is False
    r = client.post("/topology/import/zabbix/preview", headers=noc)
    assert r.status_code == 503 and "ZABBIX_URL" in r.json()["detail"]


def test_api_previa_do_zabbix_confirmar_e_desfazer(banco, autenticar, com_zabbix):
    noc, ges = autenticar("noc"), autenticar("gestor")
    assert client.get("/topology/import/zabbix", headers=noc).json() == {"configurado": True, "grupo": "ProvNOC"}
    r = client.post("/topology/import/zabbix/preview", headers=noc).json()
    assert r["hosts"] == 7 and len(r["ignorados"]) == 3
    assert r["previa"]["valido"] and r["previa"]["resumo"] == {"criar": 2, "atualizar": 1, "igual": 1, "erro": 0}
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name LIKE 'ZBX-%'")).scalar() == 0  # prévia não grava
    imp = client.post("/topology/import", json={"conteudo": r["conteudo"], "origem": "zabbix"}, headers=noc).json()
    assert imp["criados"] == 2 and imp["atualizados"] == 1
    topo = {t["name"]: t for t in client.get("/topology", headers=noc).json()}
    assert topo["ZBX-CTO-13"]["parent"] == "ZBX-OLT-04" and topo["ZBX-OLT-04"]["parent"] == "POP-B"
    auditoria = client.get("/audit", headers=ges).json()
    assert any(a["action"] == "topologia_importada" and a["detail"].startswith("zabbix:") for a in auditoria)
    d = client.post(f"/topology/imports/{imp['importacao']}/desfazer", headers=noc)
    assert d.status_code == 200 and d.json() == {"importacao": imp["importacao"], "removidos": 2, "restaurados": 1}


def test_api_zabbix_fora_do_ar_e_auditado(banco, autenticar, com_zabbix, monkeypatch):
    monkeypatch.setattr(settings, "zabbix_url", "http://127.0.0.1:9")
    r = client.post("/topology/import/zabbix/preview", headers=autenticar("noc"))
    assert r.status_code == 502 and "Zabbix" in r.json()["detail"]
    acoes = [a["action"] for a in client.get("/audit", headers=autenticar("gestor")).json()]
    assert "zabbix_falhou" in acoes


def test_api_tecnico_nao_usa_o_zabbix(banco, autenticar, com_zabbix):
    tec = autenticar("tecnico")
    assert client.get("/topology/import/zabbix", headers=tec).status_code == 403
    assert client.post("/topology/import/zabbix/preview", headers=tec).status_code == 403


# ---------- Zabbix real (opcional) ----------
@pytest.mark.skipif(not (os.environ.get("PROVNOC_ZABBIX_URL") and os.environ.get("PROVNOC_ZABBIX_TOKEN")),
                    reason="defina PROVNOC_ZABBIX_URL e PROVNOC_ZABBIX_TOKEN para testar contra um Zabbix real")
def test_contra_o_zabbix_real():
    z = ClienteZabbix(os.environ["PROVNOC_ZABBIX_URL"], os.environ["PROVNOC_ZABBIX_TOKEN"])
    hosts = z.hosts(os.environ.get("PROVNOC_ZABBIX_GROUP") or None)
    assert hosts and all("host" in h and "tags" in h and "interfaces" in h for h in hosts)
    with pytest.raises(ZabbixErro, match="ZABBIX_TOKEN"):
        ClienteZabbix(os.environ["PROVNOC_ZABBIX_URL"], "token-invalido").hosts()
