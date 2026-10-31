"""Provedores (multi-tenant): cada provedor vê só os próprios equipamentos, chamados, coletores,
usuários, importações, avisos e auditoria. Todos ficam no mesmo banco, separados pela coluna
provedor_id; as rotas filtram pelo provedor de quem está logado.

O provedor "da plataforma" é quem hospeda o ProvNOC: só os usuários dele veem o backup, a
importação pelo Zabbix (configurada no .env) e o detalhe do agendador. A migração cria esse
provedor e põe nele tudo o que já existia.
"""
import re
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

SLUG = re.compile(r"[a-z0-9][a-z0-9-]{1,29}")
CHAT_TELEGRAM = re.compile(r"-?\d{1,20}|@[A-Za-z][A-Za-z0-9_]{4,31}")
EMAIL = re.compile(r"[^@\s,;]{1,64}@[^@\s,;]{1,190}\.[^@\s,;]{2,}")
MAX_EMAILS = 5


class ProvedorInvalido(ValueError):
    pass


@dataclass
class Provedor:
    id: int
    slug: str
    nome: str
    plataforma: bool
    ativo: bool
    telegram_chat_id: str | None
    email_para: str | None


_COLUNAS = "id, slug, nome, plataforma, ativo, telegram_chat_id, email_para"


def _de(r) -> Provedor:
    return Provedor(r.id, r.slug, r.nome, r.plataforma, r.ativo, r.telegram_chat_id, r.email_para)


def _executar(conn_ou_engine, sql, params=None):
    if isinstance(conn_ou_engine, Engine):
        with conn_ou_engine.connect() as conn:
            return conn.execute(text(sql), params or {}).all()
    return conn_ou_engine.execute(text(sql), params or {}).all()


def principal(conn_ou_engine) -> int:
    """Id do provedor da plataforma. Os comandos de linha e os testes agem nele quando
    nenhum provedor é informado."""
    linhas = _executar(conn_ou_engine, "SELECT id FROM provedores WHERE plataforma")
    if not linhas:
        raise RuntimeError("Nenhum provedor da plataforma: rode alembic upgrade head")
    return linhas[0].id


def ativos(conn_ou_engine) -> list[int]:
    return [r.id for r in _executar(conn_ou_engine, "SELECT id FROM provedores WHERE ativo ORDER BY id")]


def obter(conn_ou_engine, provedor: int) -> Provedor | None:
    linhas = _executar(conn_ou_engine, f"SELECT {_COLUNAS} FROM provedores WHERE id = :i", {"i": provedor})
    return _de(linhas[0]) if linhas else None


def por_slug(conn_ou_engine, slug: str) -> Provedor | None:
    linhas = _executar(conn_ou_engine, f"SELECT {_COLUNAS} FROM provedores WHERE slug = :s", {"s": slug})
    return _de(linhas[0]) if linhas else None


def listar(engine: Engine) -> list[dict]:
    with engine.connect() as conn:
        return [dict(r._mapping) for r in conn.execute(text(
            "SELECT p.id, p.slug, p.nome, p.plataforma, p.ativo, p.criado_em, "
            "(SELECT count(*) FROM devices d WHERE d.provedor_id = p.id) AS equipamentos, "
            "(SELECT count(*) FROM users u WHERE u.provedor_id = p.id) AS usuarios, "
            "(SELECT count(*) FROM collectors c WHERE c.provedor_id = p.id AND c.active) AS coletores "
            "FROM provedores p ORDER BY p.id"))]


def validar_destino(telegram_chat_id: str | None, email_para: str | None) -> tuple[str | None, str | None]:
    """Normaliza o destino dos avisos. Vazio vira None (o provedor fica sem aquele canal)."""
    chat = (telegram_chat_id or "").strip() or None
    if chat is not None and not CHAT_TELEGRAM.fullmatch(chat):
        raise ProvedorInvalido("Chat do Telegram inválido: use o número do chat (ex.: -1001234567890) "
                               "ou o @nome do canal")
    emails = [e.strip() for e in re.split(r"[,;]", email_para or "") if e.strip()]
    if len(emails) > MAX_EMAILS:
        raise ProvedorInvalido(f"No máximo {MAX_EMAILS} endereços de e-mail")
    for e in emails:
        if not EMAIL.fullmatch(e):
            raise ProvedorInvalido(f"E-mail inválido: {e}")
    return chat, (", ".join(emails) or None)


def criar(engine: Engine, slug: str, nome: str) -> int:
    if not SLUG.fullmatch(slug):
        raise ProvedorInvalido("Identificador inválido: use 2 a 30 caracteres entre a-z, 0-9 e hífen")
    nome = nome.strip()
    if not 2 <= len(nome) <= 100:
        raise ProvedorInvalido("O nome precisa ter de 2 a 100 caracteres")
    try:
        with engine.begin() as conn:
            return conn.execute(text("INSERT INTO provedores (slug, nome) VALUES (:s, :n) RETURNING id"),
                                {"s": slug, "n": nome}).scalar_one()
    except IntegrityError:
        raise ProvedorInvalido("Já existe um provedor com esse identificador") from None


def renomear(engine: Engine, provedor: int, nome: str) -> None:
    nome = nome.strip()
    if not 2 <= len(nome) <= 100:
        raise ProvedorInvalido("O nome precisa ter de 2 a 100 caracteres")
    with engine.begin() as conn:
        if conn.execute(text("UPDATE provedores SET nome = :n WHERE id = :i"), {"n": nome, "i": provedor}).rowcount == 0:
            raise ProvedorInvalido("Provedor não encontrado")


def definir_ativo(engine: Engine, provedor: int, ativo: bool) -> None:
    with engine.begin() as conn:
        p = obter(conn, provedor)
        if p is None:
            raise ProvedorInvalido("Provedor não encontrado")
        if p.plataforma and not ativo:
            raise ProvedorInvalido("O provedor da plataforma não pode ser desativado")
        conn.execute(text("UPDATE provedores SET ativo = :a WHERE id = :i"), {"a": ativo, "i": provedor})
