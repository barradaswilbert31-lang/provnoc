"""Importação de topologia por CSV: leitura, validação, prévia e aplicação.

Colunas: nome, tipo, pai (obrigatórias); ip, clientes (opcionais).
Uma coluna opcional ausente deixa o campo intacto; presente e vazia, limpa o campo.
Equipamentos que não estão no arquivo nunca são alterados nem apagados.
"""
import csv
import io
import ipaddress
import re
import uuid

from sqlalchemy import text
from sqlalchemy.engine import Engine

TIPOS = {"router", "pop", "olt", "cto", "switch", "radio"}
ALIASES = {"roteador": "router", "rádio": "radio"}
OBRIGATORIAS = ("nome", "tipo", "pai")
OPCIONAIS = ("ip", "clientes")
MAX_LINHAS = 500
MAX_CARACTERES = 262144
MAX_CLIENTES = 1_000_000
NOME_VALIDO = re.compile(r"\w[\w .-]{0,99}")
VAZIO = object()  # campo opcional que não veio no arquivo


class ImportacaoInvalida(Exception):
    def __init__(self, relatorio: dict):
        super().__init__("O arquivo tem erros")
        self.relatorio = relatorio


def ler_csv(texto: str) -> tuple[list[str], list[dict], list[str]]:
    """Devolve (cabeçalho, linhas, erros globais). Cada linha: {linha, campos, erros}."""
    texto = texto.lstrip("\ufeff")
    if not texto.strip():
        return [], [], ["O arquivo está vazio."]
    if len(texto) > MAX_CARACTERES:
        return [], [], [f"O arquivo passa de {MAX_CARACTERES // 1024} KB."]
    if "\x00" in texto:
        return [], [], ["O arquivo contém caracteres inválidos (não é um CSV de texto)."]
    primeira = texto.splitlines()[0]
    sep = ";" if primeira.count(";") > primeira.count(",") else ","
    erros: list[str] = []
    linhas: list[dict] = []
    try:
        leitor = csv.reader(io.StringIO(texto), delimiter=sep)
        cabecalho = [c.strip().lower() for c in next(leitor)]
        faltam = [c for c in OBRIGATORIAS if c not in cabecalho]
        extras = [c for c in cabecalho if c not in OBRIGATORIAS + OPCIONAIS]
        if faltam:
            erros.append("Faltam as colunas: " + ", ".join(faltam) + ".")
        if extras:
            erros.append("Colunas desconhecidas: " + ", ".join(extras)
                         + ". Use: nome, tipo, pai, ip, clientes.")
        if len(set(cabecalho)) != len(cabecalho):
            erros.append("Há colunas repetidas no cabeçalho.")
        if erros:
            return cabecalho, [], erros
        for n, valores in enumerate(leitor, start=2):
            if not any(v.strip() for v in valores):
                continue
            if len(linhas) >= MAX_LINHAS:
                erros.append(f"O arquivo tem mais de {MAX_LINHAS} linhas de dados.")
                break
            item = {"linha": n, "campos": {}, "erros": []}
            if len(valores) != len(cabecalho):
                item["erros"].append(
                    f"A linha tem {len(valores)} campos; o cabeçalho tem {len(cabecalho)}.")
            else:
                item["campos"] = {c: v.strip() for c, v in zip(cabecalho, valores)}
            linhas.append(item)
    except csv.Error as e:
        erros.append(f"CSV malformado: {e}")
        return [], [], erros
    except StopIteration:
        return [], [], ["O arquivo está vazio."]
    if not linhas and not erros:
        erros.append("O arquivo não tem nenhuma linha de dados.")
    return cabecalho, linhas, erros


def _ciclo(arvore: dict, inicio: str) -> list[str] | None:
    caminho, atual, visto = [inicio], arvore.get(inicio, {}).get("parent"), {inicio}
    while atual is not None:
        caminho.append(atual)
        if atual == inicio:
            return caminho
        if atual in visto or atual not in arvore:
            return None
        visto.add(atual)
        atual = arvore[atual].get("parent")
    return None


