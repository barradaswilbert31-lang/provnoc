"""Rede de acesso (FTTH): o estado de cada ONU e a cor de cada cliente.

As ONUs não são equipamentos da topologia (seriam milhares, e a queda de uma ONU não abre
chamado). Cada ONU fica pendurada numa CTO ou porta PON, e é por esse ponto que ela entra
na correlação.
"""
from dataclasses import dataclass

STATUS_ONU = ("online", "offline", "sem_leitura")
MOTIVOS = ("los", "dying_gasp", "desconhecido")
CORES = ("verde", "amarelo", "vermelho", "cinza")
MOTIVO_TEXTO = {"los": "LOS: perda de sinal óptico (fibra ou conector)",
                "dying_gasp": "dying gasp: a ONU perdeu energia",
                "desconhecido": "motivo não informado pela OLT"}


@dataclass(frozen=True)
class Limites:
    """Faixas de sinal (dBm) e de quedas do provedor. RX entre bom e max é verde; entre min e bom,
    amarelo; abaixo de min ou acima de max (saturado), vermelho."""
    bom: float = -25.0
    minimo: float = -27.0
    maximo: float = -8.0
    quedas_amarelo: int = 3


def limites_do_provedor(conn, provedor: int) -> Limites:
    from sqlalchemy import text
    r = conn.execute(text("SELECT onu_rx_bom, onu_rx_min, onu_rx_max, onu_quedas_amarelo FROM provedores "
                          "WHERE id = :p"), {"p": provedor}).one()
    return Limites(r.onu_rx_bom, r.onu_rx_min, r.onu_rx_max, r.onu_quedas_amarelo)


def classificar(status: str, rx_dbm: float | None, quedas_24h: int, situacao: str | None,
                lim: Limites) -> tuple[str, str]:
    """A cor do cliente e o porquê, para o atendente.

    Cinza não tira conclusão: sem leitura (OLT inacessível) ou cliente que não está ativo.
    """
    if situacao is not None and situacao != "ativo":
        return "cinza", f"Cliente {situacao}: sem acompanhamento"
    if status == "sem_leitura":
        return "cinza", "Sem leitura recente da OLT: não dá para concluir nada"
    if status == "offline":
        return "vermelho", "ONU fora do ar"
    if rx_dbm is not None and rx_dbm < lim.minimo:
        return "vermelho", f"Sinal fraco demais ({fmt_dbm(rx_dbm)}, abaixo de {fmt_dbm(lim.minimo)})"
    if rx_dbm is not None and rx_dbm > lim.maximo:
        return "vermelho", f"Sinal forte demais, receptor saturado ({fmt_dbm(rx_dbm)})"
    if rx_dbm is not None and rx_dbm < lim.bom:
        return "amarelo", f"Sinal degradado ({fmt_dbm(rx_dbm)}): candidato a manutenção preventiva"
    if quedas_24h >= lim.quedas_amarelo:
        return "amarelo", f"{quedas_24h} quedas nas últimas 24 h"
    return "verde", "Conexão óptica saudável" + (f" ({fmt_dbm(rx_dbm)})" if rx_dbm is not None else "")


def fmt_dbm(v: float) -> str:
    return f"{v:.1f} dBm".replace(".", ",").replace("-", "−")


# ---------- coleta das ONUs (a cada ciclo) ----------
MIN_ONUS_PONTO = 2       # com menos ONUs que isso, uma queda é sempre "isolada"
FRACAO_QUEDA = 0.5       # metade ou mais das ONUs de uma CTO/porta PON caídas: o ponto caiu
SINAL_DELTA = 1.0        # o histórico do sinal grava quando muda 1 dB ou mais...
SINAL_A_CADA_MIN = 60    # ...ou uma vez por hora


def olt_de(rede, ponto: str | None) -> str | None:
    vistos, atual = set(), ponto
    while atual and atual in rede and atual not in vistos:
        if rede[atual].type == "olt":
            return atual
        vistos.add(atual)
        atual = rede[atual].parent
    return None


def _ramo_ate_olt(rede, ponto: str) -> list[str]:
    """Os pontos passivos entre a ONU e a OLT (CTO, porta PON...)."""
    saida, vistos, atual = [], set(), ponto
    while atual and atual in rede and atual not in vistos and rede[atual].type != "olt":
        saida.append(atual)
        vistos.add(atual)
        atual = rede[atual].parent
    return saida


