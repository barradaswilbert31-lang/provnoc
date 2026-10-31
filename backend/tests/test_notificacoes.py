"""Avisos por Telegram e e-mail, contra um Telegram e um servidor SMTP falsos na própria máquina."""
import json
import socketserver
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text

from app import backup, notificacoes, remoto
from app.config import settings
from app.cycle import DOWN_AFTER, UP_AFTER, inject_fault, repair_fault, run_cycle
from app.db import engine
from app.main import app
from app.repository import restore_all
from app.scheduler import Agendador

client = TestClient(app)
TOKEN = "123456:token-secreto-de-teste"


# ---------- Telegram falso ----------
class FalsoTelegram(BaseHTTPRequestHandler):
    recebidas: list = []
    responder = {"ok": True}
    status = 200

    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FalsoTelegram.recebidas.append({"caminho": self.path, **corpo})
        self.send_response(FalsoTelegram.status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(FalsoTelegram.responder).encode())

    def log_message(self, *a):
        pass


# ---------- servidor SMTP falso (sem TLS) ----------
class FalsoSMTP(socketserver.StreamRequestHandler):
    recebidas: list = []

    def handle(self):
        envia = lambda s: self.wfile.write(s.encode() + b"\r\n")  # noqa: E731
        envia("220 falso ESMTP")
        while True:
            linha = self.rfile.readline().decode().strip()
            cmd = linha.split(" ")[0].upper()
            if cmd in ("EHLO", "HELO"):
                envia("250-falso\r\n250 OK")
            elif cmd in ("MAIL", "RCPT", "RSET", "NOOP"):
                envia("250 OK")
            elif cmd == "DATA":
                envia("354 fim com <CRLF>.<CRLF>")
                dados = []
                while (l := self.rfile.readline()) not in (b".\r\n", b""):
                    dados.append(l.decode())
                FalsoSMTP.recebidas.append("".join(dados))
                envia("250 OK")
            elif cmd == "QUIT" or not linha:
                envia("221 tchau")
                return
            else:
                envia("502 não implementado")


@pytest.fixture
def telegram(monkeypatch):
    FalsoTelegram.recebidas, FalsoTelegram.responder, FalsoTelegram.status = [], {"ok": True}, 200
    srv = HTTPServer(("127.0.0.1", 0), FalsoTelegram)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(settings, "telegram_api_url", f"http://127.0.0.1:{srv.server_port}")
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr(TOKEN))
    monkeypatch.setattr(settings, "telegram_chat_id", "-100123")
    yield FalsoTelegram
    srv.shutdown()


@pytest.fixture
def email(monkeypatch):
    FalsoSMTP.recebidas = []
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), FalsoSMTP)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for k, v in {"smtp_host": "127.0.0.1", "smtp_port": srv.server_address[1], "smtp_starttls": False,
                 "smtp_from": "provnoc@exemplo.net", "notify_email_to": "noc@exemplo.net, gestor@exemplo.net"}.items():
        monkeypatch.setattr(settings, k, v)
    yield FalsoSMTP
    srv.shutdown()


@pytest.fixture(autouse=True)
def sem_canais(monkeypatch):
    """Por padrão nenhum canal: cada teste liga o que precisa."""
    for k in ("telegram_bot_token", "telegram_chat_id", "smtp_host", "notify_email_to", "app_url"):
        monkeypatch.setattr(settings, k, None)


def _avisar(tipo="teste", titulo="Título", texto="Texto"):
    with engine.begin() as conn:
        notificacoes.enfileirar(conn, None, tipo, titulo, texto)     # None: provedor da plataforma
        return conn.execute(text("SELECT max(id) FROM notificacoes")).scalar()


def _aviso(i):
    with engine.connect() as conn:
        return conn.execute(text("SELECT * FROM notificacoes WHERE id = :i"), {"i": i}).one()


def _pendentes_antigos_fora():
    with engine.begin() as conn:
        conn.execute(text("UPDATE notificacoes SET estado = 'sem_canal' WHERE estado = 'pendente'"))


