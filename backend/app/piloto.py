"""Piloto: a avaliação do NOC em cada chamado e o relatório com as perguntas P1 a P6 do plano
do piloto (docs/piloto/plano-do-piloto.md, seção 2)."""
from datetime import datetime, timedelta, timezone
from statistics import mean, median

from sqlalchemy import text
from sqlalchemy.engine import Engine

from .auth import audit
from .correlation import descendants
from .incidents import _evento, codigo
from .repository import load_rede

AVALIACOES = {"correta": "Causa raiz correta", "incorreta": "Causa raiz errada", "falso_alarme": "Não era falha"}
META_REDUCAO = 70.0        # P1: redução de 70% ou mais
META_ACERTO = 90.0         # P2: 90% ou mais das causas raiz corretas
META_CICLOS = 3            # P3: até 3 ciclos de coleta
META_FALSOS_SEMANA = 2     # P4: no máximo 2 falsos alarmes por semana
META_IMPACTO = 10.0        # P5: diferença de até 10% no impacto


class AvaliacaoInvalida(ValueError):
    pass


def avaliar(engine: Engine, provedor: int, incident_id: int, avaliacao: str, clientes: int | None,
            nota: str | None, usuario: str, ip: str | None = None) -> None:
    if avaliacao not in AVALIACOES:
        raise AvaliacaoInvalida("Avaliação: correta, incorreta ou falso_alarme.")
    nota = (nota or "").strip() or None
    if nota and len(nota) > 300:
        raise AvaliacaoInvalida("Observação: até 300 caracteres.")
    if avaliacao == "incorreta" and not nota:
        raise AvaliacaoInvalida("Diga qual era a causa raiz de verdade (na observação).")
    if clientes is not None and not 0 <= clientes <= 1_000_000:
        raise AvaliacaoInvalida("Clientes confirmados: um número de 0 a 1.000.000.")
    with engine.begin() as conn:
        n = conn.execute(text(
            "UPDATE incidents SET avaliacao = :a, avaliacao_clientes = :c, avaliacao_nota = :n, avaliado_por = :u, "
            "avaliado_em = now() WHERE id = :i AND provedor_id = :p AND status <> 'merged'"),
            {"a": avaliacao, "c": clientes, "n": nota, "u": usuario, "i": incident_id, "p": provedor}).rowcount
        if not n:
            raise LookupError("Incidente não encontrado (ou unido a outro)")
        _evento(conn, incident_id, f"Avaliação do NOC: {AVALIACOES[avaliacao]}"
                + (f"; clientes confirmados: {clientes}" if clientes is not None else "")
                + (f". {nota}" if nota else ""), usuario)
        audit("chamado_avaliado", usuario, codigo(incident_id), avaliacao, ip, conn)


def _pct(a: float, b: float) -> float | None:
    return round(a * 100 / b, 1) if b else None


def _fmt(v: float | None, sufixo: str = "%") -> str:
    return "—" if v is None else f"{v:.1f}".replace(".", ",") + sufixo