def analisar(texto: str, existentes: dict) -> tuple[dict, list[dict]]:
    """existentes: nome -> {type, parent, ip, clients}. Devolve (relatório, itens a aplicar)."""
    cabecalho, linhas, globais = ler_csv(texto)
    itens: dict[str, dict] = {}     # nome -> dados normalizados
    por_linha: dict[int, dict] = {}
    vistos: dict[str, int] = {}
    tem_ip, tem_clientes = "ip" in cabecalho, "clientes" in cabecalho

    # 1) campo a campo
    for ln in linhas:
        erros, avisos = ln["erros"], []
        c = ln["campos"]
        rel = {"linha": ln["linha"], "nome": c.get("nome", ""), "acao": "erro",
               "mudancas": [], "erros": erros, "avisos": avisos}
        por_linha[ln["linha"]] = rel
        if not c:
            continue
        nome = c["nome"]
        if not NOME_VALIDO.fullmatch(nome):
            erros.append("Nome inválido: use letras, números, espaço, ponto, hífen e sublinhado (até 100).")
        elif nome.casefold() in vistos:
            erros.append(f"Nome repetido (também na linha {vistos[nome.casefold()]}).")
        else:
            vistos[nome.casefold()] = ln["linha"]
        tipo = ALIASES.get(c["tipo"].lower(), c["tipo"].lower())
        if tipo not in TIPOS:
            erros.append("Tipo inválido: use " + ", ".join(sorted(TIPOS)) + ".")
        pai = c["pai"] or None
        if pai is not None and pai == nome:
            erros.append("O equipamento não pode ser pai de si mesmo.")
        ip = VAZIO
        if tem_ip:
            ip = None
            if c.get("ip"):
                try:
                    a = ipaddress.ip_address(c["ip"])
                    if a.version != 4 or a.is_unspecified or a.is_multicast:
                        raise ValueError
                    ip = str(a)
                except ValueError:
                    erros.append("IP inválido: use um endereço IPv4 de equipamento.")
        clientes = VAZIO
        if tem_clientes:
            clientes = 0
            if c.get("clientes"):
                if not c["clientes"].isdigit() or int(c["clientes"]) > MAX_CLIENTES:
                    erros.append(f"Clientes inválido: use um inteiro de 0 a {MAX_CLIENTES}.")
                else:
                    clientes = int(c["clientes"])
        if tipo == "cto" and ip not in (VAZIO, None):
            avisos.append("CTOs são passivas e normalmente não têm IP.")
        if not erros:
            itens[nome] = {"name": nome, "type": tipo, "parent": pai, "ip": ip,
                           "clients": clientes, "linha": ln["linha"]}

    # 2) a árvore final (banco + arquivo)
    arvore = {n: dict(v) for n, v in existentes.items()}
    for nome, it in itens.items():
        base = dict(arvore.get(nome, {"type": None, "parent": None, "ip": None, "clients": 0}))
        base["type"], base["parent"] = it["type"], it["parent"]
        if it["ip"] is not VAZIO:
            base["ip"] = it["ip"]
        if it["clients"] is not VAZIO:
            base["clients"] = it["clients"]
        arvore[nome] = base

    def marcar(nome, msg):
        it = itens.get(nome)
        if it:
            por_linha[it["linha"]]["erros"].append(msg)

    for nome, it in itens.items():
        if it["parent"] is not None and it["parent"] not in arvore:
            marcar(nome, f"O pai '{it['parent']}' não existe no arquivo nem no sistema.")
    ja_ciclo: set[str] = set()
    for nome in list(itens):
        cam = _ciclo(arvore, nome)
        if cam and nome not in ja_ciclo:
            ja_ciclo.update(cam)
            marcar(nome, "Ciclo na hierarquia: " + " → ".join(cam) + ".")
    filhos: dict[str, list[str]] = {}
    for nome, dados in arvore.items():
        if dados.get("parent"):
            filhos.setdefault(dados["parent"], []).append(nome)
    for nome, dados in arvore.items():
        if dados.get("clients", 0) > 0 and nome in filhos:
            if nome in itens:
                marcar(nome, "Clientes só podem ficar em equipamentos sem filhos.")
            else:
                for f in filhos[nome]:
                    marcar(f, f"O pai '{nome}' tem clientes cadastrados; clientes só ficam nas folhas.")
    por_ip: dict[str, list[str]] = {}
    for nome, dados in arvore.items():
        if dados.get("ip"):
            por_ip.setdefault(dados["ip"], []).append(nome)
    for ip, nomes in por_ip.items():
        if len(nomes) > 1:
            for nome in nomes:
                marcar(nome, f"IP {ip} repetido em: " + ", ".join(n for n in nomes if n != nome) + ".")

    # 3) ações
    for nome, it in itens.items():
        rel = por_linha[it["linha"]]
        if rel["erros"]:
            continue
        atual = existentes.get(nome)
        if atual is None:
            rel["acao"] = "criar"
            continue
        mud = []
        if atual["type"] != it["type"]:
            mud.append(f"tipo: {atual['type']} → {it['type']}")
        if atual["parent"] != it["parent"]:
            mud.append(f"pai: {atual['parent'] or '—'} → {it['parent'] or '—'}")
        if it["ip"] is not VAZIO and atual["ip"] != it["ip"]:
            mud.append(f"ip: {atual['ip'] or '—'} → {it['ip'] or '—'}")
        if it["clients"] is not VAZIO and atual["clients"] != it["clients"]:
            mud.append(f"clientes: {atual['clients']} → {it['clients']}")
        rel["mudancas"] = mud
        rel["acao"] = "atualizar" if mud else "igual"

    relatorios = [por_linha[ln["linha"]] for ln in linhas]
    resumo = {"criar": 0, "atualizar": 0, "igual": 0, "erro": 0}
    for r in relatorios:
        resumo[r["acao"]] += 1
    valido = bool(relatorios) and not globais and resumo["erro"] == 0
    relatorio = {"colunas": cabecalho, "linhas": relatorios, "erros_globais": globais,
                 "resumo": resumo, "valido": valido}
    aplicaveis = [it for nome, it in itens.items() if por_linha[it["linha"]]["acao"] in ("criar", "atualizar")]
    return relatorio, aplicaveis if valido else []


