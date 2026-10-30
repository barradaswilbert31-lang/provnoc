"""Verificação em duas etapas pela API: ativar, entrar, recuperar, desativar e remover (gestor)."""
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import totp
from app.db import engine
from app.main import LIMITE_POR_IP, MAX_TENTATIVAS, app
from conftest import SENHA_TESTE

CSRF = {"X-ProvNOC": "1"}


def navegador() -> TestClient:
    return TestClient(app)


def entrar(c: TestClient, usuario: str, senha: str = SENHA_TESTE):
    return c.post("/auth/login", data={"username": usuario, "password": senha})


def proximo(segredo: str) -> str:
    """Código do próximo intervalo: o do intervalo atual já foi gasto na ativação."""
    return totp.codigo(segredo, agora=time.time() + 30)


def ativar(usuario: str) -> tuple[TestClient, str, list[str]]:
    c = navegador()
    entrar(c, usuario)
    r = c.post("/me/2fa/iniciar", json={"senha_atual": SENHA_TESTE}, headers=CSRF)
    assert r.status_code == 200, r.text
    assert r.json()["qr"].startswith("data:image/svg+xml;base64,")
    segredo = r.json()["segredo"]
    r = c.post("/me/2fa/ativar", json={"codigo": totp.codigo(segredo)}, headers=CSRF)
    assert r.status_code == 200, r.text
    return c, segredo, r.json()["codigos_recuperacao"]


def _acoes(username: str) -> list[str]:
    with engine.connect() as conn:
        return list(conn.execute(text("SELECT action FROM audit_log WHERE username = :u ORDER BY id"),
                                 {"u": username}).scalars())


def _id(username: str) -> int:
    with engine.connect() as conn:
        return conn.execute(text("SELECT id FROM users WHERE username = :u"), {"u": username}).scalar()


@pytest.fixture
def usuario(autenticar):
    autenticar("noc")
    yield "teste_noc"


# ---------- ativação ----------
def test_ativar_liga_e_entrega_codigos_de_recuperacao(usuario):
    outra = navegador()
    entrar(outra, usuario)
    c, segredo, codigos = ativar(usuario)
    assert c.get("/me").json()["totp_ativo"] is True
    assert len(codigos) == 8
    assert c.get("/me").status_code == 200          # quem ativou continua
    assert outra.get("/me").status_code == 401      # as outras sessões caem
    assert {"2fa_iniciado", "2fa_ativado"} <= set(_acoes(usuario))
    with engine.connect() as conn:
        guardado = conn.execute(text("SELECT totp_recuperacao FROM users WHERE username = :u"), {"u": usuario}).scalar()
    assert codigos[0] not in str(guardado)          # o banco guarda só os hashes


def test_iniciar_exige_a_senha_atual(usuario):
    c = navegador()
    entrar(c, usuario)
    r = c.post("/me/2fa/iniciar", json={"senha_atual": "nao-e-a-senha"}, headers=CSRF)
    assert r.status_code == 400 and "senha_falha" in _acoes(usuario)


def test_ativar_com_codigo_errado_nao_liga(usuario):
    c = navegador()
    entrar(c, usuario)
    c.post("/me/2fa/iniciar", json={"senha_atual": SENHA_TESTE}, headers=CSRF)
    assert c.post("/me/2fa/ativar", json={"codigo": "000000"}, headers=CSRF).status_code == 400
    assert c.get("/me").json()["totp_ativo"] is False


def test_ativar_sem_iniciar_e_ativar_duas_vezes(usuario):
    c = navegador()
    entrar(c, usuario)
    assert c.post("/me/2fa/ativar", json={"codigo": "123456"}, headers=CSRF).status_code == 409
    c, _, _ = ativar(usuario)
    assert c.post("/me/2fa/iniciar", json={"senha_atual": SENHA_TESTE}, headers=CSRF).status_code == 409


# ---------- login em duas etapas ----------
def test_login_pede_o_codigo_e_o_desafio_nao_e_sessao(usuario):
    _, segredo, _ = ativar(usuario)
    c = navegador()
    r = entrar(c, usuario)
    assert r.status_code == 200 and r.json()["precisa_2fa"] is True and "access_token" not in r.json()
    assert "provnoc_sessao" not in r.headers.get("set-cookie", "")
    desafio = r.json()["desafio"]
    assert c.get("/me").status_code == 401
    assert navegador().get("/me", headers={"Authorization": f"Bearer {desafio}"}).status_code == 401
    r = c.post("/auth/2fa", json={"desafio": desafio, "codigo": proximo(segredo)})
    assert r.status_code == 200 and r.json()["access_token"]
    assert c.get("/me").status_code == 200          # o cookie veio na segunda etapa


def test_codigo_nao_vale_duas_vezes(usuario):
    _, segredo, _ = ativar(usuario)
    codigo = proximo(segredo)
    d1 = entrar(navegador(), usuario).json()["desafio"]
    assert navegador().post("/auth/2fa", json={"desafio": d1, "codigo": codigo}).status_code == 200
    d2 = entrar(navegador(), usuario).json()["desafio"]
    assert navegador().post("/auth/2fa", json={"desafio": d2, "codigo": codigo}).status_code == 401


