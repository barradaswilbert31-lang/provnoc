"""Janelas de manutenção programada (documento técnico, seção 8.3).

Durante a janela, o equipamento e tudo abaixo dele continuam sendo medidos (estado, medições
e alertas), mas nenhum chamado é aberto e nenhum aviso é enviado para quedas cuja causa raiz
esteja coberta. Um chamado que já estava aberto continua normalmente. Se a falha persistir
quando a janela acabar, o chamado abre no ciclo seguinte, como qualquer queda.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.engine import Engine

from .correlation import Rede, descendants

MAX_DURACAO = timedelta(hours=72)
MAX_ANTECEDENCIA = timedelta(days=90)


class ManutencaoInvalida(ValueError):
    pass


def ativas(conn, provedor: int) -> list[str]:
    """Nomes dos equipamentos com uma janela valendo agora."""
    return list(conn.execute(text(
        "SELECT DISTINCT d.name FROM manutencoes m JOIN devices d ON d.id = m.device_id "
        "WHERE m.provedor_id = :p AND m.cancelada_em IS NULL AND m.inicio <= now() AND m.fim > now()"),
        {"p": provedor}).scalars())


def cobertos(conn, provedor: int, rede: Rede) -> set[str]:
    """Equipamentos em manutenção agora: os da janela e tudo abaixo deles."""
    saida: set[str] = set()
    for nome in ativas(conn, provedor):
        if nome in rede:
            saida.add(nome)
            saida.update(descendants(rede, nome))
    return saida


def criar(engine: Engine, provedor: int, equipamento: str, inicio: datetime | None, fim: datetime,
          motivo: str, usuario: str) -> dict:
    agora = datetime.now(timezone.utc)
    inicio = inicio or agora
    if inicio.tzinfo is None or fim.tzinfo is None:
        raise ManutencaoInvalida("Informe início e fim com fuso horário")
    motivo = motivo.strip()
    if not 3 <= len(motivo) <= 200:
        raise ManutencaoInvalida("Descreva o motivo (3 a 200 caracteres)")
    if fim <= inicio:
        raise ManutencaoInvalida("O fim precisa ser depois do início")
    if fim <= agora:
        raise ManutencaoInvalida("O fim já passou")
    if fim - inicio > MAX_DURACAO:
        raise ManutencaoInvalida("Uma janela pode durar no máximo 72 horas")
    if inicio - agora > MAX_ANTECEDENCIA:
        raise ManutencaoInvalida("Agende com no máximo 90 dias de antecedência")
    with engine.begin() as conn:
        did = conn.execute(text("SELECT id FROM devices WHERE provedor_id = :p AND name = :n"),
                           {"p": provedor, "n": equipamento}).scalar()
        if did is None:
            raise LookupError(equipamento)
        mid = conn.execute(text(
            "INSERT INTO manutencoes (provedor_id, device_id, inicio, fim, motivo, criada_por) "
            "VALUES (:p, :d, :i, :f, :m, :u) RETURNING id"),
            {"p": provedor, "d": did, "i": inicio, "f": fim, "m": motivo, "u": usuario}).scalar_one()
    return {"id": mid, "equipamento": equipamento, "inicio": inicio, "fim": fim, "motivo": motivo}


def encerrar(engine: Engine, provedor: int, mid: int, usuario: str) -> dict | None:
    """Encerra agora (se estava valendo) ou cancela (se ainda não tinha começado)."""
    with engine.begin() as conn:
        m = conn.execute(text(
            "SELECT m.id, d.name, m.inicio, m.fim, m.cancelada_em FROM manutencoes m JOIN devices d ON d.id = m.device_id "
            "WHERE m.id = :i AND m.provedor_id = :p FOR UPDATE OF m"), {"i": mid, "p": provedor}).one_or_none()
        if m is None:
            return None
        agora = datetime.now(timezone.utc)
        if m.cancelada_em is not None or m.fim <= agora:
            raise ManutencaoInvalida("Esta janela já terminou")
        if m.inicio > agora:
            conn.execute(text("UPDATE manutencoes SET cancelada_em = now(), cancelada_por = :u WHERE id = :i"),
                         {"u": usuario, "i": mid})
            return {"id": mid, "equipamento": m.name, "acao": "cancelada"}
        conn.execute(text("UPDATE manutencoes SET fim = now(), cancelada_por = :u WHERE id = :i"),
                     {"u": usuario, "i": mid})
        return {"id": mid, "equipamento": m.name, "acao": "encerrada"}


def listar(engine: Engine, provedor: int, limite: int = 50) -> list[dict]:
    with engine.connect() as conn:
        linhas = conn.execute(text(
            "SELECT m.id, d.name AS equipamento, m.inicio, m.fim, m.motivo, m.criada_por, m.criada_em, "
            "m.cancelada_em, m.cancelada_por, CASE WHEN m.cancelada_em IS NOT NULL THEN 'cancelada' "
            "WHEN m.fim <= now() THEN 'encerrada' WHEN m.inicio > now() THEN 'agendada' ELSE 'ativa' END AS situacao "
            "FROM manutencoes m JOIN devices d ON d.id = m.device_id WHERE m.provedor_id = :p "
            "ORDER BY (m.cancelada_em IS NULL AND m.fim > now()) DESC, m.inicio DESC LIMIT :l"),
            {"p": provedor, "l": limite}).all()
    return [dict(r._mapping) for r in linhas]