def coletar(conn, provedor: int, rede, obs: dict[str, bool], adaptadores=None,
            remotas: dict | None = None) -> tuple[list[str], set[str]]:
    """Lê as ONUs de cada OLT que tem adaptador e atualiza o estado delas.

    OLT sem resposta neste ciclo (obs falso) ou que falhou na leitura: as ONUs dela ficam sem
    leitura (cinza), sem conclusão. Devolve (resumo, pontos passivos que caíram pelas ONUs).

    remotas: num ciclo que veio de um coletor remoto, as leituras que ele fez dentro da rede do
    provedor, por OLT ({olt: [LeituraOnu] ou None se a leitura falhou}). As OLTs de adaptador
    remoto usam só isso; o simulador continua rodando aqui.
    """
    from sqlalchemy import text
    from .adaptadores import ADAPTADORES, LeituraFalhou, Olt, OnuEsperada
    adaptadores = adaptadores or ADAPTADORES
    onus = conn.execute(text(
        "SELECT o.id, o.numero_serie, d.name AS ponto, o.status, o.motivo, o.rx_dbm, o.sim_falha, o.sim_atenuacao "
        "FROM onus o JOIN devices d ON d.id = o.device_id WHERE o.provedor_id = :p"), {"p": provedor}).all()
    if not onus:
        return [], set()
    olts = {r.name: r for r in conn.execute(text(
        "SELECT name, host(ip) AS ip, adaptador FROM devices WHERE provedor_id = :p AND type = 'olt'"),
        {"p": provedor})}
    em_falha = set(conn.execute(text("SELECT name FROM devices WHERE provedor_id = :p AND sim_fault"),
                                {"p": provedor}).scalars())
    por_olt: dict[str, list] = {}
    for o in onus:
        por_olt.setdefault(olt_de(rede, o.ponto) or "", []).append(o)

    leituras: dict[int, tuple[str, str | None, float | None]] = {}
    resumo: list[str] = []
    for nome, lista in por_olt.items():
        cfg = olts.get(nome)
        if not nome or cfg is None or not cfg.adaptador or cfg.adaptador not in adaptadores:
            continue                                   # ninguém lê estas ONUs: ficam como estão
        if not obs.get(nome, True):
            for o in lista:
                leituras[o.id] = ("sem_leitura", o.motivo, None)
            continue
        alvo = Olt(nome, cfg.ip, [OnuEsperada(o.numero_serie, o.sim_falha, o.sim_atenuacao,
                                              any(x in em_falha for x in _ramo_ate_olt(rede, o.ponto)))
                                  for o in lista])
        adaptador = adaptadores[cfg.adaptador]
        try:
            if remotas is not None and getattr(adaptador, "remoto", False):
                if remotas.get(nome) is None:
                    raise LeituraFalhou("o coletor remoto não conseguiu ler esta OLT" if nome in remotas
                                        else "o coletor remoto não mandou leitura desta OLT")
                lidas = {l.serie: l for l in remotas[nome]}
            else:
                lidas = {l.serie: l for l in adaptador.ler(alvo)}
        except LeituraFalhou as e:
            resumo.append(f"ONUs de {nome} sem leitura: {e}")
            lidas = {}
        for o in lista:
            l = lidas.get(o.numero_serie)
            leituras[o.id] = ("sem_leitura", o.motivo, None) if l is None else (l.status, l.motivo or o.motivo, l.rx_dbm)

    _gravar(conn, onus, leituras, resumo)
    return resumo, inferir_pontos(conn, provedor, rede)


