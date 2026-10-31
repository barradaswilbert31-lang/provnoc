"""Descoberta de topologia por LLDP (IEEE 802.1AB, LLDP-MIB), lida por SNMP.

Cada equipamento conta, pelo LLDP, quem está ligado em cada porta. A plataforma junta o que
todos contaram, monta o grafo de ligações e, a partir da raiz (o roteador de borda), sugere
o pai de cada equipamento: o vizinho mais perto da raiz. A sugestão vira um CSV que passa
pela mesma análise da importação (prévia, tudo ou nada, auditoria e desfazer).

Caminho redundante (anel, dois uplinks): o pai é o vizinho mais perto da raiz e o outro vizinho
no mesmo nível vira o pai reserva, para a correlação não acusar quem continua no ar pelo outro lado.

Confiança de cada ligação (documento técnico, seção 6.7): "alta" quando os dois lados se
enxergam; "média" quando só um lado contou. CTOs são passivas e não falam LLDP: continuam
com o pai que já têm.
"""
import csv
import io
from collections import deque

from . import snmp   # só biblioteca padrão: o agente coletor usa ler_vizinhos sem ter o banco

LLDP = "1.0.8802.1.1.2.1"
LOC_PORTA = LLDP + ".3.7.1.3"           # lldpLocPortId.<porta local>
LOC_DESC = LLDP + ".3.7.1.4"            # lldpLocPortDesc: no RouterOS o PortId local é o MAC e o nome fica aqui
REM_PORTA = LLDP + ".4.1.1.7"           # lldpRemPortId.<timeMark>.<porta local>.<índice>
REM_DESC = LLDP + ".4.1.1.8"            # lldpRemPortDesc (quando o vizinho manda)
REM_NOME = LLDP + ".4.1.1.9"            # lldpRemSysName.<timeMark>.<porta local>.<índice>
REM_END = LLDP + ".4.2.1.3"             # lldpRemManAddrIfSubtype.<tm>.<porta>.<índice>.<tipo>.<tam>.<endereço>
MAX_VIZINHOS = 200


def _sufixo(oid: str, base: str) -> tuple[int, ...]:
    return tuple(int(x) for x in oid[len(base) + 1:].split("."))


def ler_vizinhos(ip: str, credencial, porta: int = 161, timeout: float = 1.0) -> list[dict]:
    """Vizinhos LLDP de um equipamento: [{porta_local, vizinho, porta_vizinho, ip_vizinho}]."""
    portas_locais = {_sufixo(o, LOC_PORTA)[0]: str(v) for o, v in snmp.walk(ip, LOC_PORTA, credencial, porta, timeout)
                     if v is not None}
    # a descrição ("ether2") é mais útil que um PortId em forma de MAC; o simulador e outros
    # fabricantes já mandam o nome no PortId e podem não ter a descrição
    portas_locais.update({_sufixo(o, LOC_DESC)[0]: str(v) for o, v in snmp.walk(ip, LOC_DESC, credencial, porta, timeout)
                          if v})
    nomes = {_sufixo(o, REM_NOME)[:3]: str(v) for o, v in snmp.walk(ip, REM_NOME, credencial, porta, timeout)
             if v}
    portas = {_sufixo(o, REM_PORTA)[:3]: str(v) for o, v in snmp.walk(ip, REM_PORTA, credencial, porta, timeout)
              if v is not None}
    portas.update({_sufixo(o, REM_DESC)[:3]: str(v) for o, v in snmp.walk(ip, REM_DESC, credencial, porta, timeout)
                   if v})
    enderecos: dict[tuple, str] = {}
    for o, _ in snmp.walk(ip, REM_END, credencial, porta, timeout):
        s = _sufixo(o, REM_END)
        if len(s) == 9 and s[3] == 1 and s[4] == 4:          # IPv4: tipo 1, 4 bytes
            enderecos.setdefault(s[:3], ".".join(str(x) for x in s[5:9]))
    saida = []
    for chave in sorted(nomes)[:MAX_VIZINHOS]:
        saida.append({"porta_local": portas_locais.get(chave[1], str(chave[1])), "vizinho": nomes[chave][:100],
                      "porta_vizinho": portas.get(chave, "")[:64] or None, "ip_vizinho": enderecos.get(chave)})
    return saida