def relatorio(engine: Engine, provedor: int, inicio: datetime, fim: datetime,
              semanas: float | None = None, segundos_por_ciclo: int | None = None) -> dict:
    """As respostas às perguntas P1 a P6 nos chamados abertos no período.

    semanas: duração do período em semanas (o laboratório acelerado informa a duração simulada).
    """
    rede = load_rede(engine, provedor)
    with engine.connect() as conn:            # "todo o período" começa quando o provedor foi cadastrado
        criado = conn.execute(text("SELECT criado_em FROM provedores WHERE id = :p"), {"p": provedor}).scalar()
    base = max(inicio, criado) if criado else inicio
    semanas = semanas if semanas is not None else max((fim - base).total_seconds() / 604800, 1 / 7)
    with engine.connect() as conn:
        incs = conn.execute(text(
            "SELECT i.id, d.id AS root_id, d.name AS root, d.type AS tipo_raiz, i.status, i.priority, i.clients, "
            "i.suppressed_count, i.opened_at, i.resolved_at, i.reaberturas, i.tipo, i.causa_provavel, i.avaliacao, "
            "i.avaliacao_clientes, i.avaliacao_nota FROM incidents i JOIN devices d ON d.id = i.root_device_id "
            "WHERE i.provedor_id = :p AND i.status <> 'merged' AND i.opened_at >= :a AND i.opened_at < :b ORDER BY i.id"),
            {"p": provedor, "a": inicio, "b": fim}).all()
        alertas = dict(conn.execute(text(
            "SELECT incident_id, count(*) FROM alerts WHERE kind = 'fora_do_ar' AND incident_id = ANY(CAST(:i AS integer[])) "
            "GROUP BY incident_id"), {"i": [i.id for i in incs]}).all())
        onus = conn.execute(text(
            "SELECT e.at, d.name AS ponto FROM onu_eventos e JOIN onus o ON o.id = e.onu_id "
            "JOIN devices d ON d.id = o.device_id WHERE o.provedor_id = :p AND e.para = 'offline' "
            "AND e.at >= CAST(:a AS timestamptz) - interval '15 minutes' AND e.at < :b"), {"p": provedor, "a": inicio, "b": fim}).all()
        ciclos = {}
        for i in incs:
            if i.tipo != "queda" or i.reaberturas:
                continue
            ciclos[i.id] = conn.execute(text(
                "SELECT count(*) FROM measurements m WHERE m.device_id = :d AND NOT m.ok AND m.at <= :t AND m.at > "
                "coalesce((SELECT max(at) FROM measurements WHERE device_id = :d AND ok AND at <= :t), '-infinity')"),
                {"d": i.root_id, "t": i.opened_at}).scalar()
        med = conn.execute(text(
            "SELECT count(*) AS n, avg(rtt_ms) AS media, max(rtt_ms) AS maximo, "
            "count(*) FILTER (WHERE rtt_ms IS NOT NULL) AS snmp FROM measurements m JOIN devices d ON d.id = m.device_id "
            "WHERE d.provedor_id = :p AND m.at >= :a AND m.at < :b"), {"p": provedor, "a": inicio, "b": fim}).one()
        atd = conn.execute(text(
            "SELECT count(*) FILTER (WHERE estado = 'resolvido' AND diagnostico IS NOT NULL) AS avaliados FROM atendimentos "
            "WHERE provedor_id = :p AND aberto_em >= :a AND aberto_em < :b"), {"p": provedor, "a": inicio, "b": fim}).one()

    # ONUs que caíram dentro do ramo de cada chamado (alarmes que um NOC sem correlação veria)
    def onus_no_ramo(i) -> int:
        ramo = {i.root, *descendants(rede, i.root)} if i.root in rede else {i.root}
        ate = i.resolved_at or fim
        return sum(1 for e in onus if e.ponto in ramo and i.opened_at - timedelta(minutes=15) <= e.at <= ate)

    linhas, agregacao = [], []
    for i in incs:
        brutos = alertas.get(i.id, 0) + onus_no_ramo(i)
        item = {"id": i.id, "code": codigo(i.id), "raiz": i.root, "tipo_raiz": i.tipo_raiz, "tipo": i.tipo,
                "prioridade": i.priority, "clientes": i.clients, "suprimidos": i.suppressed_count,
                "alertas_brutos": brutos, "ciclos": ciclos.get(i.id), "reaberturas": i.reaberturas,
                "causa_provavel": i.causa_provavel, "avaliacao": i.avaliacao, "clientes_confirmados": i.avaliacao_clientes,
                "nota": i.avaliacao_nota, "aberto_em": i.opened_at}
        linhas.append(item)
        if i.tipo == "queda" and brutos >= 2:      # queda que derrubou mais de um equipamento ou ONU
            agregacao.append(item)

    p = []
    brutos = sum(x["alertas_brutos"] for x in agregacao)
    red = _pct(brutos - len(agregacao), brutos)
    p.append(_pergunta("P1", "A correlação reduz o volume a tratar?",
                       f"{brutos} alertas brutos viraram {len(agregacao)} chamado(s): redução de {_fmt(red)}",
                       f"Redução de {META_REDUCAO:.0f}% ou mais", red, lambda v: v >= META_REDUCAO,
                       "Alertas brutos: equipamentos que caíram mais as ONUs que caíram no ramo de cada chamado."))
    aval = [x for x in agregacao if x["avaliacao"] in ("correta", "incorreta")]
    acerto = _pct(sum(1 for x in aval if x["avaliacao"] == "correta"), len(aval))
    pend = sum(1 for x in agregacao if not x["avaliacao"])
    p.append(_pergunta("P2", "A causa raiz apontada está certa?",
                       f"{sum(1 for x in aval if x['avaliacao'] == 'correta')} de {len(aval)} corretas ({_fmt(acerto)})"
                       + (f"; {pend} sem avaliação" if pend else ""),
                       f"{META_ACERTO:.0f}% ou mais corretas", acerto, lambda v: v >= META_ACERTO,
                       "Marcação do NOC em cada chamado de queda com dependentes."))
    cs = [x["ciclos"] for x in linhas if x["ciclos"]]
    txt = (f"mediana de {median(cs):g} ciclo(s), máximo de {max(cs)}" if cs else "sem chamados medidos")
    if cs and segundos_por_ciclo:
        txt += f" (≈ {max(cs) * segundos_por_ciclo // 60} min no pior caso)"
    p.append(_pergunta("P3", "O chamado chega rápido?", txt, f"Até {META_CICLOS} ciclos", max(cs) if cs else None,
                       lambda v: v <= META_CICLOS, "Ciclos sem resposta da causa raiz até a abertura do chamado."))
    falsos = sum(1 for x in linhas if x["avaliacao"] == "falso_alarme")
    por_semana = round(falsos / semanas, 2) if semanas else None
    p.append(_pergunta("P4", "Há falso alarme demais?",
                       f"{falsos} em {_fmt(semanas * 7, ' dia(s)')}: {_fmt(por_semana, ' por semana')}",
                       f"No máximo {META_FALSOS_SEMANA} por semana", por_semana if linhas else None,
                       lambda v: v <= META_FALSOS_SEMANA, "Chamados que o NOC marcou como \"não era falha\"."))
    difs = [abs(x["clientes"] - x["clientes_confirmados"]) * 100 / x["clientes_confirmados"]
            for x in linhas if x["clientes_confirmados"]]
    dif = round(mean(difs), 1) if difs else None
    p.append(_pergunta("P5", "O impacto em clientes bate com a realidade?",
                       f"diferença média de {_fmt(dif)} em {len(difs)} chamado(s) conferido(s)",
                       f"Diferença de até {META_IMPACTO:.0f}%", dif, lambda v: v <= META_IMPACTO,
                       "Clientes informados no chamado contra os confirmados pelo NOC ou pelo ERP."))
    media = float(med.media) if med.media is not None else None
    p.append({"codigo": "P6", "pergunta": "O coletor pesa na rede ou nos equipamentos?",
              "resultado": f"{med.n} medições; SNMP com média de {_fmt(media, ' ms')} e máximo de "
                           f"{_fmt(float(med.maximo) if med.maximo is not None else None, ' ms')}"
                           if med.snmp else f"{med.n} medições (sem leitura SNMP no período)",
              "meta": "Nenhum impacto percebido", "valor": media, "situacao": "informativo",
              "detalhe": "O ProvNOC só lê (GET e GETNEXT). A percepção de lentidão é confirmada com o provedor."})
    return {"inicio": inicio, "fim": fim, "semanas": round(semanas, 3), "chamados": linhas, "perguntas": p,
            "atendimentos_avaliados": atd.avaliados,
            "resumo": {"chamados": len(linhas), "quedas_com_dependentes": len(agregacao),
                       "avaliados": sum(1 for x in linhas if x["avaliacao"]),
                       "metas_atingidas": sum(1 for x in p if x["situacao"] == "atingida"),
                       "metas_medidas": sum(1 for x in p if x["situacao"] in ("atingida", "nao_atingida"))}}


