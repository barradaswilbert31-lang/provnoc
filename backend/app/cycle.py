from sqlalchemy import bindparam, text
from sqlalchemy.engine import Engine

from . import acesso, acs
from .correlation import alcancaveis, isolados
from .incidents import sync_incidents, vincular_alertas
from .provedores import principal
from .repository import TODOS, load_rede, provedores_do_ciclo

DOWN_AFTER = 3   # falhas consecutivas para declarar "fora do ar"
UP_AFTER = 2     # sucessos consecutivos para voltar a "no ar"


def next_state(status: str, fail_streak: int, ok_streak: int, ok: bool) -> tuple[str, int, int]:
    """Aplica uma observação (ok = respondeu) e devolve (status, falhas_seguidas, sucessos_seguidos)."""
    if ok:
        ok_streak += 1
        fail_streak = 0
        if status == "unknown" or (status == "down" and ok_streak >= UP_AFTER):
            status = "up"
    else:
        fail_streak += 1
        ok_streak = 0
        if status != "down" and fail_streak >= DOWN_AFTER:
            status = "down"
    return status, fail_streak, ok_streak


def next_interface(caida: bool, falhas: int, sucessos: int, if_status: int | None) -> tuple[bool, int, int]:
    """Histerese da interface monitorada, como a do equipamento: 3 leituras fora de "up" (1)
    seguidas para declarar a interface caída e 2 em "up" para voltar. Sem leitura, nada muda."""
    if if_status is None:
        return caida, falhas, sucessos
    if if_status == 1:
        sucessos, falhas = sucessos + 1, 0
        if caida and sucessos >= UP_AFTER:
            caida = False
    else:
        falhas, sucessos = falhas + 1, 0
        if not caida and falhas >= DOWN_AFTER:
            caida = True
    return caida, falhas, sucessos


def _definir_falha(engine: Engine, nome: str, valor: bool, provedor: int | None) -> int:
    """Falha: o equipamento e quem fica sem caminho, contando as falhas já injetadas. Reparo: o
    equipamento e quem depende dele por algum caminho (pai ou pai reserva)."""
    provedor = provedor or principal(engine)
    rede = load_rede(engine, provedor)
    if nome not in rede:
        raise KeyError(nome)
    if valor:
        with engine.connect() as conn:
            ja = set(conn.execute(text("SELECT name FROM devices WHERE provedor_id = :p AND sim_fault"),
                                  {"p": provedor}).scalars())
        nomes = [n for n in isolados(rede, ja | {nome}) if n not in ja]
    else:
        nomes = [nome] + alcancaveis(rede, nome)
    stmt = text("UPDATE devices SET sim_fault = :v WHERE provedor_id = :p AND name IN :n").bindparams(
        bindparam("n", expanding=True))
    with engine.begin() as conn:
        conn.execute(stmt, {"v": valor, "n": nomes, "p": provedor})
    return len(nomes)


def inject_fault(engine: Engine, nome: str, provedor: int | None = None) -> int:
    """Simula que o equipamento e tudo abaixo dele deixaram de responder."""
    return _definir_falha(engine, nome, True, provedor)


def repair_fault(engine: Engine, nome: str, provedor: int | None = None) -> int:
    """Simula que o equipamento e os dependentes voltaram a responder."""
    return _definir_falha(engine, nome, False, provedor)


def streaks(engine: Engine, provedor: int | None = None) -> dict[str, int]:
    with engine.connect() as conn:
        return {r.name: r.fail_streak
                for r in conn.execute(text("SELECT name, fail_streak FROM devices WHERE provedor_id = :p"),
                                      {"p": provedor or principal(conn)})}


def run_cycle(engine: Engine, observacoes: dict[str, bool] | None = None,
              amostras: dict[str, dict] | None = None, provedor: int | str | None = None,
              onus_remotas: dict | None = None, acs_remoto: dict | None = None) -> list[str]:
    """Um ciclo de coleta: grava as medições, atualiza o estado, gera alertas e sincroniza incidentes.

    observacoes: nome -> True se respondeu. Sem ela, usa a falha simulada (sim_fault).
    amostras: nome -> {rtt_ms, uptime_s, if_status} lidos por SNMP (opcional).
    provedor: só os equipamentos dele (sem provedor: o da plataforma); TODOS: um ciclo para
    cada provedor ativo. Os nomes valem dentro do provedor.
    """
    resumo: list[str] = []
    for p in provedores_do_ciclo(engine, provedor):
        resumo += _ciclo(engine, p, observacoes, amostras or {}, onus_remotas, acs_remoto)
    return resumo


