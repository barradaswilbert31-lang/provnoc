from sqlalchemy import text
from sqlalchemy.engine import Engine

from .correlation import correlate, descendants
from .repository import load_rede

ATIVOS = "('open','in_progress','waiting')"


def codigo(incident_id: int) -> str:
    return f"INC-{incident_id:04d}"


def _evento(conn, incident_id: int, descricao: str, autor: str = "sistema") -> None:
    conn.execute(
        text("INSERT INTO incident_events (incident_id, at, author, description) "
             "VALUES (:i, clock_timestamp(), :a, :d)"),
        {"i": incident_id, "a": autor, "d": descricao},
    )


def sync_incidents(engine: Engine) -> list[str]:
    """Aplica o resultado do motor à tabela de incidentes. Devolve um resumo."""
    rede = load_rede(engine)
    achados = {i.root: i for i in correlate(rede)}
    resumo: list[str] = []
    unidos: set[int] = set()

    with engine.begin() as conn:
        ativos = {
            r.root: r
            for r in conn.execute(text(
                "SELECT i.id, d.name AS root, i.clients, i.suppressed_count "
                "FROM incidents i JOIN devices d ON d.id = i.root_device_id "
                f"WHERE i.status IN {ATIVOS}"
            )).all()
        }

        for root, inc in achados.items():
            n_sup = len(inc.suppressed)
            if root in ativos:
                alvo = ativos[root].id
                if (ativos[root].clients, ativos[root].suppressed_count) != (inc.clients, n_sup):
                    conn.execute(
                        text("UPDATE incidents SET clients=:c, suppressed_count=:s, priority=:p "
                             "WHERE id=:i"),
                        {"c": inc.clients, "s": n_sup, "p": inc.priority, "i": alvo})
                    _evento(conn, alvo, f"Impacto atualizado: {inc.clients} clientes, "
                                        f"{n_sup} dependentes suprimidos")
                    resumo.append(f"{codigo(alvo)} atualizado ({inc.clients} clientes)")
            else:
                alvo = conn.execute(
                    text("INSERT INTO incidents (root_device_id, priority, clients, suppressed_count) "
                         "SELECT id, :p, :c, :s FROM devices WHERE name = :n RETURNING id"),
                    {"p": inc.priority, "c": inc.clients, "s": n_sup, "n": root}).scalar_one()
                pai = rede[root].parent
                _evento(conn, alvo, f"Causa raiz identificada: {root}"
                                    + (f" (pai {pai} online)" if pai else " (sem pai)"))
                if inc.suppressed:
                    _evento(conn, alvo, f"{n_sup} dependentes suprimidos: "
                                        + ", ".join(sorted(inc.suppressed)))
                _evento(conn, alvo, f"Chamado aberto: prioridade {inc.priority}, "
                                    f"{inc.clients} clientes afetados")
                _evento(conn, alvo, "Atribuído ao perfil NOC")
                resumo.append(f"{codigo(alvo)} aberto: {root}, {inc.priority}, "
                              f"{inc.clients} clientes")

            # incidentes ativos abaixo desta causa raiz passam a fazer parte dela
            abaixo = set(descendants(rede, root))
            for r, a in ativos.items():
                if r in abaixo and a.id not in unidos:
                    conn.execute(
                        text("UPDATE incidents SET status='merged', merged_into_id=:alvo, "
                             "resolved_at=now() WHERE id=:i"),
                        {"alvo": alvo, "i": a.id})
                    _evento(conn, a.id, f"Unido ao {codigo(alvo)} (nova causa raiz: {root})")
                    _evento(conn, alvo, f"{codigo(a.id)} ({r}) unido a este incidente")
                    unidos.add(a.id)
                    resumo.append(f"{codigo(a.id)} unido ao {codigo(alvo)}")

        for root, a in ativos.items():
            if root in achados or a.id in unidos:
                continue
            conn.execute(
                text("UPDATE incidents SET status='resolved', resolved_at=now() WHERE id=:i"),
                {"i": a.id})
            _evento(conn, a.id, f"{root} voltou a responder; incidente resolvido "
                                "(aguarda confirmação do técnico)")
            resumo.append(f"{codigo(a.id)} resolvido")
    return resumo


def listar(engine: Engine):
    with engine.connect() as conn:
        return conn.execute(text(
            "SELECT i.id, d.name AS root, i.status, i.priority, i.clients, i.suppressed_count, i.assigned_to "
            "FROM incidents i JOIN devices d ON d.id = i.root_device_id ORDER BY i.id"
        )).all()


def historico(engine: Engine, incident_id: int):
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT at, author, description FROM incident_events "
                 "WHERE incident_id = :i ORDER BY id"),
            {"i": incident_id}).all()