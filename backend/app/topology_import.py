"""Importação de topologia por CSV: leitura, validação, prévia e aplicação.

Colunas: nome, tipo, pai (obrigatórias); ip, clientes e pai_reserva (opcionais).
Uma coluna opcional ausente deixa o campo intacto; presente e vazia, limpa o campo.
Equipamentos que não estão no arquivo nunca são alterados nem apagados.
Cada importação que muda algo fica registrada (antes e depois) e pode ser desfeita.
Tudo vale dentro de um provedor: nomes, pais e IPs repetidos são conferidos só entre os dele.
"""
import csv
import io
import ipaddress
import json
import re
import uuid

from sqlalchemy import bindparam, text
from sqlalchemy.engine import Engine

from .provedores import principal

TIPOS = {"router", "pop", "olt", "pon", "cto", "switch", "radio"}
ALIASES = {"roteador": "router", "rádio": "radio", "porta pon": "pon", "porta_pon": "pon"}
OBRIGATORIAS = ("nome", "tipo", "pai")
OPCIONAIS = ("ip", "clientes", "pai_reserva")
MAX_LINHAS = 500
MAX_CARACTERES = 262144
MAX_CLIENTES = 1_000_000
NOME_VALIDO = re.compile(r"\w[\w .-]{0,99}")
VAZIO = object()  # campo opcional que não veio no arquivo


class DesfazerRecusado(Exception):
    """A importação não pode ser desfeita com segurança (a mensagem explica o motivo)."""


class ImportacaoInexistente(Exception):
    pass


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
                         + ". Use: nome, tipo, pai, ip, clientes, pai_reserva.")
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
    tem_ip, tem_clientes, tem_reserva = "ip" in cabecalho, "clientes" in cabecalho, "pai_reserva" in cabecalho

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
        reserva = VAZIO
        if tem_reserva:
            reserva = c.get("pai_reserva") or None
            if reserva is not None and reserva == nome:
                erros.append("O equipamento não pode ser o próprio pai reserva.")
            elif reserva is not None and reserva == pai:
                erros.append("O pai reserva precisa ser diferente do pai.")
            elif reserva is not None and pai is None:
                erros.append("Um equipamento sem pai (raiz) não tem pai reserva.")
        if tipo in ("cto", "pon") and ip not in (VAZIO, None):
            avisos.append("CTOs e portas PON são passivas e normalmente não têm IP.")
        if not erros:
            itens[nome] = {"name": nome, "type": tipo, "parent": pai, "ip": ip,
                           "clients": clientes, "backup": reserva, "linha": ln["linha"]}

    # 2) a árvore final (banco + arquivo)
    arvore = {n: dict(v) for n, v in existentes.items()}
    for nome, it in itens.items():
        base = dict(arvore.get(nome, {"type": None, "parent": None, "ip": None, "clients": 0, "backup": None}))
        base["type"], base["parent"] = it["type"], it["parent"]
        if it["backup"] is not VAZIO:
            base["backup"] = it["backup"]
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
        reserva = arvore[nome].get("backup")
        if reserva is not None and nome in itens:
            if reserva not in arvore:
                marcar(nome, f"O pai reserva '{reserva}' não existe no arquivo nem no sistema.")
            elif reserva == arvore[nome].get("parent"):
                marcar(nome, "O pai reserva precisa ser diferente do pai.")
            else:
                acima, visto = reserva, set()         # o reserva não pode estar abaixo do próprio equipamento
                while acima is not None and acima in arvore and acima not in visto:
                    if acima == nome:
                        marcar(nome, f"O pai reserva '{reserva}' está abaixo de {nome} (laço).")
                        break
                    visto.add(acima)
                    acima = arvore[acima].get("parent")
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

    # sem pai e sem ser a raiz: vira um órfão (aviso; não impede a importação)
    from .correlation import raiz_e_orfaos
    raiz, sem_pai = raiz_e_orfaos({n: d.get("parent") for n, d in arvore.items()},
                                  {n: d.get("type") for n, d in arvore.items()})
    for nome in set(sem_pai) & set(itens):
        por_linha[itens[nome]["linha"]]["avisos"].append(
            f"Sem pai: fica como órfão (a raiz da rede é {raiz}). Uma queda nele abriria chamado como se fosse a raiz; "
            "informe o pai se ele existir." if raiz else "Sem pai: informe o pai se ele existir.")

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
        if it["backup"] is not VAZIO and atual.get("backup") != it["backup"]:
            mud.append(f"pai reserva: {atual.get('backup') or '—'} → {it['backup'] or '—'}")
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


def carregar_existentes(conn, provedor: int | None = None) -> dict:
    linhas = conn.execute(text(
        "SELECT d.name, d.type, host(d.ip) AS ip, d.clients, p.name AS parent, r.name AS backup "
        "FROM devices d LEFT JOIN devices p ON p.id = d.parent_id LEFT JOIN devices r ON r.id = d.backup_parent_id "
        "WHERE d.provedor_id = :p"),
        {"p": provedor or principal(conn)}).all()
    return {r.name: {"type": r.type, "parent": r.parent, "ip": r.ip, "clients": r.clients, "backup": r.backup}
            for r in linhas}


