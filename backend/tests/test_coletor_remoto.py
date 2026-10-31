import json
import shutil
import ssl
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import remoto
from app.agente import Cliente, ErroDeRede, NaoAutorizado, montar_lote, rodar, validar_url
from app.cycle import DOWN_AFTER
from app.db import engine
from app.lab import LAB_IPS, desfazer, preparar
from app.locks import trava
from app.main import app
from app.repository import load_rede, restore_all

client = TestClient(app)


# ---------- agente, sem banco ----------
@pytest.mark.parametrize("url", ["https://noc.exemplo.com.br", "https://10.0.0.5:8443/",
                                 "http://localhost:8000", "http://127.0.0.1:8000"])
def test_url_aceita(url):
    assert not validar_url(url).endswith("/")


@pytest.mark.parametrize("url", ["http://noc.exemplo.com.br", "http://10.0.0.5", "ftp://x",
                                 "https://usuario:senha@noc.exemplo.com.br", "", "noc.exemplo.com.br"])
def test_url_recusada(url):
    with pytest.raises(ValueError):
        validar_url(url)


def test_token_em_formato_errado_e_recusado():
    for token in ("", "abc", "eyJhbGciOi.jwt.de.usuario"):
        with pytest.raises(ValueError):
            Cliente("https://noc.exemplo.com.br", token)


def test_lote_no_formato_da_plataforma():
    alvos = [{"name": "OLT-01", "ip": "127.0.0.11"}, {"name": "OLT-02", "ip": "127.0.0.12"}]
    lote = montar_lote(alvos, [(True, {"rtt_ms": 2.0, "uptime_s": 9, "if_status": 1}), (False, None)])
    remoto.Lote.model_validate(lote)   # o que o agente monta, a plataforma aceita
    assert lote["items"][0]["snmp"] == {"ok": True, "rtt_ms": 2.0, "uptime_s": 9, "if_status": 1}
    assert lote["items"][1] == {"device": "OLT-02", "icmp": {"ok": False}, "snmp": {"ok": False}}


def test_agente_nao_carrega_banco_nem_env_da_plataforma():
    r = subprocess.run([sys.executable, "-c",
                        "import sys, app.agente; print([m for m in ('app.config', 'app.db', "
                        "'app.collector', 'sqlalchemy') if m in sys.modules])"],
                       capture_output=True, text=True, env={"PATH": "", "SYSTEMROOT": ""}, cwd=".")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "[]"


class _Falso:
    def __init__(self, erros):
        self.erros = list(erros)
        self.lotes = []

    def get(self, caminho):
        if self.erros:
            raise self.erros.pop(0)
        return {"intervalo": 10, "alvos": [{"name": "OLT-01", "ip": "127.0.0.11", "if_index": 1}]}

    def post(self, caminho, corpo):
        self.lotes.append(corpo)
        return {"aplicado": True, "mudancas": []}


def test_agente_para_quando_o_token_e_recusado():
    falso = _Falso([NaoAutorizado("revogado")])
    assert rodar(falso, pinger=lambda ip: True, n=5, saida=lambda *_: None) == 2
    assert falso.lotes == []


def test_agente_sobrevive_a_falha_de_rede(monkeypatch):
    monkeypatch.setattr(threading.Event, "wait", lambda self, t=None: False)  # sem esperar o intervalo
    falso = _Falso([ErroDeRede("conexão recusada")])
    assert rodar(falso, pinger=lambda ip: True, n=2, saida=lambda *_: None) == 0
    assert len(falso.lotes) == 1   # o 1º ciclo falhou, o 2º enviou


# ---------- cliente HTTP de verdade (servidor local de teste) ----------
class _Servidor(BaseHTTPRequestHandler):
    recebido = {}

    def log_message(self, *a):
        pass

    def _responder(self, codigo, corpo):
        dados = json.dumps(corpo).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self):
        _Servidor.recebido["auth"] = self.headers.get("Authorization")
        if self.headers.get("Authorization") != "Bearer pnc_valido":
            return self._responder(401, {"detail": "não autenticado"})
        self._responder(200, {"intervalo": 30, "alvos": []})


@pytest.fixture
def servidor():
    def subir(ctx=None):
        srv = HTTPServer(("127.0.0.1", 0), _Servidor)
        if ctx:
            srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servidores.append(srv)
        return srv.server_address[1]
    servidores = []
    yield subir
    for s in servidores:
        s.shutdown()


