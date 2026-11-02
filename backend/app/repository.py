from sqlalchemy import text
from sqlalchemy.engine import Engine

from .correlation import Node, Rede
from .provedores import ativos, principal

_CARREGAR = text("""
SELECT d.name, d.type, p.name AS parent, d.clients, d.status, r.name AS reserva
FROM devices d
LEFT JOIN devices p ON p.id = d.parent_id
LEFT JOIN devices r ON r.id = d.backup_parent_id
WHERE d.provedor_id = :p
""")


def load_rede(engine: Engine, provedor: int | None = None) -> Rede:
    """Monta em memória a rede de um provedor (sem provedor: o da plataforma)."""
    with engine.connect() as conn:
        rows = conn.execute(_CARREGAR, {"p": provedor or principal(conn)}).all()
    return {r.name: Node(r.name, r.type, r.parent, r.clients, r.status, r.reserva) for r in rows}


def save_status(engine: Engine, rede: Rede, provedor: int | None = None) -> None:
    """Grava no banco o estado dos equipamentos que mudou."""
    with engine.begin() as conn:
        p = provedor or principal(conn)
        for n in rede.values():
            conn.execute(
                text("UPDATE devices SET status = :s, status_since = now() "
                     "WHERE provedor_id = :p AND name = :n AND status <> :s"),
                {"s": n.status, "n": n.name, "p": p},
            )


def restore_all(engine: Engine, provedor: int | None = None) -> None:
    """Volta os equipamentos do provedor para 'up' e apaga falhas, contadores, medições e alertas.
    Sem provedor, o da plataforma (terminal, laboratório e testes)."""
    filtro = "provedor_id = :p"
    dos_equipamentos = f"device_id IN (SELECT id FROM devices WHERE {filtro})"
    with engine.begin() as conn:
        provedor = provedor or principal(conn)
        conn.execute(text(f"UPDATE devices SET status = 'up', status_since = now() "
                          f"WHERE status <> 'up' AND {filtro}"), {"p": provedor})
        conn.execute(text("UPDATE devices SET fail_streak = 0, ok_streak = 0, sim_fault = false, "
                          "if_caida = false, if_fail_streak = 0, if_ok_streak = 0 "
                          f"WHERE (fail_streak <> 0 OR ok_streak <> 0 OR sim_fault OR if_caida OR if_fail_streak <> 0 "
                          f"OR if_ok_streak <> 0) AND {filtro}"),
                     {"p": provedor})
        conn.execute(text(f"DELETE FROM alerts WHERE {dos_equipamentos}"), {"p": provedor})
        conn.execute(text(f"DELETE FROM measurements WHERE {dos_equipamentos}"), {"p": provedor})
        # rede de acesso: as ONUs voltam ao normal no próximo ciclo
        conn.execute(text("UPDATE onus SET sim_falha = NULL, sim_atenuacao = 0 "
                          "WHERE provedor_id = :p AND (sim_falha IS NOT NULL OR sim_atenuacao <> 0)"), {"p": provedor})


TODOS = "todos"   # o agendador roda o ciclo de cada provedor ativo


def provedores_do_ciclo(engine: Engine, provedor: int | str | None) -> list[int]:
    """TODOS: cada provedor ativo. Sem provedor: o da plataforma (terminal e testes),
    a mesma regra das outras funções."""
    if provedor == TODOS:
        return ativos(engine)
    return [provedor or principal(engine)]
