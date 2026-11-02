"""Piloto de laboratório: o roteiro do plano do piloto numa rede simulada, em tempo acelerado.

Cria um provedor isolado ("piloto-lab") com a rede FTTH de demonstração, sorteia uma sequência
de ocorrências (quedas de OLT, POP, porta PON e CTO, falta de energia, oscilação, perda de
pacote, ONU isolada, manutenção programada) e roda os ciclos de coleta. Como o laboratório
sabe o que injetou, ele faz o papel do NOC: marca cada chamado como causa raiz correta,
errada ou "não era falha" e confere os clientes afetados. No fim, o relatório P1 a P6.

O resultado mede a lógica do ProvNOC (correlação, histerese, regras das ONUs), e não a rede de
um provedor: equipamento real, MIB de fabricante e comportamento do NOC ficam para o piloto real.
"""
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.engine import Engine

from . import demo_ftth, manutencao, piloto, provedores
from .clientes import _subarvore
from .cycle import run_cycle
from .repository import load_rede

SLUG = "piloto-lab"
NOME = "Piloto de laboratório"
USUARIOS = [("gestor.piloto", "Gestor do piloto de laboratório", "gestor"),
            ("noc.piloto", "NOC do piloto de laboratório", "noc")]

# tipo: (peso no sorteio, abre chamado?, descrição)
CENARIOS = {
    "olt": (2, True, "OLT fora do ar"),
    "pop": (1, True, "POP fora do ar"),
    "pon_fibra": (3, True, "Fibra rompida numa porta PON"),
    "cto_fibra": (3, True, "Fibra rompida numa CTO"),
    "pon_energia": (2, True, "Falta de energia no bairro de uma porta PON"),
    "oscilacao": (1, True, "Porta PON oscilando (cai e volta 3 vezes)"),
    "onu_isolada": (3, False, "Uma ONU caída sozinha"),
    "poucas_onus": (2, False, "2 de 15 ONUs de uma CTO caídas"),
    "perda_pacote": (3, False, "Perda de pacote: um ciclo sem resposta"),
    "manutencao": (1, False, "Queda de OLT dentro de manutenção programada"),
}


@dataclass
class Ocorrencia:
    tipo: str
    alvo: str
    inicio: int                      # ciclo
    fim: int                         # ciclo em que é reparada
    clientes_esperados: int = 0
    incidentes: list[int] = field(default_factory=list)
    detalhes: dict = field(default_factory=dict)

    @property
    def abre(self) -> bool:
        return CENARIOS[self.tipo][1]


def _onus(conn, pid: int, nomes: list[str], falha: str | None) -> None:
    conn.execute(text("UPDATE onus o SET sim_falha = :f FROM devices d WHERE d.id = o.device_id AND o.provedor_id = :p "
                      "AND d.name = ANY(CAST(:n AS text[]))"), {"f": falha, "p": pid, "n": nomes})


def _onus_por_id(conn, ids: list[int], falha: str | None) -> None:
    conn.execute(text("UPDATE onus SET sim_falha = :f WHERE id = ANY(CAST(:i AS integer[]))"), {"f": falha, "i": ids})


def _falha(conn, pid: int, nomes: list[str], valor: bool) -> None:
    conn.execute(text("UPDATE devices SET sim_fault = :v WHERE provedor_id = :p AND name = ANY(CAST(:n AS text[]))"),
                 {"v": valor, "p": pid, "n": nomes})


def _clientes_no_ramo(conn, pid: int, ramo: set[str]) -> int:
    return conn.execute(text(
        "SELECT count(*) FROM onus o JOIN devices d ON d.id = o.device_id JOIN clientes c ON c.id = o.cliente_id "
        "WHERE o.provedor_id = :p AND c.situacao = 'ativo' AND d.name = ANY(CAST(:n AS text[]))"),
        {"p": pid, "n": sorted(ramo)}).scalar()


def sortear(rng: random.Random, ciclos: int, rede) -> list[Ocorrencia]:
    """Uma ocorrência por vez, com intervalos de calma entre elas."""
    olts = sorted(n for n, x in rede.items() if x.type == "olt")
    pops = sorted(n for n, x in rede.items() if x.type == "pop")
    pons = sorted(n for n, x in rede.items() if x.type == "pon")
    ctos = sorted(n for n, x in rede.items() if x.type == "cto")
    tipos, pesos = zip(*[(t, c[0]) for t, c in CENARIOS.items()])
    saida, c = [], 3
    while True:
        tipo = rng.choices(tipos, pesos)[0]
        alvo = {"olt": olts, "pop": pops, "pon_fibra": pons, "pon_energia": pons, "oscilacao": pons,
                "cto_fibra": ctos, "onu_isolada": ctos, "poucas_onus": ctos, "manutencao": olts,
                "perda_pacote": olts + pops}[tipo]
        dur = {"perda_pacote": 1, "oscilacao": 18}.get(tipo, rng.randint(4, 12))
        if c + dur + 6 >= ciclos:
            break
        saida.append(Ocorrencia(tipo, rng.choice(alvo), c, c + dur))
        c += dur + rng.randint(6, 14)          # tempo para voltar e o chamado resolver
    return saida


