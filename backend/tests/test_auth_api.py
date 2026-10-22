import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.db import engine
from app.main import app
from app.repository import load_rede, restore_all

SENHA = "senha-de-teste-123"
client = TestClient(app)


def _limpar():
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))


@pytest.fixture(autouse=True)
def ambiente(monkeypatch, autenticar):
    monkeypatch.setattr(settings, "enable_simulation", True)
    try:
        restore_all(engine)
        _limpar()
        n = len(load_rede(engine))
    except SQLAlchemyError:
        pytest.skip("banco indisponível ou migração não aplicada")
    if n != 18:
        pytest.skip("rode simulator/seed.py antes")
        client.headers.update(autenticar("noc"))
    yield
    restore_all(engine)
    _limpar()


def login(usuario, senha):
    return client.post("/auth/login", data={"username": usuario, "password": senha})


def test_rotas_exigem_login():
    assert client.get("/health").status_code == 200
    assert client.get("/topology").status_code == 401
    assert client.get("/incidents").status_code == 401
    assert client.post("/simulate/queda/OLT-02").status_code == 401


def test_login_correto_e_incorreto(autenticar):
    autenticar("noc")
    r = login("teste_noc", SENHA)
    assert r.status_code == 200 and r.json()["role"] == "noc"
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/topology", headers=h).status_code == 200
    erro_senha = login("teste_noc", "senha-errada-123")
    erro_usuario = login("teste_fantasma", "senha-errada-123")
    assert erro_senha.status_code == erro_usuario.status_code == 401
    assert erro_senha.json() == erro_usuario.json()


def test_bloqueio_apos_cinco_erros(autenticar):
    autenticar("noc")
    for _ in range(5):
        assert login("teste_noc", "errada-errada-1").status_code == 401
    assert login("teste_noc", SENHA).status_code == 401  # bloqueada, mesmo com a senha certa
    acoes = [a["action"] for a in client.get("/audit", headers=autenticar("gestor")).json()]
    assert "conta_bloqueada" in acoes


def test_tecnico_so_ve_o_que_foi_atribuido(autenticar):
    noc, tec = autenticar("noc"), autenticar("tecnico")
    client.post("/simulate/queda/OLT-02", headers=noc)
    assert client.get("/incidents", headers=tec).json() == []
    assert client.get("/incidents/1", headers=tec).status_code == 404
    client.patch("/incidents/1", json={"assigned_to": "Técnico de campo"}, headers=noc)
    assert len(client.get("/incidents", headers=tec).json()) == 1
    assert client.patch("/incidents/1", json={"status": "in_progress"}, headers=tec).status_code == 200
    assert client.patch("/incidents/1", json={"assigned_to": "NOC"}, headers=tec).status_code == 403
    assert client.post("/simulate/queda/CTO-04", headers=tec).status_code == 403


def test_gestor_nao_altera_status_mas_delega(autenticar):
    noc, ges, tec = autenticar("noc"), autenticar("gestor"), autenticar("tecnico")
    client.post("/simulate/queda/OLT-02", headers=noc)
    assert client.patch("/incidents/1", json={"status": "in_progress"}, headers=ges).status_code == 403
    assert client.patch("/incidents/1", json={"assigned_to": "Técnico de campo"}, headers=ges).status_code == 200
    assert client.get("/users", headers=noc).status_code == 403
    assert client.get("/audit", headers=tec).status_code == 403
    acoes = [a["action"] for a in client.get("/audit", headers=ges).json()]
    assert "acesso_negado" in acoes and "chamado_atribuicao" in acoes


def test_gestor_cria_e_desativa_usuario(autenticar):
    h = autenticar("gestor")
    novo = {"username": "teste_novo", "name": "Novo Usuário",
            "password": "uma-senha-bem-longa-1", "role": "tecnico"}
    r = client.post("/users", json=novo, headers=h)
    assert r.status_code == 201 and "hash" not in r.text and "password" not in r.text
    assert client.post("/users", json=novo, headers=h).status_code == 409
    curta = {**novo, "username": "teste_curto", "password": "curta"}
    assert client.post("/users", json=curta, headers=h).status_code == 422

    entrada = login("teste_novo", "uma-senha-bem-longa-1")
    assert entrada.status_code == 200
    token = {"Authorization": f"Bearer {entrada.json()['access_token']}"}
    assert client.patch(f"/users/{r.json()['id']}", json={"active": False}, headers=h).status_code == 200
    assert client.get("/topology", headers=token).status_code == 401   # token antigo deixa de valer
    assert login("teste_novo", "uma-senha-bem-longa-1").status_code == 401

    eu = client.get("/me", headers=h).json()["id"]
    assert client.patch(f"/users/{eu}", json={"active": False}, headers=h).status_code == 409