# ---------- fila e canais ----------
def test_sem_canal_o_aviso_fica_so_no_historico():
    i = _avisar()
    notificacoes.despachar(engine)
    assert _aviso(i).estado == "sem_canal"


def test_telegram_entrega(telegram):
    _pendentes_antigos_fora()
    i = _avisar(titulo="INC-0001 aberto", texto="OLT-02 fora do ar")
    assert notificacoes.despachar(engine)["enviadas"] == 1
    [m] = telegram.recebidas
    assert m["caminho"] == f"/bot{TOKEN}/sendMessage" and m["chat_id"] == "-100123"
    assert m["text"].startswith("INC-0001 aberto\n\nOLT-02")
    a = _aviso(i)
    assert a.estado == "enviada" and a.enviada_em is not None and a.canais == {"telegram": "ok"}


def test_email_entrega(email):
    _pendentes_antigos_fora()
    _avisar(titulo="Coletor pop-a sem sinal", texto="Sem medições há 5 min")
    assert notificacoes.despachar(engine)["enviadas"] == 1
    [m] = email.recebidas
    assert "Subject: [ProvNOC] Coletor pop-a sem sinal" in m
    assert "To: noc@exemplo.net, gestor@exemplo.net" in m and "From: provnoc@exemplo.net" in m


def test_canal_que_deu_certo_nao_repete_e_desiste_depois_de_varias_falhas(telegram, monkeypatch):
    _pendentes_antigos_fora()
    # e-mail configurado para uma porta onde ninguém escuta
    for k, v in {"smtp_host": "127.0.0.1", "smtp_port": 9, "smtp_from": "a@b.c", "notify_email_to": "d@e.f"}.items():
        monkeypatch.setattr(settings, k, v)
    i = _avisar()
    notificacoes.despachar(engine)
    a = _aviso(i)
    assert a.estado == "pendente" and a.canais["telegram"] == "ok" and a.ultimo_erro.startswith("email:")
    for _ in range(notificacoes.MAX_TENTATIVAS - 1):
        notificacoes.despachar(engine)
    assert len(telegram.recebidas) == 1                  # o Telegram recebeu uma vez só
    assert _aviso(i).estado == "falhou" and _aviso(i).tentativas == notificacoes.MAX_TENTATIVAS


def test_recusa_do_telegram_vira_erro_legivel_e_sem_o_token(telegram):
    _pendentes_antigos_fora()
    telegram.status, telegram.responder = 400, {"ok": False, "description": "Bad Request: chat not found"}
    i = _avisar()
    notificacoes.despachar(engine)
    erro = _aviso(i).ultimo_erro
    assert "chat not found" in erro and TOKEN not in erro
    assert notificacoes._sem_segredos(f"falhou em /bot{TOKEN}/x") == "falhou em /bot***/x"


# ---------- eventos que viram aviso ----------
@pytest.fixture
def rede():
    restore_all(engine)
    yield
    restore_all(engine)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))


def _tipos_novos(desde):
    with engine.connect() as conn:
        return [(r.tipo, r.titulo) for r in conn.execute(text(
            "SELECT tipo, titulo FROM notificacoes WHERE id > :d ORDER BY id"), {"d": desde})]


def _ultimo_id():
    with engine.connect() as conn:
        return conn.execute(text("SELECT coalesce(max(id), 0) FROM notificacoes")).scalar()


def test_chamado_aberto_e_resolvido_viram_aviso(rede, monkeypatch):
    monkeypatch.setattr(settings, "app_url", "https://noc.exemplo.net")
    desde = _ultimo_id()
    inject_fault(engine, "OLT-02")
    for _ in range(DOWN_AFTER):
        run_cycle(engine)
    repair_fault(engine, "OLT-02")
    for _ in range(UP_AFTER):
        run_cycle(engine)
    tipos = _tipos_novos(desde)
    assert [t for t, _ in tipos] == ["chamado_aberto", "chamado_resolvido"]
    assert "OLT-02 fora do ar (Crítica)" in tipos[0][1]
    with engine.connect() as conn:
        texto = conn.execute(text("SELECT texto FROM notificacoes WHERE id > :d ORDER BY id LIMIT 1"), {"d": desde}).scalar()
    assert "Clientes afetados: 240" in texto and "https://noc.exemplo.net/app/#/incidente/" in texto