# ---------------- sugestão de hierarquia ----------------
class SugestaoInvalida(ValueError):
    pass


def sugerir(vizinhos: dict[str, list[dict]], existentes: dict, raiz: str | None = None) -> dict:
    """vizinhos: nome do equipamento -> o que ele contou. existentes: nome -> {type, parent, ip, clients}.

    Devolve {raiz, conteudo (CSV nome,tipo,pai), ligacoes, desconhecidos, fora_do_alcance, alternativas}.
    """
    por_nome = {n.casefold(): n for n in existentes}
    por_ip = {d["ip"]: n for n, d in existentes.items() if d.get("ip")}

    def conhecido(v: dict) -> str | None:
        return (existentes.get(v["vizinho"]) and v["vizinho"]) or por_nome.get(v["vizinho"].casefold()) \
            or por_ip.get(v.get("ip_vizinho") or "")

    contou: dict[tuple[str, str], list[str]] = {}         # (quem contou, quem ele viu) -> portas
    desconhecidos = []
    for nome, lista in vizinhos.items():
        if nome not in existentes:
            continue
        for v in lista:
            outro = conhecido(v)
            if outro is None:
                desconhecidos.append({"visto_por": nome, "vizinho": v["vizinho"], "porta_local": v["porta_local"],
                                      "ip_vizinho": v.get("ip_vizinho")})
            elif outro != nome:
                contou.setdefault((nome, outro), []).append(v["porta_local"])

    adj: dict[str, set[str]] = {}
    ligacoes = []
    for a, b in sorted({tuple(sorted(par)) for par in contou}):
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
        dois_lados = (a, b) in contou and (b, a) in contou
        ligacoes.append({"a": a, "b": b, "confianca": "alta" if dois_lados else "média",
                         "portas": sorted(set(contou.get((a, b), []) + contou.get((b, a), [])))})

    if raiz is None:
        candidatas = sorted(n for n in adj if existentes[n].get("parent") is None)
        roteadores = [n for n in candidatas if existentes[n].get("type") == "router"]
        if len(candidatas) > 1 and len(roteadores) == 1:
            candidatas = roteadores        # vários sem pai, mas um só roteador: ele é a borda
        if len(candidatas) != 1:
            raise SugestaoInvalida("Informe a raiz (o roteador de borda): "
                                   + ("nenhum equipamento sem pai aparece no LLDP" if not candidatas
                                      else "há mais de uma candidata: " + ", ".join(candidatas)))
        raiz = candidatas[0]
    if raiz not in existentes:
        raise SugestaoInvalida(f"A raiz '{raiz}' não existe no sistema")
    if raiz not in adj:
        raise SugestaoInvalida(f"A raiz '{raiz}' não aparece em nenhuma ligação LLDP")

    # busca em largura a partir da raiz: o pai é o vizinho um passo mais perto dela
    pai, nivel, fila = {raiz: None}, {raiz: 0}, deque([raiz])
    while fila:
        atual = fila.popleft()
        for viz in sorted(adj.get(atual, ())):
            if viz not in nivel:
                nivel[viz], pai[viz] = nivel[atual] + 1, atual
                fila.append(viz)
    # caminho redundante: mais de um vizinho no nível de cima (anel ou dois uplinks)
    alternativas = []
    for n in sorted(pai):
        acima = sorted(v for v in adj.get(n, ()) if nivel.get(v) == nivel[n] - 1)
        if len(acima) > 1:
            alternativas.append({"equipamento": n, "escolhido": pai[n], "outros": [v for v in acima if v != pai[n]]})

    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    reserva = {a["equipamento"]: a["outros"][0] for a in alternativas}
    w.writerow(["nome", "tipo", "pai", "pai_reserva"])
    for n in sorted(pai, key=lambda x: (nivel[x], x)):
        w.writerow([n, existentes[n]["type"], pai[n] or "", reserva.get(n, "")])
    fora = sorted(n for n, d in existentes.items() if d.get("ip") and n not in pai)
    return {"raiz": raiz, "conteudo": buf.getvalue(), "ligacoes": ligacoes, "desconhecidos": desconhecidos,
            "fora_do_alcance": fora, "alternativas": alternativas}


