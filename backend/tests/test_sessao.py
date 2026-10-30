from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import settings
from app.db import engine
from app.main import LIMITE_POR_IP, app
from conftest import SENHA_TESTE


def navegador(https: bool = False) -> TestClient:
    """Um cliente com os próprios cookies, como uma aba de navegador separada."""
    return TestClient(app, base_url="https://testserver" if https else "http://testserver")


def entrar(c: TestClient, usuario: str = "teste_noc", senha: str = SENHA_TESTE):
    return c.post("/auth/login", data={"username": usuario, "password": senha})


def _cookie_de(r) -> str:
    return next(v for k, v in r.headers.multi_items() if k.lower() == "set-cookie" and v.startswith("provnoc_sessao="))


@pytest.fixture
def usuario(autenticar):
    autenticar("noc")          # cria teste_noc com SENHA_TESTE (apagado no fim)
    yield "teste_noc"


# ---------- cookie ----------
def test_login_entrega_cookie_httponly_e_strict(usuario):
    r = entrar(navegador())
    assert r.status_code == 200
    cookie = _cookie_de(r).lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/" in cookie
    assert "secure" not in cookie.replace("samesite=strict", "")       # http: sem Secure
    assert f"max-age={settings.access_token_minutes * 60}" in cookie


def test_em_https_o_cookie_e_secure_e_vem_o_hsts(usuario):
    c = navegador(https=True)
    r = entrar(c)
    assert "; secure" in _cookie_de(r).lower()
    assert r.headers["strict-transport-security"] == "max-age=31536000"
    assert "strict-transport-security" not in entrar(navegador()).headers


def test_cookie_sozinho_autentica_leitura(usuario):
    c = navegador()
    assert c.get("/me").status_code == 401
    entrar(c)
    assert c.get("/me").json()["username"] == usuario


# ---------- CSRF ----------
def test_cookie_sem_cabecalho_nao_altera_nada(usuario):
    c = navegador()
    entrar(c)
    r = c.post("/auth/logout")                       # como faria um formulário de outro site
    assert r.status_code == 403 and "CSRF" in r.json()["detail"]
    assert c.get("/me").status_code == 200           # a sessão continua: nada foi feito
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM audit_log WHERE action = 'csrf_recusado' "
                                 "AND username = :u"), {"u": usuario}).scalar() >= 1


def test_token_no_cabecalho_dispensa_o_cabecalho_csrf(usuario):
    token = entrar(navegador()).json()["access_token"]
    api = navegador()                                # sem cookie: um script usando a API
    assert api.post("/auth/logout", headers={"Authorization": f"Bearer {token}"}).status_code == 200


# ---------- logout ----------
def test_logout_invalida_o_token_e_apaga_o_cookie(usuario):
    c = navegador()
    token = entrar(c).json()["access_token"]
    r = c.post("/auth/logout", headers={"X-ProvNOC": "1"})
    assert r.status_code == 200
    assert "max-age=0" in _cookie_de(r).lower() or 'provnoc_sessao=""' in _cookie_de(r)
    assert c.get("/me").status_code == 401
    # o token copiado antes do logout também não vale mais
    assert navegador().get("/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_logout_encerra_as_outras_sessoes_e_novo_login_funciona(usuario):
    a, b = navegador(), navegador()
    entrar(a)
    entrar(b)
    a.post("/auth/logout", headers={"X-ProvNOC": "1"})
    assert b.get("/me").status_code == 401
    entrar(b)
    assert b.get("/me").status_code == 200


def test_token_antigo_sem_versao_vale_ate_o_primeiro_logout(usuario):
    agora = datetime.now(timezone.utc)
    antigo = jwt.encode({"sub": usuario, "iat": agora, "exp": agora + timedelta(minutes=5)},
                        settings.jwt_secret, algorithm="HS256")
    h = {"Authorization": f"Bearer {antigo}"}
    assert navegador().get("/me", headers=h).status_code == 200
    navegador().post("/auth/logout", headers=h)
    assert navegador().get("/me", headers=h).status_code == 401


@pytest.mark.parametrize("sv", ["0", 1.5, None, [0]])
def test_versao_adulterada_e_recusada(usuario, sv):
    agora = datetime.now(timezone.utc)
    t = jwt.encode({"sub": usuario, "sv": sv, "exp": agora + timedelta(minutes=5)},
                   settings.jwt_secret, algorithm="HS256")
    assert navegador().get("/me", headers={"Authorization": f"Bearer {t}"}).status_code == 401


# ---------- limite por IP ----------
def _falhas(ip: str, n: int):
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO audit_log (username, action, ip) VALUES (:u, 'login_falha', :ip)"),
                     [{"u": f"teste_ip_{i}", "ip": ip} for i in range(n)])


def test_muitas_falhas_do_mesmo_ip_bloqueiam_ate_a_senha_certa(usuario):
    _falhas("testclient", LIMITE_POR_IP)               # o TestClient aparece com o IP "testclient"
    r = entrar(navegador())
    assert r.status_code == 429 and r.headers["retry-after"] == "900"
    assert "Muitas tentativas" in r.json()["detail"]
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM audit_log WHERE action = 'login_limitado' "
                                 "AND username = :u"), {"u": usuario}).scalar() == 1
        # a conta não foi tocada: o limite por IP vem antes da verificação da senha
        assert conn.execute(text("SELECT failed_attempts FROM users WHERE username = :u"),
                            {"u": usuario}).scalar() == 0


def test_falhas_de_outro_ip_nao_contam(usuario):
    _falhas("203.0.113.9", LIMITE_POR_IP + 5)
    _falhas("testclient", LIMITE_POR_IP - 1)
    assert entrar(navegador()).status_code == 200


def test_falhas_antigas_nao_contam(usuario):
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO audit_log (username, action, ip, at) "
                          "VALUES (:u, 'login_falha', 'testclient', now() - interval '20 minutes')"),
                     [{"u": f"teste_ip_{i}"} for i in range(LIMITE_POR_IP + 5)])
    assert entrar(navegador()).status_code == 200