def _aplicar(engine: Engine, pid: int, o: Ocorrencia, ciclo: int, rede, rng: random.Random) -> None:
    """Liga ou desliga a ocorrência conforme o ciclo."""
    ramo = _subarvore(rede, o.alvo)
    with engine.begin() as conn:
        if ciclo == o.inicio:
            if o.tipo in ("olt", "pop", "pon_fibra", "cto_fibra"):
                _falha(conn, pid, sorted(ramo), True)
            elif o.tipo == "pon_energia":
                _onus(conn, pid, sorted(ramo), "dying_gasp")
            elif o.tipo == "onu_isolada":
                ids = conn.execute(text("SELECT o.id FROM onus o JOIN devices d ON d.id = o.device_id "
                                        "WHERE d.name = :n AND o.provedor_id = :p ORDER BY o.id"),
                                   {"n": o.alvo, "p": pid}).scalars().all()
                o.detalhes["onus"] = [rng.choice(ids)]
                _onus_por_id(conn, o.detalhes["onus"], "los")
            elif o.tipo == "poucas_onus":
                ids = conn.execute(text("SELECT o.id FROM onus o JOIN devices d ON d.id = o.device_id "
                                        "WHERE d.name = :n AND o.provedor_id = :p ORDER BY o.id"),
                                   {"n": o.alvo, "p": pid}).scalars().all()
                o.detalhes["onus"] = rng.sample(ids, 2)
                _onus_por_id(conn, o.detalhes["onus"], "los")
            elif o.tipo == "perda_pacote":
                _falha(conn, pid, sorted(ramo), True)
            if o.abre:
                o.clientes_esperados = _clientes_no_ramo(conn, pid, ramo)
        if o.tipo == "oscilacao":            # 4 ciclos fora, 3 no ar, três vezes
            fase = (ciclo - o.inicio) % 7
            if o.inicio <= ciclo < o.fim and fase in (0, 4):
                _falha(conn, pid, sorted(ramo), fase == 0)
        if ciclo == o.fim:
            if o.tipo in ("olt", "pop", "pon_fibra", "cto_fibra", "perda_pacote", "oscilacao", "manutencao"):
                _falha(conn, pid, sorted(ramo), False)
            elif o.tipo == "pon_energia":
                _onus(conn, pid, sorted(ramo), None)
            elif o.tipo in ("onu_isolada", "poucas_onus"):
                _onus_por_id(conn, o.detalhes["onus"], None)
    if o.tipo == "manutencao" and ciclo == o.inicio:
        m = manutencao.criar(engine, pid, o.alvo, None, datetime.now(timezone.utc) + timedelta(hours=2),
                             "troca de placa (piloto de laboratório)", "piloto-lab")
        o.detalhes["janela"] = m["id"]
        with engine.begin() as conn:
            _falha(conn, pid, sorted(ramo), True)
    if o.tipo == "manutencao" and ciclo == o.fim + 4:
        manutencao.encerrar(engine, pid, o.detalhes["janela"], "piloto-lab")