def _com_reserva(estado: dict | None) -> dict | None:
    """Importações gravadas antes do pai reserva não têm a chave: vale como sem reserva."""
    return None if estado is None else {"backup": None, **estado}


def previa(engine: Engine, texto: str, provedor: int | None = None) -> dict:
    """Valida e compara com os equipamentos do provedor, sem gravar nada."""
    with engine.connect() as conn:
        relatorio, _ = analisar(texto, carregar_existentes(conn, provedor))
    return relatorio


def importar(engine: Engine, texto: str, usuario: str | None = None, provedor: int | None = None) -> dict:
    """Valida de novo e grava tudo em uma transação. Qualquer erro cancela o arquivo inteiro.

    Se algo mudou, registra o antes e o depois de cada equipamento afetado (para desfazer).
    """
    with engine.begin() as conn:
        conn.execute(text("LOCK TABLE devices IN SHARE ROW EXCLUSIVE MODE"))
        prov = provedor or principal(conn)
        antes_de_tudo = carregar_existentes(conn, prov)
        relatorio, itens = analisar(texto, antes_de_tudo)
        if not relatorio["valido"]:
            raise ImportacaoInvalida(relatorio)
        criar = {r["nome"] for r in relatorio["linhas"] if r["acao"] == "criar"}
        for it in itens:
            if it["name"] in criar:
                conn.execute(text(
                    "INSERT INTO devices (id, provedor_id, name, type, ip, clients, status, status_since) "
                    "VALUES (CAST(:id AS uuid), :p, :n, :t, CAST(:ip AS inet), :c, 'unknown', now())"),
                    {"id": str(uuid.uuid4()), "p": prov, "n": it["name"], "t": it["type"],
                     "ip": None if it["ip"] is VAZIO else it["ip"],
                     "c": 0 if it["clients"] is VAZIO else it["clients"]})
            else:
                sets, params = ["type = :t"], {"n": it["name"], "t": it["type"], "p": prov}
                if it["ip"] is not VAZIO:
                    sets.append("ip = CAST(:ip AS inet)")
                    params["ip"] = it["ip"]
                if it["clients"] is not VAZIO:
                    sets.append("clients = :c")
                    params["c"] = it["clients"]
                conn.execute(text("UPDATE devices SET " + ", ".join(sets) + " WHERE provedor_id = :p AND name = :n"),
                             params)
        for it in itens:   # os pais por último, quando todos já existem
            conn.execute(text(
                "UPDATE devices SET parent_id = (SELECT id FROM devices WHERE provedor_id = :prov AND name = :p) "
                "WHERE provedor_id = :prov AND name = :n"),
                {"p": it["parent"], "n": it["name"], "prov": prov})
            if it["backup"] is not VAZIO:
                conn.execute(text(
                    "UPDATE devices SET backup_parent_id = (SELECT id FROM devices WHERE provedor_id = :prov "
                    "AND name = :r) WHERE provedor_id = :prov AND name = :n"),
                    {"r": it["backup"], "n": it["name"], "prov": prov})
        r = relatorio["resumo"]
        importacao = None
        if itens:
            depois = carregar_existentes(conn, prov)
            mudancas = {it["name"]: {"antes": antes_de_tudo.get(it["name"]), "depois": depois[it["name"]]}
                        for it in itens}
            importacao = conn.execute(text(
                "INSERT INTO topology_imports (provedor_id, username, created, updated, changes) "
                "VALUES (:p, :u, :c, :a, CAST(:m AS jsonb)) RETURNING id"),
                {"p": prov, "u": usuario, "c": r["criar"], "a": r["atualizar"], "m": json.dumps(mudancas)}).scalar_one()
    return {"criados": r["criar"], "atualizados": r["atualizar"], "iguais": r["igual"],
            "importacao": importacao}


def _ultima_ativa(conn, provedor: int) -> int | None:
    return conn.execute(text("SELECT max(id) FROM topology_imports WHERE undone_at IS NULL AND provedor_id = :p"),
                        {"p": provedor}).scalar()


def listar_importacoes(engine: Engine, provedor: int | None = None, limite: int = 20) -> list[dict]:
    """Importações mais recentes do provedor. Só a última ainda não desfeita pode ser desfeita."""
    with engine.connect() as conn:
        prov = provedor or principal(conn)
        ultima = _ultima_ativa(conn, prov)
        linhas = conn.execute(text(
            "SELECT id, at, username, created, updated, undone_at, undone_by, changes "
            "FROM topology_imports WHERE provedor_id = :p ORDER BY id DESC LIMIT :l"), {"p": prov, "l": limite}).all()
    return [{"id": r.id, "em": r.at, "usuario": r.username, "criados": r.created,
             "atualizados": r.updated, "equipamentos": sorted(r.changes)[:50],
             "desfeita_em": r.undone_at, "desfeita_por": r.undone_by,
             "desfazivel": r.id == ultima} for r in linhas]


