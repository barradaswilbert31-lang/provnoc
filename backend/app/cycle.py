from sqlalchemy import bindparam, text
from sqlalchemy.engine import Engine

from .correlation import descendants
from .incidents import sync_incidents, vincular_alertas
from .repository import load_rede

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


def _afetados(engine: Engine, nome: str) -> list[str]:
    rede = load_rede(engine)
    if nome not in rede:
        raise KeyError(nome)
    return [nome] + descendants(rede, nome)


def _definir_falha(engine: Engine, nome: str, valor: bool) -> int:
    nomes = _afetados(engine, nome)
    stmt = text("UPDATE devices SET sim_fault = :v WHERE name IN :n").bindparams(
        bindparam("n", expanding=True))
    with engine.begin() as conn:
        conn.execute(stmt, {"v": valor, "n": nomes})
    return len(nomes)


def inject_fault(engine: Engine, nome: str) -> int:
    """Simula que o equipamento e tudo abaixo dele deixaram de responder."""
    return _definir_falha(engine, nome, True)


def repair_fault(engine: Engine, nome: str) -> int:
    """Simula que o equipamento e os dependentes voltaram a responder."""
    return _definir_falha(engine, nome, False)


def streaks(engine: Engine) -> dict[str, int]:
    with engine.connect() as conn:
        return {r.name: r.fail_streak
                for r in conn.execute(text("SELECT name, fail_streak FROM devices"))}


def run_cycle(engine: Engine, observacoes: dict[str, bool] | None = None,
              amostras: dict[str, dict] | None = None) -> list[str]:
    """Um ciclo de coleta: grava as medições, atualiza o estado, gera alertas e sincroniza incidentes.

    observacoes: nome -> True se respondeu. Sem ela, usa a falha simulada (sim_fault).
    amostras: nome -> {rtt_ms, uptime_s, if_status} lidos por SNMP (opcional).
    O coletor real passa as medições por aqui.
    """
    mudancas: list[str] = []
    medicoes: list[dict] = []
    alertas: list[dict] = []
    amostras = amostras or {}
    with engine.begin() as conn:
        linhas = conn.execute(text(
            "SELECT id, name, status, fail_streak, ok_streak, sim_fault "
            "FROM devices ORDER BY name")).all()
        for r in linhas:
            if observacoes is not None and r.name in observacoes:
                ok = observacoes[r.name]
            else:
                ok = not r.sim_fault
            a = amostras.get(r.name, {})
            medicoes.append({"d": str(r.id), "ok": ok, "rtt": a.get("rtt_ms"),
                             "up": a.get("uptime_s"), "ifs": a.get("if_status")})
            st, f, o = next_state(r.status, r.fail_streak, r.ok_streak, ok)
            if (st, f, o) == (r.status, r.fail_streak, r.ok_streak):
                continue
            if st != r.status:
                conn.execute(text("UPDATE devices SET status = :s, fail_streak = :f, ok_streak = :o, "
                                  "status_since = now() WHERE name = :n"),
                             {"s": st, "f": f, "o": o, "n": r.name})
                mudancas.append(f"{r.name}: {r.status} → {st}")
                if st == "down":
                    alertas.append({"d": str(r.id)})
            else:
                conn.execute(text("UPDATE devices SET fail_streak = :f, ok_streak = :o WHERE name = :n"),
                             {"f": f, "o": o, "n": r.name})
        if medicoes:
            conn.execute(text("INSERT INTO measurements (device_id, ok, rtt_ms, uptime_s, if_status) "
                              "VALUES (CAST(:d AS uuid), :ok, :rtt, :up, :ifs)"), medicoes)
        if alertas:
            conn.execute(text("INSERT INTO alerts (device_id) VALUES (CAST(:d AS uuid))"), alertas)
    resumo = mudancas + sync_incidents(engine)
    vincular_alertas(engine)
    return resumo