def test_coletor_sem_sinal_avisa_uma_vez_e_avisa_a_volta():
    cid, _ = remoto.registrar(engine, "teste-aviso")
    try:
        desde = _ultimo_id()
        with engine.begin() as conn:
            conn.execute(text("UPDATE collectors SET last_seen_at = now() - interval '10 minutes' WHERE id = :i"), {"i": cid})
        assert notificacoes.verificar_coletores(engine) == ["teste-aviso sem sinal"]
        assert notificacoes.verificar_coletores(engine) == []          # não repete
        with engine.begin() as conn:
            conn.execute(text("UPDATE collectors SET last_seen_at = now() WHERE id = :i"), {"i": cid})
        assert notificacoes.verificar_coletores(engine) == ["teste-aviso voltou"]
        assert [t for t, _ in _tipos_novos(desde)] == ["coletor_sem_sinal", "coletor_voltou"]
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM collectors WHERE id = :i"), {"i": cid})


def test_coletor_que_nunca_enviou_ou_revogado_nao_avisa():
    cid, _ = remoto.registrar(engine, "teste-quieto")
    try:
        desde = _ultimo_id()
        assert notificacoes.verificar_coletores(engine) == []          # nunca enviou
        with engine.begin() as conn:
            conn.execute(text("UPDATE collectors SET last_seen_at = now() - interval '1 hour', active = false "
                              "WHERE id = :i"), {"i": cid})
        assert notificacoes.verificar_coletores(engine) == []          # revogado
        assert _tipos_novos(desde) == []
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM collectors WHERE id = :i"), {"i": cid})


def test_backup_que_falha_vira_aviso(tmp_path, monkeypatch):
    def quebra(*a, **k):
        raise RuntimeError("disco cheio")
    monkeypatch.setattr(backup, "gerar", quebra)
    desde = _ultimo_id()
    with pytest.raises(RuntimeError):
        backup.executar(engine, tmp_path, 3, testar=False, quem="teste_bk")
    assert _tipos_novos(desde) == [("backup_falhou", "Backup do banco falhou")]
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM audit_log WHERE username = 'teste_bk'"))


def test_agendador_envia_a_fila(telegram):
    _pendentes_antigos_fora()
    _avisar(titulo="Pelo agendador")
    Agendador(engine, lambda e: [], "simulacao", 60, 0)._avisar()
    assert [m["text"].split("\n")[0] for m in telegram.recebidas] == ["Pelo agendador"]


# ---------- API ----------
def test_tela_mostra_canais_e_historico(autenticar, telegram):
    r = client.get("/notificacoes", headers=autenticar("noc"))
    assert r.status_code == 200 and r.json()["canais"] == {"telegram": True, "email": False}
    assert client.get("/notificacoes", headers=autenticar("tecnico")).status_code == 403


def test_teste_pela_api(autenticar, telegram):
    gestor = autenticar("gestor")
    r = client.post("/notificacoes/teste", headers=gestor)
    assert r.status_code == 200 and r.json()["resultado"] == {"telegram": "ok"}
    assert "teste_gestor" in telegram.recebidas[0]["text"]
    assert client.post("/notificacoes/teste", headers=autenticar("noc")).status_code == 403
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM audit_log WHERE action = 'notificacao_teste' "
                                 "AND username = 'teste_gestor'")).scalar() == 1


def test_teste_sem_canal_explica_o_que_falta(autenticar):
    r = client.post("/notificacoes/teste", headers=autenticar("gestor"))
    assert r.status_code == 409 and "chat do Telegram" in r.json()["detail"]
