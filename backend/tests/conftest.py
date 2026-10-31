import pytest
from sqlalchemy import text

from app.config import settings
from app.db import engine
from app.security import create_token, hash_password

SENHA_TESTE = "senha-de-teste-123"
_HASH = hash_password(SENHA_TESTE)  # calculado uma vez só, para os testes ficarem rápidos


@pytest.fixture(autouse=True)
def sem_snmp_por_padrao(monkeypatch):
    """O .env do desenvolvedor pode ter SNMP ligado; os testes decidem por conta própria."""
    monkeypatch.setattr(settings, "snmp_community", None)
    monkeypatch.setattr(settings, "snmp_version", "2c")


@pytest.fixture(autouse=True)
def sem_avisos_sobrando():
    """Chamados abertos nos testes também enfileiram avisos: apaga os que o teste criou."""
    with engine.connect() as conn:
        antes = conn.execute(text("SELECT coalesce(max(id), 0) FROM notificacoes")).scalar()
    yield
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM notificacoes WHERE id > :a"), {"a": antes})


def _apagar() -> None:
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM audit_log WHERE username LIKE :p OR object LIKE :p"),
                     {"p": "teste\\_%"})
        conn.execute(text("DELETE FROM users WHERE username LIKE :p"), {"p": "teste\\_%"})


@pytest.fixture
def autenticar():
    """Cria um usuário de teste com o perfil pedido e devolve o cabeçalho de autenticação."""
    def _auth(perfil: str, username: str | None = None) -> dict:
        username = username or f"teste_{perfil}"
        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO users (provedor_id, username, name, password_hash, role) "
                "VALUES ((SELECT id FROM provedores WHERE plataforma), :u, :n, :h, :r) "
                "ON CONFLICT (username) DO NOTHING"),
                {"u": username, "n": f"Teste {perfil}", "h": _HASH, "r": perfil})
        return {"Authorization": f"Bearer {create_token(username)}"}
    yield _auth
    _apagar()