def _gravar(conn, onus, leituras, resumo) -> None:
    from sqlalchemy import text
    antes = {o.id: o for o in onus}
    ids, st, mo, rx, eventos = [], [], [], [], []
    for i, (s, m, r) in leituras.items():
        a = antes[i]
        ids.append(i); st.append(s); mo.append(m); rx.append(r)
        if s != a.status:
            eventos.append({"o": i, "de": a.status, "para": s, "m": m if s == "offline" else None,
                            "r": r if r is not None else a.rx_dbm})
    if not ids:
        return
    conn.execute(text(
        "UPDATE onus o SET status_desde = CASE WHEN o.status <> v.st THEN now() ELSE o.status_desde END, "
        "status = v.st, motivo = v.mo, rx_dbm = v.rx, "
        "ultima_leitura = CASE WHEN v.st = 'sem_leitura' THEN o.ultima_leitura ELSE now() END "
        "FROM unnest(CAST(:i AS integer[]), CAST(:s AS text[]), CAST(:m AS text[]), CAST(:r AS float8[])) "
        "AS v(id, st, mo, rx) WHERE o.id = v.id"), {"i": ids, "s": st, "m": mo, "r": rx})
    if eventos:
        conn.execute(text("INSERT INTO onu_eventos (onu_id, de, para, motivo, rx_dbm) "
                          "VALUES (:o, :de, :para, :m, :r)"), eventos)
        caiu = sum(1 for e in eventos if e["para"] == "offline")
        voltou = sum(1 for e in eventos if e["para"] == "online" and e["de"] == "offline")
        if caiu or voltou:
            resumo.append(f"ONUs: {caiu} caíram, {voltou} voltaram")
    # histórico do sinal: só quando muda SINAL_DELTA dB ou depois de SINAL_A_CADA_MIN minutos
    online = [(i, r) for i, (s, _, r) in leituras.items() if s == "online" and r is not None]
    if online:
        ultimos = {r.onu_id: r for r in conn.execute(text(
            "SELECT DISTINCT ON (onu_id) onu_id, rx_dbm, at > now() - make_interval(mins => :m) AS recente "
            "FROM onu_sinal WHERE onu_id = ANY(CAST(:i AS integer[])) ORDER BY onu_id, at DESC"),
            {"i": [i for i, _ in online], "m": SINAL_A_CADA_MIN})}
        novos = [{"o": i, "r": r} for i, r in online
                 if i not in ultimos or not ultimos[i].recente or abs(ultimos[i].rx_dbm - r) >= SINAL_DELTA]
        if novos:
            conn.execute(text("INSERT INTO onu_sinal (onu_id, rx_dbm) VALUES (:o, :r)"), novos)


def contagem_por_ponto(conn, provedor: int, rede) -> dict[str, dict]:
    """Para cada CTO/porta PON: ONUs (dela e de baixo) online, offline, sem leitura e motivos."""
    from sqlalchemy import text
    linhas = conn.execute(text(
        "SELECT d.name AS ponto, o.status, o.motivo, o.rx_dbm FROM onus o JOIN devices d ON d.id = o.device_id "
        "LEFT JOIN clientes c ON c.id = o.cliente_id "
        "WHERE o.provedor_id = :p AND coalesce(c.situacao, 'ativo') = 'ativo'"), {"p": provedor}).all()
    saida: dict[str, dict] = {}
    for r in linhas:
        for ponto in _ramo_ate_olt(rede, r.ponto):
            c = saida.setdefault(ponto, {"online": 0, "offline": 0, "sem_leitura": 0, "los": 0, "dying_gasp": 0,
                                         "rx": []})
            c[r.status] += 1
            if r.status == "offline" and r.motivo in ("los", "dying_gasp"):
                c[r.motivo] += 1
            if r.status == "online" and r.rx_dbm is not None:
                c["rx"].append(r.rx_dbm)
    return saida