def rodar(engine: Engine, ciclos: int = 600, semente: int = 7, segundos_por_ciclo: int = 60,
          onus_por_cto: int = 15, progresso=None) -> dict:
    demo_ftth.apagar(engine, SLUG)
    criado = demo_ftth.criar(engine, onus_por_cto, SLUG, NOME, USUARIOS)
    pid = criado["provedor"]
    rede = load_rede(engine, pid)
    rng = random.Random(semente)
    ocorrencias = sortear(rng, ciclos, rede)
    inicio = datetime.now(timezone.utc)
    vistos: dict[int, int] = {}                  # incidente -> ciclo em que apareceu
    for ciclo in range(ciclos):
        for o in ocorrencias:
            if o.inicio <= ciclo <= o.fim + 4:
                _aplicar(engine, pid, o, ciclo, rede, rng)
        run_cycle(engine, provedor=pid)
        with engine.begin() as conn:
            for i in conn.execute(text("SELECT id FROM incidents WHERE provedor_id = :p AND status <> 'merged'"),
                                  {"p": pid}).scalars():
                vistos.setdefault(i, ciclo)
            # o técnico confirma e fecha o que já voltou, fora de uma oscilação em andamento
            # (sem isso, uma nova queda no mesmo equipamento, minutos depois em tempo real, reabriria o chamado)
            em_oscilacao = [o.alvo for o in ocorrencias if o.tipo == "oscilacao" and o.inicio <= ciclo <= o.fim + 2]
            conn.execute(text(
                "UPDATE incidents i SET status = 'closed' FROM devices d WHERE d.id = i.root_device_id "
                "AND i.provedor_id = :p AND i.status = 'resolved' AND NOT d.name = ANY(CAST(:o AS text[]))"),
                {"p": pid, "o": em_oscilacao})
        if progresso and ciclo % 50 == 0:
            progresso(ciclo, ciclos)
    fim = datetime.now(timezone.utc) + timedelta(seconds=1)

    # o laboratório faz o papel do NOC: compara cada chamado com o que foi injetado
    def dona(ciclo_visto: int) -> Ocorrencia | None:
        for o in ocorrencias:
            if o.inicio <= ciclo_visto <= o.fim + 6:
                return o
        return None
    with engine.connect() as conn:
        raizes = dict(conn.execute(text("SELECT i.id, d.name FROM incidents i JOIN devices d ON d.id = i.root_device_id "
                                        "WHERE i.provedor_id = :p"), {"p": pid}).all())
    for iid, c in sorted(vistos.items()):
        o = dona(c)
        raiz = raizes[iid]
        if o is None or not o.abre:
            piloto.avaliar(engine, pid, iid, "falso_alarme", None,
                           f"Laboratório: nada que abrisse chamado foi injetado ({o.tipo if o else 'calmaria'})", "piloto-lab")
            if o:
                o.incidentes.append(iid)
            continue
        o.incidentes.append(iid)
        if raiz == o.alvo:
            piloto.avaliar(engine, pid, iid, "correta", o.clientes_esperados, None, "piloto-lab")
        else:
            piloto.avaliar(engine, pid, iid, "incorreta", o.clientes_esperados,
                           f"Laboratório: a falha injetada foi em {o.alvo}, não em {raiz}", "piloto-lab")

    semanas = ciclos * segundos_por_ciclo / 604800
    rel = piloto.relatorio(engine, pid, inicio, fim, semanas=semanas, segundos_por_ciclo=segundos_por_ciclo)
    por_tipo = {}
    for o in ocorrencias:
        t = por_tipo.setdefault(o.tipo, {"tipo": o.tipo, "descricao": CENARIOS[o.tipo][2], "abre": o.abre,
                                         "ocorrencias": 0, "com_chamado": 0, "chamados": 0, "raiz_certa": 0})
        t["ocorrencias"] += 1
        t["chamados"] += len(o.incidentes)
        t["com_chamado"] += 1 if o.incidentes else 0
        t["raiz_certa"] += 1 if o.incidentes and all(raizes[i] == o.alvo for i in o.incidentes) else 0
    rel["laboratorio"] = {"ciclos": ciclos, "semente": semente, "segundos_por_ciclo": segundos_por_ciclo,
                          "clientes": criado["clientes"], "senhas": criado["senhas"],
                          "ocorrencias": len(ocorrencias), "por_tipo": sorted(por_tipo.values(), key=lambda x: x["tipo"])}
    return rel


def markdown(rel: dict) -> str:
    lab = rel["laboratorio"]
    horas = lab["ciclos"] * lab["segundos_por_ciclo"] / 3600
    contexto = (
        f"**Como foi feito:** {lab['ciclos']} ciclos de coleta de {lab['segundos_por_ciclo']} s "
        f"(≈ {horas:.0f} horas de operação, rodadas em tempo acelerado), semente {lab['semente']}, "
        f"rede FTTH simulada com 2 OLTs, 8 portas PON, 16 CTOs e {lab['clientes']} clientes. "
        f"Foram sorteadas {lab['ocorrencias']} ocorrências, uma de cada vez. O próprio laboratório fez o papel do NOC: "
        "como ele sabe o que injetou, marcou cada chamado como correto, errado ou falso alarme e informou os "
        "clientes de verdade.\n\n"
        "**O que isto mede e o que não mede:** mede a lógica do ProvNOC (correlação, histerese, regras das ONUs, "
        "manutenção, oscilação). Não mede equipamento real, MIB de fabricante nem o comportamento de um NOC de "
        "verdade: isso é o piloto num provedor (docs/piloto/plano-do-piloto.md). Para repetir: "
        f"`python -m app.cli piloto-lab --ciclos {lab['ciclos']} --semente {lab['semente']}`." + "\n\n"
        "**Atenção ao ler:** os números são favoráveis por construção (rede simulada, falhas limpas). P1 conta cada "
        "ONU caída como um alarme bruto; P5 compara o chamado com o mesmo cadastro que gerou a contagem; P6 não é "
        "medido sem equipamento real.")
    texto = piloto.markdown(rel, "Relatório do piloto de laboratório", contexto)
    linhas = ["", "## Ocorrências injetadas", "",
              "| Ocorrência | Esperado | Vezes | Com chamado | Chamados | Causa raiz certa |", "|---|---|---|---|---|---|"]
    for t in lab["por_tipo"]:
        linhas.append(f"| {t['descricao']} | {'um chamado' if t['abre'] else 'nenhum chamado'} | {t['ocorrencias']} | "
                      f"{t['com_chamado']} | {t['chamados']} | {t['raiz_certa'] if t['abre'] else '—'} |")
    # a tabela de ocorrências vem antes da lista de chamados, que é longa
    marca = "\n## Chamados\n"
    return texto.replace(marca, "\n".join(linhas) + "\n" + marca, 1)


def provedor_existe(engine: Engine) -> bool:
    return provedores.por_slug(engine, SLUG) is not None