def test_cliente_envia_o_token_e_trata_401(servidor):
    porta = servidor()
    assert Cliente(f"http://127.0.0.1:{porta}", "pnc_valido").get("/collectors/config")["intervalo"] == 30
    assert _Servidor.recebido["auth"] == "Bearer pnc_valido"
    with pytest.raises(NaoAutorizado):
        Cliente(f"http://127.0.0.1:{porta}", "pnc_errado").get("/collectors/config")


def test_cliente_sem_servidor_e_erro_de_rede():
    with pytest.raises(ErroDeRede):
        Cliente("http://127.0.0.1:9", "pnc_valido", timeout=2).get("/collectors/config")


@pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl indisponível para gerar o certificado")
def test_cliente_https_verifica_o_certificado(servidor, tmp_path):
    cnf = tmp_path / "req.cnf"
    cnf.write_text("[req]\nprompt=no\ndistinguished_name=dn\nx509_extensions=ext\n"
                   "[dn]\nCN=localhost\n[ext]\nsubjectAltName=DNS:localhost,IP:127.0.0.1\n")
    chave, cert = tmp_path / "k.pem", tmp_path / "c.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-keyout", str(chave), "-out", str(cert), "-config", str(cnf)],
                   check=True, capture_output=True)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, chave)
    porta = servidor(ctx)
    url = f"https://127.0.0.1:{porta}"
    with pytest.raises(ErroDeRede):   # certificado autoassinado sem --ca: recusado
        Cliente(url, "pnc_valido").get("/collectors/config")
    assert Cliente(url, "pnc_valido", cafile=str(cert)).get("/collectors/config")["intervalo"] == 30


# ---------- plataforma, com banco ----------
def _limpar():
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))
        conn.execute(text("DELETE FROM collectors WHERE name LIKE 'teste-%'"))
        conn.execute(text("DELETE FROM audit_log WHERE action LIKE 'coletor_%' "
                          "AND at > now() - interval '10 minutes'"))


@pytest.fixture
def banco():
    try:
        restore_all(engine)
        _limpar()
        n = len(load_rede(engine))
    except SQLAlchemyError:
        pytest.skip("banco indisponível ou migração não aplicada")
    if n != 18:
        pytest.skip("rode simulator/seed.py antes")
    preparar(engine)
    yield
    restore_all(engine)
    _limpar()
    desfazer(engine)


@pytest.fixture
def coletor(banco, autenticar):
    r = client.post("/collectors/register", json={"nome": "teste-col1"}, headers=autenticar("gestor"))
    assert r.status_code == 201
    return r.json()


class ViaApi:
    """O agente falando com a API de teste, com o mesmo tratamento de erro do Cliente real."""

    def __init__(self, token):
        self.h = {"Authorization": f"Bearer {token}"}

    def _ver(self, r):
        if r.status_code == 401:
            raise NaoAutorizado(r.text)
        if r.status_code >= 400:
            raise ErroDeRede(r.text)
        return r.json()

    def get(self, caminho):
        return self._ver(client.get(caminho, headers=self.h))

    def post(self, caminho, corpo):
        return self._ver(client.post(caminho, json=corpo, headers=self.h))


def _lote(**estados):
    return {"sent_at": datetime.now(timezone.utc).isoformat(),
            "items": [{"device": n, "icmp": {"ok": ok}} for n, ok in estados.items()]}


def _estado(nome):
    with engine.connect() as conn:
        return conn.execute(text("SELECT status FROM devices WHERE provedor_id = (SELECT id FROM provedores WHERE plataforma) AND name = :n"), {"n": nome}).scalar_one()


def _incidentes():
    with engine.connect() as conn:
        return conn.execute(text("SELECT d.name AS root, i.clients, i.priority FROM incidents i "
                                 "JOIN devices d ON d.id = i.root_device_id ORDER BY i.id")).all()


def test_registro_mostra_o_token_uma_vez_e_guarda_so_o_hash(coletor):
    assert coletor["token"].startswith("pnc_") and len(coletor["token"]) > 40
    with engine.connect() as conn:
        guardado = conn.execute(text("SELECT token_hash FROM collectors WHERE id = :i"),
                                {"i": coletor["id"]}).scalar_one()
    assert guardado == remoto.hash_token(coletor["token"]) and coletor["token"] not in guardado