def _pergunta(cod, pergunta, resultado, meta, valor, ok, detalhe) -> dict:
    situacao = "sem_dados" if valor is None else "atingida" if ok(valor) else "nao_atingida"
    return {"codigo": cod, "pergunta": pergunta, "resultado": resultado, "meta": meta, "valor": valor,
            "situacao": situacao, "detalhe": detalhe}


SITUACAO = {"atingida": "Atingida", "nao_atingida": "Não atingida", "sem_dados": "Sem dados", "informativo": "Informativo"}


def markdown(rel: dict, titulo: str = "Relatório do piloto do ProvNOC", contexto: str | None = None) -> str:
    def data(d):
        return d.astimezone(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")
    r = rel["resumo"]
    out = [f"# {titulo}", "",
           f"**Gerado em:** {data(rel['fim'])}. **Período considerado:** {_fmt(rel['semanas'] * 7, ' dia(s)')}.",
           f"**Chamados:** {r['chamados']}, sendo {r['quedas_com_dependentes']} quedas com dependentes; "
           f"{r['avaliados']} avaliados pelo NOC.",
           f"**Metas:** {r['metas_atingidas']} de {r['metas_medidas']} atingidas (P6 é informativa).", ""]
    if contexto:
        out += [contexto, ""]
    out += ["## Respostas", "", "| # | Pergunta | Resultado | Meta | Situação |", "|---|---|---|---|---|"]
    for q in rel["perguntas"]:
        out.append(f"| {q['codigo']} | {q['pergunta']} | {q['resultado']} | {q['meta']} | {SITUACAO[q['situacao']]} |")
    out += ["", "Como cada número foi medido:", ""]
    out += [f"- **{q['codigo']}:** {q['detalhe']}" for q in rel["perguntas"]]
    out += ["", "## Chamados", "", "| Chamado | Causa raiz | Brutos | Ciclos | Clientes | Confirmados | Avaliação |",
            "|---|---|---|---|---|---|---|"]
    for c in rel["chamados"][:200]:
        out.append(f"| {c['code']} | {c['raiz']} ({c['tipo_raiz']}) | {c['alertas_brutos']} | {c['ciclos'] or '—'} | "
                   f"{c['clientes']} | {c['clientes_confirmados'] if c['clientes_confirmados'] is not None else '—'} | "
                   f"{AVALIACOES.get(c['avaliacao'], 'pendente')} |")
    if len(rel["chamados"]) > 200:
        out.append(f"\n({len(rel['chamados']) - 200} chamados a mais não listados.)")
    return "\n".join(out) + "\n"


def periodo(dias: int | None) -> tuple[datetime, datetime]:
    fim = datetime.now(timezone.utc) + timedelta(seconds=1)
    return (fim - timedelta(days=dias) if dias else datetime(2000, 1, 1, tzinfo=timezone.utc)), fim