def inferir_pontos(conn, provedor: int, rede) -> set[str]:
    """CTOs e portas PON que caíram segundo as ONUs, de baixo para cima.

    Um ponto só com ONUs (a CTO) cai com metade ou mais das ONUs lidas fora do ar. Um ponto com
    pontos abaixo (a porta PON) conta cada CTO como uma unidade e cada ONU ligada direto nele
    como outra, e cai com mais da metade das unidades fora: assim, uma CTO cortada numa porta de
    duas CTOs aponta a CTO, e não a porta inteira.
    """
    from sqlalchemy import text
    diretas: dict[str, dict] = {}
    for r in conn.execute(text(
            "SELECT d.name AS ponto, o.status FROM onus o JOIN devices d ON d.id = o.device_id "
            "LEFT JOIN clientes c ON c.id = o.cliente_id "
            "WHERE o.provedor_id = :p AND coalesce(c.situacao, 'ativo') = 'ativo'"), {"p": provedor}):
        c = diretas.setdefault(r.ponto, {"online": 0, "offline": 0})
        if r.status in c:
            c[r.status] += 1
    filhos: dict[str, list[str]] = {}
    for n in rede.values():
        if n.parent and n.type in ("cto", "pon"):
            filhos.setdefault(n.parent, []).append(n.name)
    caiu: dict[str, bool | None] = {}

    def avaliar(p: str) -> bool | None:
        """True: caiu; False: no ar; None: sem ONU lida abaixo (não conta como unidade)."""
        if p in caiu:
            return caiu[p]
        caiu[p] = None                                   # evita laço numa topologia com ciclo
        d = diretas.get(p, {"online": 0, "offline": 0})
        sub = [v for v in (avaliar(f) for f in filhos.get(p, [])) if v is not None]
        if not sub:
            lidas = d["online"] + d["offline"]
            v = None if lidas == 0 else (lidas >= MIN_ONUS_PONTO and d["offline"] >= FRACAO_QUEDA * lidas)
        else:
            unidades = len(sub) + d["online"] + d["offline"]
            fora = sum(sub) + d["offline"]
            v = unidades >= MIN_ONUS_PONTO and fora > unidades / 2
        caiu[p] = v
        return v

    return {p for p in rede if rede[p].type in ("cto", "pon") and avaliar(p)}


def causa_provavel(c: dict | None) -> str | None:
    """O que as ONUs de um ponto caído contam: falta de energia (dying gasp em massa) ou fibra
    (LOS em massa). None se o ponto não tem ONUs lidas fora do ar."""
    if not c or c["offline"] < MIN_ONUS_PONTO:
        return None
    lidas, off = c["online"] + c["offline"], c["offline"]
    base = f"{off} de {lidas} ONUs fora do ar"
    if c["dying_gasp"] >= 0.6 * off:
        return base + f"; dying gasp em {c['dying_gasp']}: provável falta de energia na região"
    if c["los"] >= 0.6 * off:
        return base + f"; LOS em {c['los']}: provável rompimento de fibra ou splitter"
    return base


# ---------- resumo da rede de acesso e alerta preventivo ----------
PREVENTIVO_MIN_ONUS = 3       # alerta preventivo só em pontos com pelo menos 3 ONUs no ar
PREVENTIVO_FRACAO = 0.5       # metade ou mais com sinal abaixo do "bom"...
PREVENTIVO_QUEDA_DB = 2.0     # ...ou a média caiu 2 dB ou mais em relação à semana anterior


def _media(v: list[float]) -> float | None:
    return round(sum(v) / len(v), 1) if v else None