def test_registro_so_pelo_gestor_e_com_nome_valido(coletor, autenticar):
    assert client.post("/collectors/register", json={"nome": "teste-x"},
                       headers=autenticar("noc")).status_code == 403
    gestor = autenticar("gestor")
    assert client.post("/collectors/register", json={"nome": "teste-col1"}, headers=gestor).status_code == 409
    for ruim in ("ab", "Teste Maiúsculo", "teste;drop", "a" * 31):
        assert client.post("/collectors/register", json={"nome": ruim}, headers=gestor).status_code == 422


def test_rotas_do_coletor_exigem_token_valido(coletor, autenticar):
    for cab in ({}, {"Authorization": "Bearer pnc_inventado"},
                autenticar("noc")):   # token de pessoa não serve como token de coletor
        assert client.get("/collectors/config", headers=cab).status_code == 401
        assert client.post("/collectors/ingest", json=_lote(), headers=cab).status_code == 401
    with engine.connect() as conn:
        negados = conn.execute(text("SELECT count(*) FROM audit_log WHERE action = 'coletor_negado' "
                                    "AND at > now() - interval '1 minute'")).scalar()
    assert negados >= 6


def test_config_traz_so_equipamentos_com_ip(coletor):
    cfg = ViaApi(coletor["token"]).get("/collectors/config")
    assert sorted(a["name"] for a in cfg["alvos"]) == sorted(LAB_IPS)


def test_queda_da_olt02_pelo_agente_abre_um_chamado(coletor):
    agente = ViaApi(coletor["token"])
    cai = lambda ip: ip != LAB_IPS["OLT-02"]
    for _ in range(DOWN_AFTER):
        assert rodar(agente, pinger=cai, n=1, saida=lambda *_: None) == 0
    assert _estado("OLT-02") == "down" and _estado("CTO-05") == "down"   # CTO herda da OLT
    assert [(r.root, r.clients, r.priority) for r in _incidentes()] == [("OLT-02", 240, "Crítica")]


def test_lote_atrasado_e_recusado(coletor):
    lote = _lote(**{"OLT-02": False})
    lote["sent_at"] = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    r = client.post("/collectors/ingest", json=lote, headers=ViaApi(coletor["token"]).h)
    assert r.status_code == 422 and "relógio" in r.json()["detail"]


def test_lote_vazio_e_sinal_de_vida(coletor, autenticar):
    def situacao():
        lista = client.get("/collectors", headers=autenticar("noc")).json()
        return next(c["situacao"] for c in lista if c["nome"] == "teste-col1")
    assert situacao() == "nunca_enviou"
    resp = ViaApi(coletor["token"]).post("/collectors/ingest", _lote())
    assert resp["aplicado"] is False and situacao() == "ok"
    with engine.begin() as conn:
        conn.execute(text("UPDATE collectors SET last_seen_at = now() - interval '10 minutes' "
                          "WHERE id = :i"), {"i": coletor["id"]})
    assert situacao() == "sem_sinal"


def test_equipamento_desconhecido_ou_passivo_e_ignorado(coletor):
    resp = ViaApi(coletor["token"]).post("/collectors/ingest", _lote(**{"OLT-01": True, "CTO-05": False,
                                                                         "NAO-EXISTE": False}))
    assert sorted(resp["ignorados"]) == ["CTO-05", "NAO-EXISTE"]


def test_nada_respondeu_e_coleta_suspeita(coletor):
    agente = ViaApi(coletor["token"])
    for _ in range(DOWN_AFTER):
        resp = agente.post("/collectors/ingest", _lote(**{n: False for n in LAB_IPS}))
    assert "Coleta suspeita" in resp["mudancas"][0]
    assert _incidentes() == [] and _estado("Backbone") == "up"


def test_lote_espera_a_trava_do_ciclo(coletor):
    with trava(engine, "ciclo"):
        resp = ViaApi(coletor["token"]).post("/collectors/ingest", _lote(**{"OLT-01": True}))
    assert resp["aplicado"] is False and resp["motivo"] == "outro ciclo em andamento"


def test_revogar_derruba_o_token_na_hora(coletor, autenticar):
    agente = ViaApi(coletor["token"])
    assert client.post(f"/collectors/{coletor['id']}/revogar", headers=autenticar("noc")).status_code == 403
    assert client.post(f"/collectors/{coletor['id']}/revogar", headers=autenticar("gestor")).status_code == 200
    assert rodar(agente, pinger=lambda ip: True, n=1, saida=lambda *_: None) == 2
    assert client.post("/collectors/999999/revogar", headers=autenticar("gestor")).status_code == 404
