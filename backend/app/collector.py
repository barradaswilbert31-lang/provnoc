from sqlalchemy import text
from sqlalchemy.engine import Engine

from .config import settings
from .cycle import run_cycle
from .provedores import principal
from .repository import TODOS, provedores_do_ciclo
from .sondas import Pinger, SnmpGetter, amostra_snmp, ping, sondar  # noqa: F401 (ping e SnmpGetter são reexportados)


def snmp_padrao(ip: str, if_index: int | None = None) -> dict | None:
    """Amostra SNMP (v2c ou v3) com a configuração do .env (None se o SNMP está desligado)."""
    return amostra_snmp(ip, if_index, settings.credencial_snmp, settings.snmp_port, settings.snmp_timeout)


def inferir(alvos: list[dict], resultados: dict[str, bool]) -> dict[str, bool]:
    """Equipamentos sem IP (CTOs passivas) herdam a observação do pai."""
    pai = {a["name"]: a["parent"] for a in alvos}
    obs = dict(resultados)

    def resolver(nome: str, visto: tuple = ()) -> bool | None:
        if nome in obs:
            return obs[nome]
        if nome in visto or pai.get(nome) is None:
            return None
        v = resolver(pai[nome], visto + (nome,))
        if v is not None:
            obs[nome] = v
        return v

    for a in alvos:
        resolver(a["name"])
    return obs


def alvos(engine: Engine, provedor: int | None = None) -> list[dict]:
    """Os equipamentos do provedor, com IP (vazio nas CTOs), interface SNMP e nome do pai."""
    with engine.connect() as conn:
        return [{"name": r.name, "ip": r.ip, "if_index": r.if_index, "parent": r.parent}
                for r in conn.execute(text(
                    "SELECT d.name, host(d.ip) AS ip, d.snmp_if_index AS if_index, p.name AS parent "
                    "FROM devices d LEFT JOIN devices p ON p.id = d.parent_id WHERE d.provedor_id = :p "
                    "ORDER BY d.name"), {"p": provedor or principal(conn)})]


def collect(engine: Engine, pinger: Pinger = ping, snmp_getter="auto", workers: int = 16,
            provedor: int | None = None):
    """Sonda os equipamentos com IP de um provedor por ICMP e SNMP. Devolve (observações,
    resultados diretos, amostras). Um equipamento está no ar se respondeu a qualquer um dos dois.
    """
    getter = snmp_padrao if snmp_getter == "auto" else snmp_getter
    todos = alvos(engine, provedor)
    com_ip = [a for a in todos if a["ip"]]

    resultados = sondar(com_ip, pinger, getter, workers)
    diretos = {a["name"]: icmp or amostra is not None for a, (icmp, amostra) in zip(com_ip, resultados)}
    amostras = {a["name"]: amostra for a, (_, amostra) in zip(com_ip, resultados) if amostra}
    return inferir(todos, diretos), diretos, amostras


def aplicar(engine: Engine, diretos: dict[str, bool], amostras: dict[str, dict],
            todos: list[dict] | None = None, provedor: int | None = None,
            onus_remotas: dict | None = None, acs_remoto: dict | None = None) -> list[str]:
    """Aplica uma rodada de medições, venha do coletor local ou de um coletor remoto.

    As CTOs herdam a observação do pai, e uma rodada em que nada respondeu é descartada
    (coleta suspeita), para uma falha do próprio coletor não abrir chamados.
    """
    if not diretos:
        return ["Nenhum equipamento com IP para coletar. Em laboratório: python -m app.cli lab preparar"]
    if len(diretos) >= 2 and not any(diretos.values()):
        return ["Coleta suspeita: nenhum equipamento respondeu; ciclo descartado"]
    provedor = provedor or principal(engine)
    obs = inferir(todos if todos is not None else alvos(engine, provedor), diretos)
    return run_cycle(engine, obs, amostras, provedor, onus_remotas, acs_remoto)


def collect_cycle(engine: Engine, pinger: Pinger = ping, snmp_getter="auto",
                  provedor: int | str | None = None) -> list[str]:
    """Um ciclo com medições reais: coleta, aplica a histerese e sincroniza os incidentes.
    Sem provedor, o da plataforma; TODOS, cada provedor ativo, um de cada vez."""
    resumo: list[str] = []
    for p in provedores_do_ciclo(engine, provedor):
        _, diretos, amostras = collect(engine, pinger, snmp_getter, provedor=p)
        resumo += aplicar(engine, diretos, amostras, provedor=p)
    return resumo


def collect_cycle_todos(engine: Engine) -> list[str]:
    """Coleta de todos os provedores ativos (agendador em modo coleta)."""
    return collect_cycle(engine, provedor=TODOS)
