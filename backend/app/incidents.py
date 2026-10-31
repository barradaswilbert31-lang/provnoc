from sqlalchemy import bindparam, text
from sqlalchemy.engine import Engine

from .correlation import correlate, descendants
from . import manutencao
from .notificacoes import enfileirar, link
from .provedores import principal
from .repository import load_rede, provedores_do_ciclo

ATIVOS = "('open','in_progress','waiting')"
# oscilação (flapping): a mesma causa raiz cai de novo pouco depois de resolvida
REABRIR_MINUTOS = 30   # resolvido há menos que isso (e ainda não fechado pelo técnico): reabre o mesmo chamado
OSCILANDO_APOS = 3     # nesta reabertura o chamado vira "oscilando" e os avisos de cada ida e volta param


def codigo(incident_id: int) -> str:
    return f"INC-{incident_id:04d}"


def _evento(conn, incident_id: int, descricao: str, autor: str = "sistema") -> None:
    conn.execute(
        text("INSERT INTO incident_events (incident_id, at, author, description) "
             "VALUES (:i, clock_timestamp(), :a, :d)"),
        {"i": incident_id, "a": autor, "d": descricao},
    )


def sync_incidents(engine: Engine, provedor: int | str | None = None) -> list[str]:
    """Aplica o resultado do motor à tabela de incidentes. Devolve um resumo.
    Sem provedor, o da plataforma; TODOS, cada provedor ativo."""
    resumo: list[str] = []
    for p in provedores_do_ciclo(engine, provedor):
        resumo += _sincronizar(engine, p)
    return resumo


def _sincronizar(engine: Engine, provedor: int) -> list[str]:
    rede = load_rede(engine, provedor)
    achados = {i.root: i for i in correlate(rede)}
    resumo: list[str] = []
    unidos: set[int] = set()

    with engine.begin() as conn:
        ativos = {
            r.root: r
            for r in conn.execute(text(
                "SELECT i.id, d.name AS root, i.clients, i.suppressed_count, i.reaberturas "
                "FROM incidents i JOIN devices d ON d.id = i.root_device_id "
                f"WHERE i.provedor_id = :p AND i.status IN {ATIVOS}"
            ), {"p": provedor}).all()
        }

        em_manutencao = manutencao.cobertos(conn, provedor, rede)
        for root, inc in achados.items():
            n_sup = len(inc.suppressed)
            if root not in ativos and root in em_manutencao:
                # manutenção programada: mede e registra, mas não abre chamado nem avisa
                resumo.append(f"{root} fora do ar em manutenção programada (sem chamado)")
                continue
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
            elif (recente := _resolvido_ha_pouco(conn, provedor, root)) is not None:
                alvo, vezes = recente.id, recente.reaberturas + 1
                apos = f"{recente.minutos} min" if recente.minutos else "menos de 1 min"
                conn.execute(
                    text("UPDATE incidents SET status='open', resolved_at=NULL, reaberturas=:v, clients=:c, "
                         "suppressed_count=:s, priority=:pr WHERE id=:i"),
                    {"v": vezes, "c": inc.clients, "s": n_sup, "pr": inc.priority, "i": alvo})
                _evento(conn, alvo, f"{root} voltou a cair {apos} depois de resolvido: "
                                    f"chamado reaberto ({vezes}ª reabertura), prioridade {inc.priority}, "
                                    f"{inc.clients} clientes afetados")
                if vezes < OSCILANDO_APOS:
                    enfileirar(conn, provedor, "chamado_reaberto",
                               f"{codigo(alvo)} reaberto: {root} voltou a cair ({inc.priority})",
                               f"{root} caiu de novo {apos} depois de voltar. O mesmo chamado foi "
                               f"reaberto ({vezes}ª vez).\nClientes afetados: {inc.clients}" + link(f"incidente/{alvo}"))
                elif vezes == OSCILANDO_APOS:
                    _evento(conn, alvo, f"Equipamento oscilando: {vezes} reaberturas. Os avisos de cada queda e "
                                        "volta param; confira o enlace, a energia ou a porta.")
                    enfileirar(conn, provedor, "equipamento_oscilando",
                               f"{codigo(alvo)}: {root} oscilando ({vezes} reaberturas)",
                               f"{root} cai e volta repetidamente ({vezes} reaberturas em pouco tempo). Os avisos de "
                               "cada ida e volta deste chamado param a partir de agora; ele continua no painel."
                               + link(f"incidente/{alvo}"))
                resumo.append(f"{codigo(alvo)} reaberto: {root} voltou a cair ({vezes}ª vez)")
            else:
                alvo = conn.execute(
                    text("INSERT INTO incidents (provedor_id, root_device_id, priority, clients, suppressed_count) "
                         "SELECT provedor_id, id, :pr, :c, :s FROM devices WHERE provedor_id = :p AND name = :n "
                         "RETURNING id"),
                    {"pr": inc.priority, "c": inc.clients, "s": n_sup, "n": root, "p": provedor}).scalar_one()
                pai = rede[root].parent
                _evento(conn, alvo, f"Causa raiz identificada: {root}"
                                    + (f" (pai {pai} online)" if pai else " (sem pai)"))
                if inc.suppressed:
                    _evento(conn, alvo, f"{n_sup} dependentes suprimidos: "
                                        + ", ".join(sorted(inc.suppressed)))
                _evento(conn, alvo, f"Chamado aberto: prioridade {inc.priority}, "
                                    f"{inc.clients} clientes afetados")
                _evento(conn, alvo, "Atribuído ao perfil NOC")
                enfileirar(conn, provedor, "chamado_aberto",
                           f"{codigo(alvo)} aberto: {root} fora do ar ({inc.priority})",
                           f"Causa raiz: {root}" + (f" (pai {pai} online)" if pai else "") + "\n"
                           f"Prioridade: {inc.priority}\nClientes afetados: {inc.clients}\n"
                           + (f"Dependentes suprimidos ({n_sup}): {', '.join(sorted(inc.suppressed))}\n" if n_sup else "")
                           + "Atribuído ao perfil NOC." + link(f"incidente/{alvo}"))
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
            if a.reaberturas >= OSCILANDO_APOS:
                resumo.append(f"{codigo(a.id)} resolvido (oscilando: sem aviso)")
                continue
            enfileirar(conn, provedor, "chamado_resolvido", f"{codigo(a.id)} resolvido: {root} voltou",
                       f"{root} voltou a responder. O chamado foi para Resolvido e aguarda a confirmação "
                       f"do técnico para ser fechado ({a.clients} clientes tinham sido afetados)."
                       + link(f"incidente/{a.id}"))
            resumo.append(f"{codigo(a.id)} resolvido")
    return resumo