def test_codigos_errados_bloqueiam_a_conta(usuario):
    _, segredo, _ = ativar(usuario)
    desafio = entrar(navegador(), usuario).json()["desafio"]
    for _ in range(MAX_TENTATIVAS):
        assert navegador().post("/auth/2fa", json={"desafio": desafio, "codigo": "000000"}).status_code == 401
    r = navegador().post("/auth/2fa", json={"desafio": desafio, "codigo": proximo(segredo)})
    assert r.status_code == 429
    assert "conta_bloqueada" in _acoes(usuario) and "2fa_falha" in _acoes(usuario)


def test_codigo_de_recuperacao_entra_uma_vez(usuario):
    _, _, codigos = ativar(usuario)
    d = entrar(navegador(), usuario).json()["desafio"]
    r = navegador().post("/auth/2fa", json={"desafio": d, "codigo": codigos[3].upper().replace("-", " ")})
    assert r.status_code == 200
    d = entrar(navegador(), usuario).json()["desafio"]
    assert navegador().post("/auth/2fa", json={"desafio": d, "codigo": codigos[3]}).status_code == 401
    with engine.connect() as conn:
        detalhe = conn.execute(text("SELECT detail FROM audit_log WHERE username = :u AND action = 'login' "
                                    "ORDER BY id DESC LIMIT 1"), {"u": usuario}).scalar()
    assert "restam 7" in detalhe


@pytest.mark.parametrize("desafio", ["lixo", "a.b.c"])
def test_desafio_invalido(usuario, desafio):
    assert navegador().post("/auth/2fa", json={"desafio": desafio, "codigo": "123456"}).status_code == 401


def test_desafio_cai_com_logout(usuario):
    _, segredo, _ = ativar(usuario)
    d = entrar(navegador(), usuario).json()["desafio"]
    with engine.begin() as conn:
        conn.execute(text("UPDATE users SET session_version = session_version + 1 WHERE username = :u"), {"u": usuario})
    assert navegador().post("/auth/2fa", json={"desafio": d, "codigo": proximo(segredo)}).status_code == 401


def test_sessao_comum_nao_serve_como_desafio(usuario):
    token = entrar(navegador(), usuario).json()["access_token"]   # ainda sem 2FA
    assert navegador().post("/auth/2fa", json={"desafio": token, "codigo": "123456"}).status_code == 401


def test_limite_por_ip_conta_codigos_errados(usuario):
    _, segredo, _ = ativar(usuario)
    d = entrar(navegador(), usuario).json()["desafio"]
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO audit_log (username, action, ip) VALUES (:u, '2fa_falha', 'testclient')"),
                     [{"u": f"teste_ip_{i}"} for i in range(LIMITE_POR_IP)])
    try:
        assert navegador().post("/auth/2fa", json={"desafio": d, "codigo": proximo(segredo)}).status_code == 429
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM audit_log WHERE username LIKE 'teste\\_ip\\_%'"))


# ---------- desativar ----------
def test_desativar_exige_senha_e_codigo(usuario):
    c, segredo, codigos = ativar(usuario)
    assert c.post("/me/2fa/desativar", json={"senha_atual": "errada-errada", "codigo": proximo(segredo)},
                  headers=CSRF).status_code == 400
    assert c.post("/me/2fa/desativar", json={"senha_atual": SENHA_TESTE, "codigo": "000000"},
                  headers=CSRF).status_code == 400
    assert c.post("/me/2fa/desativar", json={"senha_atual": SENHA_TESTE, "codigo": codigos[0]},
                  headers=CSRF).status_code == 200
    r = entrar(navegador(), usuario)
    assert "access_token" in r.json()                # volta a entrar só com a senha
    assert "2fa_desativado" in _acoes(usuario)


# ---------- gestor ----------
def test_gestor_remove_o_2fa_de_quem_perdeu_o_celular(autenticar):
    gestor = autenticar("gestor")
    autenticar("tecnico")
    sessao, _, _ = ativar("teste_tecnico")
    lista = navegador().get("/users", headers=gestor).json()
    assert next(u for u in lista if u["username"] == "teste_tecnico")["totp_ativo"] is True
    r = navegador().post(f"/users/{_id('teste_tecnico')}/2fa/desativar", headers=gestor)
    assert r.status_code == 200
    assert sessao.get("/me").status_code == 401                     # sessões encerradas
    assert "access_token" in entrar(navegador(), "teste_tecnico").json()
    assert "2fa_removido" in _acoes("teste_gestor")
    # sem 2FA ativo, não há o que remover
    assert navegador().post(f"/users/{_id('teste_tecnico')}/2fa/desativar", headers=gestor).status_code == 409


def test_gestor_nao_remove_o_proprio(autenticar):
    gestor = autenticar("gestor")
    assert navegador().post(f"/users/{_id('teste_gestor')}/2fa/desativar", headers=gestor).status_code == 409


def test_so_o_gestor_remove(autenticar):
    noc = autenticar("noc")
    autenticar("gestor")
    assert navegador().post(f"/users/{_id('teste_gestor')}/2fa/desativar", headers=noc).status_code == 403
