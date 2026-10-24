from sqlalchemy import text
from sqlalchemy.engine import Engine

from .correlation import Node, Rede

_CARREGAR = text("""
SELECT d.name, d.type, p.name AS parent, d.clients, d.status
FROM devices d
LEFT JOIN devices p ON p.id = d.parent_id
""")


def load_rede(engine: Engine) -> Rede:
    """Monta a rede em memória a partir da tabela devices."""
    with engine.connect() as conn:
        rows = conn.execute(_CARREGAR).all()
    return {r.name: Node(r.name, r.type, r.parent, r.clients, r.status) for r in rows}


def save_status(engine: Engine, rede: Rede) -> None:
    """Grava no banco o estado dos equipamentos que mudou."""
    with engine.begin() as conn:
        for n in rede.values():
            conn.execute(
                text("UPDATE devices SET status = :s, status_since = now() "
                     "WHERE name = :n AND status <> :s"),
                {"s": n.status, "n": n.name},
            )


def restore_all(engine: Engine) -> None:
    """Volta todos os equipamentos para 'up' e apaga falhas, contadores, medições e alertas."""
    with engine.begin() as conn:
        conn.execute(text("UPDATE devices SET status = 'up', status_since = now() "
                          "WHERE status <> 'up'"))
        conn.execute(text("UPDATE devices SET fail_streak = 0, ok_streak = 0, sim_fault = false "
                          "WHERE fail_streak <> 0 OR ok_streak <> 0 OR sim_fault"))
        conn.execute(text("DELETE FROM alerts"))
        conn.execute(text("DELETE FROM measurements"))