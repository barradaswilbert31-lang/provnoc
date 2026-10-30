"""Troca da própria senha (/me/senha) e redefinição pelo gestor (/users/{id}/senha)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import engine
from app.main import MAX_TENTATIVAS, app
from conftest import SENHA_TESTE

NOVA = "outra-senha-boa-456"


def navegador() -> TestClient:
    return TestClient(app)


def entrar(c: TestClient, usuario: str, senha: str = SENHA_TESTE):
    return c.post("/auth/login", data={"username": usuario, "password": senha})


def trocar(c: TestClient, atual: str, nova: str, **kw):
    return c.post("/me/senha", json={"senha_atual": atual, "senha_nova": nova},
                  headers={"X-ProvNOC": "1", **kw.get("headers", {})})


def _id(username: str) -> int:
    with engine.connect() as conn:
        return conn.execute(text("SELECT id FROM users WHERE username = :u"), {"u": username}).scalar()


def _acoes(username: str) -> list[str]:
    with engine.connect() as conn:
        return list(conn.execute(text("SELECT action FROM audit_log WHERE username = :u ORDER BY id"),
                                 {"u": username}).scalars())


@pytest.fixture
def usuario(autenticar):
    autenticar("noc")
    yield "teste_noc"


# ---------- troca da própria senha ----------
def test_troca_vale_no_login_e_mantem_esta_sessao(usuario):
    c = navegador()
    entrar(c, usuario)
    r = trocar(c, SENHA_TESTE, NOVA)
    assert r.status_code == 200 and r.json()["ok"]
    assert c.get("/me").status_code == 200                      # a sessão de quem trocou continua
    assert entrar(navegador(), usuario).status_code == 401      # a senha antiga não entra mais
    assert entrar(navegador(), usuario, NOVA).status_code == 200
    assert "senha_alterada" in _acoes(usuario)


def test_troca_encerra_as_outras_sessoes(usuario):
    a, b = navegador(), navegador()
    entrar(a, usuario)
    token_b = entrar(b, usuario).json()["access_token"]
    trocar(a, SENHA_TESTE, NOVA)
    assert b.get("/me").status_code == 401
    assert navegador().get("/me", headers={"Authorization": f"Bearer {token_b}"}).status_code == 401


def test_troca_pela_api_devolve_token_novo(usuario):
    token = entrar(navegador(), usuario).json()["access_token"]
    api = navegador()
    r = api.post("/me/senha", json={"senha_atual": SENHA_TESTE, "senha_nova": NOVA},
                 headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    novo = r.json()["access_token"]
    assert api.get("/me", headers={"Authorization": f"Bearer {novo}"}).status_code == 200
    assert api.get("/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_senha_atual_errada_e_recusada_e_auditada(usuario):
    c = navegador()
    entrar(c, usuario)
    r = trocar(c, "nao-e-a-senha-atual", NOVA)
    assert r.status_code == 400 and r.json()["detail"] == "Senha atual incorreta"
    assert entrar(navegador(), usuario).status_code == 200      # nada mudou
    assert "senha_falha" in _acoes(usuario)


def test_tentativas_erradas_bloqueiam_como_no_login(usuario):
    c = navegador()
    entrar(c, usuario)
    for _ in range(MAX_TENTATIVAS):
        trocar(c, "nao-e-a-senha-atual", NOVA)
    # bloqueada: nem a senha certa troca, e o login também espera
    assert trocar(c, SENHA_TESTE, NOVA).status_code == 429
    assert entrar(navegador(), usuario).status_code == 401
    assert "conta_bloqueada" in _acoes(usuario)


@pytest.mark.parametrize("nova, motivo", [
    (SENHA_TESTE, "diferente da atual"),
    ("x-teste_noc-senha-longa", "nome de usuário"),
    ("aaaaaaaaaaaaaaaa", "variar mais"),
])
def test_senha_nova_fraca_e_recusada(usuario, nova, motivo):
    c = navegador()
    entrar(c, usuario)
    r = trocar(c, SENHA_TESTE, nova)
    assert r.status_code == 422 and motivo in r.json()["detail"]
    assert entrar(navegador(), usuario).status_code == 200


def test_senha_nova_curta_e_recusada(usuario):
    c = navegador()
    entrar(c, usuario)
    assert trocar(c, SENHA_TESTE, "curta").status_code == 422


def test_troca_pelo_cookie_exige_o_cabecalho_csrf(usuario):
    c = navegador()
    entrar(c, usuario)
    r = c.post("/me/senha", json={"senha_atual": SENHA_TESTE, "senha_nova": NOVA})
    assert r.status_code == 403
    assert entrar(navegador(), usuario).status_code == 200


def test_troca_exige_login():
    assert navegador().post("/me/senha", json={"senha_atual": "x", "senha_nova": NOVA}).status_code == 401


# ---------- redefinição pelo gestor ----------
def test_gestor_redefine_desbloqueia_e_encerra_sessoes(autenticar):
    gestor = autenticar("gestor")
    autenticar("tecnico")
    alvo = _id("teste_tecnico")
    sessao = navegador()
    entrar(sessao, "teste_tecnico")
    with engine.begin() as conn:
        conn.execute(text("UPDATE users SET locked_until = now() + interval '10 minutes' WHERE id = :i"), {"i": alvo})
    r = navegador().post(f"/users/{alvo}/senha", json={"senha_nova": NOVA}, headers=gestor)
    assert r.status_code == 200 and r.json()["username"] == "teste_tecnico"
    assert sessao.get("/me").status_code == 401                         # sessões antigas caem
    assert entrar(navegador(), "teste_tecnico", NOVA).status_code == 200  # e a conta foi desbloqueada
    assert "senha_redefinida" in _acoes("teste_gestor")


def test_gestor_nao_redefine_a_propria_senha_sem_a_atual(autenticar):
    gestor = autenticar("gestor")
    r = navegador().post(f"/users/{_id('teste_gestor')}/senha", json={"senha_nova": NOVA}, headers=gestor)
    assert r.status_code == 409


def test_redefinir_usuario_inexistente(autenticar):
    gestor = autenticar("gestor")
    assert navegador().post("/users/999999/senha", json={"senha_nova": NOVA}, headers=gestor).status_code == 404


@pytest.mark.parametrize("perfil", ["noc", "tecnico"])
def test_so_o_gestor_redefine(autenticar, perfil):
    h = autenticar(perfil)
    autenticar("gestor")
    r = navegador().post(f"/users/{_id('teste_gestor')}/senha", json={"senha_nova": NOVA}, headers=h)
    assert r.status_code == 403
    assert "acesso_negado" in _acoes(f"teste_{perfil}")


def test_criar_usuario_tambem_valida_a_senha(autenticar):
    gestor = autenticar("gestor")
    r = navegador().post("/users", headers=gestor, json={
        "username": "teste_fraco", "name": "Teste Fraco", "password": "teste_fraco-123456", "role": "noc"})
    assert r.status_code == 422 and "nome de usuário" in r.json()["detail"]
