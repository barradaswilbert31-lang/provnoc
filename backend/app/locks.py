from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import text
from sqlalchemy.engine import Engine

# Travas consultivas do Postgres (pg_advisory_lock). Valem entre processos: a API com
# vários workers e o "python -m app.cli coletar" disputam a mesma trava, então dois
# ciclos nunca gravam medições e mudam estados ao mesmo tempo.
TRAVAS = {"ciclo": 7301, "limpeza": 7302, "backup": 7303, "notificacoes": 7304}


@contextmanager
def trava(engine: Engine, nome: str) -> Iterator[bool]:
    """Tenta pegar a trava sem esperar. Devolve True se conseguiu; False se outro processo a tem.

    Uso:
        with trava(engine, "ciclo") as consegui:
            if consegui:
                ...
    """
    chave = TRAVAS[nome]
    with engine.connect() as conn:
        consegui = bool(conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": chave}).scalar())
        conn.commit()
        try:
            yield consegui
        finally:
            if consegui:
                conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": chave})
                conn.commit()
