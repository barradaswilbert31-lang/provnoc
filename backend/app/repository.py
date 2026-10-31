from sqlalchemy import text
from sqlalchemy.engine import Engine

from .correlation import Node, Rede
from .provedores import ativos, principal

_CARREGAR = text("""
SELECT d.name, d.type, p.name AS parent, d.clients, d.status
FROM devices d
LEFT JOIN devices p ON p.id = d.parent_id
WHERE d.provedor_id = :p
""")


def load_rede(engine: Engine, provedor: int | None = None) -> Rede:
    """Monta em memória a rede de um provedor (sem provedor: o da plataforma)."""
    with engine.connect() as conn:
        rows = conn.execute(_CARREGAR, {"p": provedor or principal(conn)}).all()
    return {r.name: Node(r.name, r.type, r.parent, r.clients, r.status) for r in rows}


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
    """Volta os equipamentos para 'up' e apaga falhas, contadores, medições e alertas.
    Com provedor, só os dele (a simulação pela tela); sem, os de todos (testes e laboratório)."""
    filtro = "provedor_id = :p" if provedor else "true"
    dos_equipamentos = f"device_id IN (SELECT id FROM devices WHERE {filtro})"
    with engine.begin() as conn:
        conn.execute(text(f"UPDATE devices SET status = 'up', status_since = now() "
                          f"WHERE status <> 'up' AND {filtro}"), {"p": provedor})
        conn.execute(text("UPDATE devices SET fail_streak = 0, ok_streak = 0, sim_fault = false "
                          f"WHERE (fail_streak <> 0 OR ok_streak <> 0 OR sim_fault) AND {filtro}"),
                     {"p": provedor})
        conn.execute(text(f"DELETE FROM alerts WHERE {dos_equipamentos}"), {"p": provedor})
        conn.execute(text(f"DELETE FROM measurements WHERE {dos_equipamentos}"), {"p": provedor})


def provedores_do_ciclo(engine: Engine, provedor: int | None) -> list[int]:
    """Um provedor só, ou todos os ativos (o agendador roda o ciclo da plataforma inteira)."""
    return [provedor] if provedor else ativos(engine)