def resumo(conn, provedor: int, rede) -> dict:
    """Totais de clientes por cor, a situação de cada porta PON/CTO e os alertas preventivos."""
    from sqlalchemy import text
    lim = limites_do_provedor(conn, provedor)
    linhas = conn.execute(text(
        "SELECT c.situacao, o.status, o.rx_dbm, d.name AS ponto, "
        "(SELECT count(*) FROM onu_eventos e WHERE e.onu_id = o.id AND e.para = 'offline' "
        " AND e.at > now() - interval '24 hours') AS quedas "
        "FROM clientes c LEFT JOIN onus o ON o.cliente_id = c.id LEFT JOIN devices d ON d.id = o.device_id "
        "WHERE c.provedor_id = :p"), {"p": provedor}).all()
    totais = {c: 0 for c in CORES}
    pontos: dict[str, dict] = {}
    for r in linhas:
        cor = classificar(r.status or "sem_leitura", r.rx_dbm, r.quedas or 0, r.situacao, lim)[0] \
            if r.ponto else "cinza"
        totais[cor] += 1
        if not r.ponto or r.situacao != "ativo":
            continue
        for p in _ramo_ate_olt(rede, r.ponto):
            c = pontos.setdefault(p, {"ponto": p, "tipo": rede[p].type, "olt": olt_de(rede, p), "total": 0,
                                      "online": 0, "offline": 0, "sem_leitura": 0, "sinal_fraco": 0, "rx": []})
            c["total"] += 1
            c[r.status] += 1
            if r.status == "online" and r.rx_dbm is not None:
                c["rx"].append(r.rx_dbm)
                if not lim.bom <= r.rx_dbm <= lim.maximo:
                    c["sinal_fraco"] += 1
    base = _linha_de_base(conn, provedor, rede)
    lista, alertas = [], []
    for c in pontos.values():
        rx = c.pop("rx")
        c["media_rx"] = _media(rx)
        c["media_rx_antes"] = base.get(c["ponto"])
        lista.append(c)
        if c["online"] < PREVENTIVO_MIN_ONUS or c["tipo"] not in ("cto", "pon"):
            continue
        queda = round(c["media_rx_antes"] - c["media_rx"], 1) if c["media_rx_antes"] is not None else None
        if c["sinal_fraco"] >= PREVENTIVO_FRACAO * c["online"]:
            alertas.append({**c, "motivo": f"{c['sinal_fraco']} de {c['online']} ONUs no ar com sinal fraco "
                                           f"(média {fmt_dbm(c['media_rx'])})", "queda_db": queda})
        elif queda is not None and queda >= PREVENTIVO_QUEDA_DB:
            alertas.append({**c, "motivo": f"o sinal médio caiu {str(queda).replace('.', ',')} dB em relação à "
                                           f"semana anterior ({fmt_dbm(c['media_rx_antes'])} → {fmt_dbm(c['media_rx'])})",
                            "queda_db": queda})
    # o alerta mais alto basta: se a porta PON inteira degradou, as CTOs dela não repetem o aviso
    nomes = {a["ponto"] for a in alertas}
    alertas = [a for a in alertas if not any(p in nomes for p in _ramo_ate_olt(rede, a["ponto"])[1:])]
    pior = lambda c: (-(c["offline"] + c["sem_leitura"] + c["sinal_fraco"]), c["ponto"])  # noqa: E731
    return {"totais": totais, "clientes": sum(totais.values()),
            "portas": sorted([c for c in lista if c["tipo"] == "pon"], key=pior),
            "ctos": sorted([c for c in lista if c["tipo"] == "cto"], key=pior),
            "olts": _por_olt(lista), "preventivos": alertas,
            "limites": {"bom": lim.bom, "minimo": lim.minimo, "maximo": lim.maximo}}


def _por_olt(lista: list[dict]) -> list[dict]:
    """Soma por OLT a partir dos pontos mais altos de cada uma (para não contar a mesma ONU duas vezes)."""
    saida: dict[str, dict] = {}
    for c in lista:
        if not c["olt"] or c["tipo"] not in ("pon", "cto"):
            continue
        saida.setdefault(c["olt"], {"olt": c["olt"], "pontos": []})["pontos"].append(c)
    resultado = []
    for olt, d in saida.items():
        pons = [c for c in d["pontos"] if c["tipo"] == "pon"]
        topo = pons if pons else [c for c in d["pontos"] if c["tipo"] == "cto"]
        resultado.append({"olt": olt, **{k: sum(c[k] for c in topo)
                                         for k in ("total", "online", "offline", "sem_leitura", "sinal_fraco")}})
    return sorted(resultado, key=lambda c: (-(c["offline"] + c["sem_leitura"] + c["sinal_fraco"]), c["olt"]))


def _linha_de_base(conn, provedor: int, rede) -> dict[str, float]:
    """Sinal médio de cada ponto na semana anterior (amostras de 1 a 7 dias atrás)."""
    from sqlalchemy import text
    linhas = conn.execute(text(
        "SELECT d.name AS ponto, avg(s.rx_dbm) AS media FROM onu_sinal s JOIN onus o ON o.id = s.onu_id "
        "JOIN devices d ON d.id = o.device_id WHERE o.provedor_id = :p "
        "AND s.at BETWEEN now() - interval '7 days' AND now() - interval '1 day' GROUP BY d.name"),
        {"p": provedor}).all()
    somas: dict[str, list[float]] = {}
    for r in linhas:
        for p in _ramo_ate_olt(rede, r.ponto):
            somas.setdefault(p, []).append(float(r.media))
    return {p: _media(v) for p, v in somas.items()}