def _resolvido_ha_pouco(conn, provedor: int, root: str):
    """O chamado desta causa raiz resolvido há menos de REABRIR_MINUTOS e ainda não fechado."""
    return conn.execute(text(
        "SELECT i.id, i.reaberturas, greatest(0, floor(extract(epoch FROM now() - i.resolved_at) / 60))::int "
        "AS minutos FROM incidents i JOIN devices d ON d.id = i.root_device_id "
        "WHERE i.provedor_id = :p AND d.name = :n AND i.status = 'resolved' "
        "AND i.resolved_at > now() - make_interval(mins => :m) ORDER BY i.id DESC LIMIT 1"),
        {"p": provedor, "n": root, "m": REABRIR_MINUTOS}).one_or_none()


def listar(engine: Engine, provedor: int | None = None):
    with engine.connect() as conn:
        return conn.execute(text(
            "SELECT i.id, d.name AS root, i.status, i.priority, i.clients, i.suppressed_count, i.assigned_to, "
            "i.reaberturas "
            "FROM incidents i JOIN devices d ON d.id = i.root_device_id WHERE i.provedor_id = :p ORDER BY i.id"
        ), {"p": provedor or principal(conn)}).all()


def historico(engine: Engine, incident_id: int):
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT at, author, description FROM incident_events "
                 "WHERE incident_id = :i ORDER BY id"),
            {"i": incident_id}).all()


def vincular_alertas(engine: Engine, provedor: int | str | None = None) -> None:
    """Liga cada alerta solto ao incidente ativo da sua causa raiz.

    O alerta da própria causa raiz fica 'não suprimido'; os dos dependentes ficam suprimidos.
    Alertas de incidentes unidos passam para o incidente que os absorveu.
    """
    for p in provedores_do_ciclo(engine, provedor):
        _vincular(engine, p)


def _vincular(engine: Engine, provedor: int) -> None:
    rede = load_rede(engine, provedor)
    ligar = text(
        "UPDATE alerts SET incident_id = :i, suppressed = (d.name <> :root) "
        "FROM devices d WHERE alerts.device_id = d.id AND alerts.incident_id IS NULL "
        "AND d.provedor_id = :p AND d.name IN :n"
    ).bindparams(bindparam("n", expanding=True))
    mover = text(
        "UPDATE alerts SET incident_id = i.merged_into_id, suppressed = true "
        "FROM incidents i WHERE alerts.incident_id = i.id AND i.status = 'merged' "
        "AND i.merged_into_id IS NOT NULL"
    )
    with engine.begin() as conn:
        ativos = conn.execute(text(
            "SELECT i.id, d.name AS root FROM incidents i JOIN devices d ON d.id = i.root_device_id "
            f"WHERE i.provedor_id = :p AND i.status IN {ATIVOS}"), {"p": provedor}).all()
        for inc in ativos:
            conn.execute(ligar, {"i": inc.id, "root": inc.root, "p": provedor,
                                 "n": [inc.root] + descendants(rede, inc.root)})
        for _ in range(5):   # uniões em cadeia
            if conn.execute(mover).rowcount == 0:
                break


def metricas(engine: Engine, provedor: int | None = None) -> dict:
    """Compara o volume bruto de alertas com o de incidentes (de um provedor)."""
    do_provedor = "device_id IN (SELECT id FROM devices WHERE provedor_id = :p)"
    with engine.connect() as conn:
        p = {"p": provedor or principal(conn)}
        t = conn.execute(text(
            "SELECT count(*) AS total, count(incident_id) AS vinculados, "
            f"count(*) FILTER (WHERE suppressed) AS suprimidos FROM alerts WHERE {do_provedor}"), p).one()
        por = conn.execute(text(
            "SELECT incident_id, count(*) AS alertas, "
            "count(*) FILTER (WHERE suppressed) AS suprimidos FROM alerts "
            f"WHERE incident_id IS NOT NULL AND {do_provedor} GROUP BY incident_id ORDER BY incident_id"), p).all()
    incidentes = len(por)
    reducao = round((t.vinculados - incidentes) * 100 / t.vinculados, 1) if t.vinculados else 0.0
    return {
        "alertas_brutos": t.total,
        "alertas_em_incidentes": t.vinculados,
        "alertas_suprimidos": t.suprimidos,
        "alertas_sem_incidente": t.total - t.vinculados,
        "incidentes": incidentes,
        "reducao_percentual": reducao,
        "por_incidente": [{"code": codigo(r.incident_id), "alertas": r.alertas,
                           "suprimidos": r.suprimidos} for r in por],
    }