# ---------------- armazenamento (o que os coletores leram) ----------------
def gravar(engine, provedor: int | None, leituras: dict[str, list[dict]], origem: str) -> tuple[int, list[str]]:
    """Substitui os vizinhos dos equipamentos lidos. Devolve (equipamentos gravados, nomes ignorados)."""
    from sqlalchemy import text

    from .provedores import principal
    gravados, ignorados = 0, []
    with engine.begin() as conn:
        prov = provedor or principal(conn)
        ids = {r.name: r.id for r in conn.execute(text(
            "SELECT id, name FROM devices WHERE provedor_id = :p AND ip IS NOT NULL"), {"p": prov})}
        for nome, lista in leituras.items():
            if nome not in ids:
                ignorados.append(nome)
                continue
            conn.execute(text("DELETE FROM lldp_vizinhos WHERE device_id = :d"), {"d": ids[nome]})
            for v in lista[:MAX_VIZINHOS]:
                conn.execute(text(
                    "INSERT INTO lldp_vizinhos (provedor_id, device_id, porta_local, vizinho, porta_vizinho, "
                    "ip_vizinho, origem) VALUES (:p, :d, :pl, :v, :pv, CAST(:ip AS inet), :o)"),
                    {"p": prov, "d": ids[nome], "pl": str(v["porta_local"])[:64], "v": str(v["vizinho"])[:100],
                     "pv": (str(v["porta_vizinho"])[:64] if v.get("porta_vizinho") else None),
                     "ip": v.get("ip_vizinho"), "o": origem[:40]})
            if not lista:   # nenhum vizinho também é informação: grava um marcador vazio
                conn.execute(text(
                    "INSERT INTO lldp_vizinhos (provedor_id, device_id, porta_local, vizinho, origem) "
                    "VALUES (:p, :d, '', '', :o)"), {"p": prov, "d": ids[nome], "o": origem[:40]})
            gravados += 1
    return gravados, ignorados


def carregar(engine, provedor: int | None) -> tuple[dict[str, list[dict]], dict]:
    """O que está guardado para o provedor: (nome -> vizinhos, resumo)."""
    from sqlalchemy import text

    from .provedores import principal
    with engine.connect() as conn:
        prov = provedor or principal(conn)
        linhas = conn.execute(text(
            "SELECT d.name, l.porta_local, l.vizinho, l.porta_vizinho, host(l.ip_vizinho) AS ip, l.coletado_em, "
            "l.origem FROM lldp_vizinhos l JOIN devices d ON d.id = l.device_id WHERE l.provedor_id = :p "
            "ORDER BY d.name, l.id"), {"p": prov}).all()
    leituras: dict[str, list[dict]] = {}
    for r in linhas:
        lista = leituras.setdefault(r.name, [])
        if r.vizinho:
            lista.append({"porta_local": r.porta_local, "vizinho": r.vizinho, "porta_vizinho": r.porta_vizinho,
                          "ip_vizinho": r.ip})
    resumo = {"equipamentos": len(leituras), "ligacoes_lidas": sum(len(v) for v in leituras.values()),
              "coletado_em": max((r.coletado_em for r in linhas), default=None),
              "origens": sorted({r.origem for r in linhas})}
    return leituras, resumo