def run_cycle_todos(engine: Engine) -> list[str]:
    """Ciclo simulado de todos os provedores ativos (agendador em modo simulação)."""
    return run_cycle(engine, provedor=TODOS)


def _ciclo(engine: Engine, provedor: int, observacoes: dict[str, bool] | None, amostras: dict[str, dict],
           onus_remotas: dict | None = None, acs_remoto: dict | None = None) -> list[str]:
    mudancas: list[str] = []
    medicoes: list[dict] = []
    alertas: list[dict] = []
    with engine.begin() as conn:
        linhas = conn.execute(text(
            "SELECT id, name, status, fail_streak, ok_streak, sim_fault, snmp_if_index, if_caida, if_fail_streak, "
            "if_ok_streak FROM devices WHERE provedor_id = :p ORDER BY name"), {"p": provedor}).all()
        obs = {r.name: observacoes[r.name] if observacoes is not None and r.name in observacoes else not r.sim_fault
               for r in linhas}
        # rede de acesso: as ONUs de cada OLT que respondeu; uma CTO ou porta PON com metade ou
        # mais das ONUs fora do ar conta como fora do ar (fibra rompida, splitter, energia)
        resumo_onus, pelas_onus = acesso.coletar(conn, provedor, load_rede(engine, provedor), obs,
                                                 remotas=onus_remotas)
        mudancas += resumo_onus
        # roteadores dos clientes (TR-069): não mudam o estado da rede, só a ficha do cliente
        mudancas += acs.coletar(conn, provedor, acs_remoto)
        for r in linhas:
            ok = obs[r.name] and r.name not in pelas_onus
            a = amostras.get(r.name, {})
            medicoes.append({"d": str(r.id), "ok": ok, "rtt": a.get("rtt_ms"),
                             "up": a.get("uptime_s"), "ifs": a.get("if_status")})
            st, f, o = next_state(r.status, r.fail_streak, r.ok_streak, ok)
            # a interface monitorada só é avaliada com o equipamento respondendo
            leitura = a.get("if_status") if ok and r.snmp_if_index else None
            ic, iff, ifo = next_interface(r.if_caida, r.if_fail_streak, r.if_ok_streak, leitura)
            if (ic, iff, ifo) != (r.if_caida, r.if_fail_streak, r.if_ok_streak):
                conn.execute(text("UPDATE devices SET if_caida = :c, if_fail_streak = :f, if_ok_streak = :o "
                                  "WHERE id = CAST(:d AS uuid)"), {"c": ic, "f": iff, "o": ifo, "d": str(r.id)})
                if ic != r.if_caida:
                    mudancas.append(f"{r.name}: interface {r.snmp_if_index} " + ("caída" if ic else "de volta"))
                    if ic:
                        alertas.append({"d": str(r.id), "k": "interface_caida"})
            if (st, f, o) == (r.status, r.fail_streak, r.ok_streak):
                continue
            if st != r.status:
                conn.execute(text("UPDATE devices SET status = :s, fail_streak = :f, ok_streak = :o, "
                                  "status_since = now() WHERE id = CAST(:d AS uuid)"),
                             {"s": st, "f": f, "o": o, "d": str(r.id)})
                mudancas.append(f"{r.name}: {r.status} → {st}")
                if st == "down":
                    alertas.append({"d": str(r.id), "k": "fora_do_ar"})
            else:
                conn.execute(text("UPDATE devices SET fail_streak = :f, ok_streak = :o WHERE id = CAST(:d AS uuid)"),
                             {"f": f, "o": o, "d": str(r.id)})
        if medicoes:
            conn.execute(text("INSERT INTO measurements (device_id, ok, rtt_ms, uptime_s, if_status) "
                              "VALUES (CAST(:d AS uuid), :ok, :rtt, :up, :ifs)"), medicoes)
        if alertas:
            conn.execute(text("INSERT INTO alerts (device_id, kind) VALUES (CAST(:d AS uuid), :k)"), alertas)
    resumo = mudancas + sync_incidents(engine, provedor)
    vincular_alertas(engine, provedor)
    return resumo