def _lista(nomes: list[str]) -> str:
    return ", ".join(nomes[:10]) + ("..." if len(nomes) > 10 else "")


def desfazer(engine: Engine, importacao: int, usuario: str | None = None, provedor: int | None = None) -> dict:
    """Volta a topologia ao estado de antes da importação, em uma transação.

    Recusa (DesfazerRecusado) se não for a última importação ativa, se algum equipamento
    afetado mudou depois dela, ou se um equipamento criado por ela já tem alertas ou chamados
    (apagá-lo levaria junto o histórico de incidentes).
    """
    lista_n = bindparam("n", expanding=True)
    with engine.begin() as conn:
        conn.execute(text("LOCK TABLE devices IN SHARE ROW EXCLUSIVE MODE"))
        prov = provedor or principal(conn)
        imp = conn.execute(text(
            "SELECT id, changes, undone_at FROM topology_imports WHERE id = :i AND provedor_id = :p FOR UPDATE"),
            {"i": importacao, "p": prov}).one_or_none()
        if imp is None:
            raise ImportacaoInexistente(importacao)
        if imp.undone_at is not None:
            raise DesfazerRecusado("Essa importação já foi desfeita.")
        ultima = _ultima_ativa(conn, prov)
        if imp.id != ultima:
            raise DesfazerRecusado(f"Só a importação mais recente pode ser desfeita (a #{ultima}). "
                                   "Desfaça as mais novas primeiro.")
        mudancas: dict = imp.changes
        atual = carregar_existentes(conn, prov)
        mudou = sorted(n for n, m in mudancas.items() if atual.get(n) != _com_reserva(m["depois"]))
        if mudou:
            raise DesfazerRecusado("Estes equipamentos mudaram depois da importação: "
                                   + _lista(mudou) + ". Desfazer apagaria essas mudanças.")
        criados = sorted(n for n, m in mudancas.items() if m["antes"] is None)
        restaurar = {n: m["antes"] for n, m in mudancas.items() if m["antes"] is not None}
        if criados:
            presos = conn.execute(text(
                "SELECT d.name FROM devices d WHERE d.provedor_id = :p AND d.name IN :n AND ("
                "EXISTS (SELECT 1 FROM alerts a WHERE a.device_id = d.id) OR "
                "EXISTS (SELECT 1 FROM incidents i WHERE i.root_device_id = d.id) OR "
                "EXISTS (SELECT 1 FROM onus o WHERE o.device_id = d.id)) ORDER BY d.name"
            ).bindparams(lista_n), {"n": criados, "p": prov}).scalars().all()
            if presos:
                raise DesfazerRecusado("Equipamentos criados por esta importação já têm alertas, "
                                       "chamados ou ONUs de clientes: " + _lista(presos) + ". Desfazer apagaria esse histórico.")
            # quem está pendurado num equipamento criado e não volta para outro pai ficaria órfão
            pendurados = conn.execute(text(
                "SELECT DISTINCT c.name FROM devices c JOIN devices p ON p.id = c.parent_id OR p.id = c.backup_parent_id "
                "WHERE p.provedor_id = :p AND p.name IN :n ORDER BY c.name").bindparams(lista_n),
                {"n": criados, "p": prov}).scalars().all()
            orfaos = [f for f in pendurados if f not in criados and f not in restaurar]
            if orfaos:
                raise DesfazerRecusado("Há equipamentos de fora da importação ligados aos que ela "
                                       "criou: " + _lista(orfaos) + ".")
        for nome, a in restaurar.items():
            conn.execute(text("UPDATE devices SET type = :t, ip = CAST(:ip AS inet), clients = :c "
                              "WHERE provedor_id = :p AND name = :n"),
                         {"t": a["type"], "ip": a["ip"], "c": a["clients"], "n": nome, "p": prov})
        for nome, a in restaurar.items():   # os pais depois, como na importação
            conn.execute(text("UPDATE devices SET parent_id = (SELECT id FROM devices WHERE provedor_id = :prov "
                              "AND name = :p), backup_parent_id = (SELECT id FROM devices WHERE provedor_id = :prov "
                              "AND name = :r) WHERE provedor_id = :prov AND name = :n"),
                         {"p": a["parent"], "r": a.get("backup"), "n": nome, "prov": prov})
        if criados:
            conn.execute(text("DELETE FROM devices WHERE provedor_id = :p AND name IN :n").bindparams(lista_n),
                         {"n": criados, "p": prov})
        conn.execute(text("UPDATE topology_imports SET undone_at = now(), undone_by = :u WHERE id = :i"),
                     {"u": usuario, "i": imp.id})
    return {"importacao": imp.id, "removidos": len(criados), "restaurados": len(restaurar)}