def carregar_existentes(conn) -> dict:
    linhas = conn.execute(text(
        "SELECT d.name, d.type, host(d.ip) AS ip, d.clients, p.name AS parent "
        "FROM devices d LEFT JOIN devices p ON p.id = d.parent_id")).all()
    return {r.name: {"type": r.type, "parent": r.parent, "ip": r.ip, "clients": r.clients}
            for r in linhas}


def previa(engine: Engine, texto: str) -> dict:
    """Valida e compara com o banco, sem gravar nada."""
    with engine.connect() as conn:
        relatorio, _ = analisar(texto, carregar_existentes(conn))
    return relatorio


def importar(engine: Engine, texto: str) -> dict:
    """Valida de novo e grava tudo em uma transação. Qualquer erro cancela o arquivo inteiro."""
    with engine.begin() as conn:
        conn.execute(text("LOCK TABLE devices IN SHARE ROW EXCLUSIVE MODE"))
        relatorio, itens = analisar(texto, carregar_existentes(conn))
        if not relatorio["valido"]:
            raise ImportacaoInvalida(relatorio)
        criar = {r["nome"] for r in relatorio["linhas"] if r["acao"] == "criar"}
        for it in itens:
            if it["name"] in criar:
                conn.execute(text(
                    "INSERT INTO devices (id, name, type, ip, clients, status, status_since) "
                    "VALUES (CAST(:id AS uuid), :n, :t, CAST(:ip AS inet), :c, 'unknown', now())"),
                    {"id": str(uuid.uuid4()), "n": it["name"], "t": it["type"],
                     "ip": None if it["ip"] is VAZIO else it["ip"],
                     "c": 0 if it["clients"] is VAZIO else it["clients"]})
            else:
                sets, params = ["type = :t"], {"n": it["name"], "t": it["type"]}
                if it["ip"] is not VAZIO:
                    sets.append("ip = CAST(:ip AS inet)")
                    params["ip"] = it["ip"]
                if it["clients"] is not VAZIO:
                    sets.append("clients = :c")
                    params["c"] = it["clients"]
                conn.execute(text("UPDATE devices SET " + ", ".join(sets) + " WHERE name = :n"), params)
        for it in itens:   # os pais por último, quando todos já existem
            conn.execute(text(
                "UPDATE devices SET parent_id = (SELECT id FROM devices WHERE name = :p) WHERE name = :n"),
                {"p": it["parent"], "n": it["name"]})
    r = relatorio["resumo"]
    return {"criados": r["criar"], "atualizados": r["atualizar"], "iguais": r["igual"]}