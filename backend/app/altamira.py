"""Rede fictícia de Altamira (PA): lê os arquivos do contrato (docs/contratos.md), valida e carrega.

Os arquivos ficam numa pasta (dados/altamira/<conjunto>/), um por tipo, cada um uma lista de
objetos JSON: nucleo, pops, olts, portas_pon, ctos, clientes e onus. Tudo vira os mesmos
equipamentos, ONUs e clientes que o resto do ProvNOC já usa (topologia, correlação, chamados,
mapa), num provedor separado e marcado como fictício.

A validação é a "porta de entrada" das frentes do grupo: python -m app.cli altamira-validar
<pasta> diz linha a linha o que está fora do contrato, sem tocar no banco.
"""
import ipaddress
import json
import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import text

from .adaptadores import ADAPTADORES
from sqlalchemy.engine import Engine

SLUG = "altamira-lab"
NOME = "Altamira (rede fictícia de laboratório)"
USUARIOS = [("gestor.altamira", "Gestor de Altamira (fictício)", "gestor"),
            ("noc.altamira", "NOC de Altamira (fictício)", "noc"),
            ("tecnico.altamira", "Técnico de Altamira (fictício)", "tecnico")]
ARQUIVOS = ("nucleo", "pops", "olts", "portas_pon", "ctos", "clientes", "onus")

# plano de IPs do contrato
REDE_GERENCIA = ipaddress.ip_network("10.255.0.0/24")      # LAN do NOC: coletor .10, gateway .1
REDE_LOOPBACKS = ipaddress.ip_network("10.0.0.0/24")       # loopback /32 de cada roteador (endereço monitorado)
REDE_OLTS = ipaddress.ip_network("172.30.0.0/16")          # OLTs simuladas: uma /24 atrás de cada POP

NOME_NUCLEO = re.compile(r"(BORDA|CONC)-\d{2}")
NOME_POP = re.compile(r"POP-[A-Z0-9]{2,20}")
SIGLA = re.compile(r"[A-Z]{3}")
NOME_OLT = re.compile(r"OLT-([A-Z]{3})-\d{2}")
NOME_CTO = re.compile(r"CTO-([A-Z]{3})-\d{4}")
SERIE = re.compile(r"[A-Z0-9]{8,16}")
CODIGO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,39}")
SITUACOES = ("ativo", "suspenso", "cancelado")
MAX_CTOS_POR_PON = 8        # divisão 1:8 na porta PON
LAT = (-3.40, -3.05)        # caixa de Altamira (folgada): coordenadas fora disso são erro de digitação
LON = (-52.40, -52.05)


class ContratoInvalido(ValueError):
    def __init__(self, erros: list[str]):
        self.erros = erros
        super().__init__(f"{len(erros)} erro(s) no contrato: " + "; ".join(erros[:5]))


@dataclass
class Rede:
    nucleo: list[dict] = field(default_factory=list)
    pops: list[dict] = field(default_factory=list)
    olts: list[dict] = field(default_factory=list)
    portas_pon: list[dict] = field(default_factory=list)
    ctos: list[dict] = field(default_factory=list)
    clientes: list[dict] = field(default_factory=list)
    onus: list[dict] = field(default_factory=list)


def nome_pon(olt_nome: str, slot: int, porta: int) -> str:
    """O nome da porta PON na topologia: OLT-CEN-01-P1-03 (slot 1, porta 3)."""
    return f"{olt_nome}-P{slot}-{porta:02d}"


def ler(pasta: str | Path) -> Rede:
    pasta = Path(pasta)
    r = Rede()
    erros = []
    for nome in ARQUIVOS:
        arq = pasta / f"{nome}.json"
        if not arq.exists():
            erros.append(f"{arq.name}: arquivo ausente")
            continue
        try:
            dados = json.loads(arq.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            erros.append(f"{arq.name}: JSON inválido ({e})")
            continue
        if not isinstance(dados, list) or not all(isinstance(x, dict) for x in dados):
            erros.append(f"{arq.name}: precisa ser uma lista de objetos")
            continue
        setattr(r, nome, dados)
    if erros:
        raise ContratoInvalido(erros)
    return r


def validar(r: Rede) -> list[str]:
    """Todos os erros do conjunto (lista vazia: pode carregar)."""
    erros: list[str] = []

    def erro(arq, i, msg):
        erros.append(f"{arq}[{i}]: {msg}")

    def campos(arq, i, o, obrig, tipos):
        falta = [c for c in obrig if c not in o]
        if falta:
            erro(arq, i, "faltam os campos " + ", ".join(falta))
            return False
        for c, t in tipos.items():
            if c in o and o[c] is not None and not isinstance(o[c], t):
                erro(arq, i, f"{c} com tipo errado")
                return False
        return True

    def coord(arq, i, o):
        lat, lon = o.get("lat"), o.get("lon")
        if lat is None and lon is None:
            return
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)) \
                or not (LAT[0] <= lat <= LAT[1] and LON[0] <= lon <= LON[1]):
            erro(arq, i, "lat e lon precisam estar dentro de Altamira (lat −3,40 a −3,05; lon −52,40 a −52,05)")

    def ip_em(arq, i, o, rede, oque):
        try:
            ip = ipaddress.ip_address(o.get("ip_gerencia", ""))
        except ValueError:
            erro(arq, i, f"ip_gerencia inválido ({o.get('ip_gerencia')!r})")
            return None
        if ip not in rede:
            erro(arq, i, f"ip_gerencia de {oque} precisa estar em {rede}")
        return str(ip)

    def unicos(arq, lista, chave):
        vistos: dict = {}
        for i, o in enumerate(lista):
            v = o.get(chave)
            if v in vistos:
                erro(arq, i, f"{chave} repetido ({v!r}, também em [{vistos[v]}])")
            else:
                vistos[v] = i
        return vistos

    nomes: dict[str, str] = {}
    ips: dict[str, str] = {}

    def nome_unico(arq, i, n):
        if n in nomes:
            erro(arq, i, f"nome {n} já usado em {nomes[n]}")
        nomes[n] = f"{arq}[{i}]"

    def ip_unico(arq, i, ip):
        if ip and ip in ips:
            erro(arq, i, f"ip_gerencia {ip} já usado em {ips[ip]}")
        elif ip:
            ips[ip] = f"{arq}[{i}]"

    # núcleo (bordas e concentradores)
    nucleo = {}
    for i, o in enumerate(r.nucleo):
        if not campos("nucleo", i, o, ("id", "nome", "ip_gerencia"), {"id": int, "nome": str}):
            continue
        if not NOME_NUCLEO.fullmatch(o["nome"]):
            erro("nucleo", i, "nome fora do padrão BORDA-01 ou CONC-01")
        nome_unico("nucleo", i, o["nome"])
        ip_unico("nucleo", i, ip_em("nucleo", i, o, REDE_LOOPBACKS, "roteador (loopback)"))
        coord("nucleo", i, o)
        nucleo[o["id"]] = o
    unicos("nucleo", r.nucleo, "id")
    for i, o in enumerate(r.nucleo):
        if o.get("pai") is not None and o["pai"] not in nucleo:
            erro("nucleo", i, f"pai {o['pai']} não existe no núcleo")
    if not any(o.get("pai") is None for o in r.nucleo):
        erros.append("nucleo: precisa de um roteador raiz (pai nulo), normalmente o BORDA-01")
    ligados, mudou = {i for i, o in nucleo.items() if o.get("pai") is None}, True
    while mudou:
        novos = {i for i, o in nucleo.items() if i not in ligados and o.get("pai") in ligados}
        ligados |= novos
        mudou = bool(novos)
    soltos = sorted(o["nome"] for i, o in nucleo.items() if i not in ligados)
    if soltos:
        erros.append("nucleo: ciclo ou pai inexistente, sem caminho até a raiz: " + ", ".join(soltos))

    pops = {}
    siglas: dict[str, int] = {}
    for i, o in enumerate(r.pops):
        if not campos("pops", i, o, ("id", "nome", "sigla", "regiao", "bairros", "ip_gerencia", "pai"),
                      {"id": int, "nome": str, "sigla": str, "regiao": str, "bairros": list}):
            continue
        if not NOME_POP.fullmatch(o["nome"]):
            erro("pops", i, "nome fora do padrão POP-CENTRO (maiúsculas, sem acento)")
        if not SIGLA.fullmatch(o["sigla"]):
            erro("pops", i, "sigla precisa ter 3 letras maiúsculas (ex.: CEN)")
        elif o["sigla"] in siglas:
            erro("pops", i, f"sigla {o['sigla']} já usada pelo POP id {siglas[o['sigla']]}")
        siglas.setdefault(o["sigla"], o["id"])
        if o["pai"] not in nucleo:
            erro("pops", i, f"pai {o['pai']} precisa ser um roteador do núcleo")
        nome_unico("pops", i, o["nome"])
        ip_unico("pops", i, ip_em("pops", i, o, REDE_LOOPBACKS, "POP (loopback)"))
        coord("pops", i, o)
        pops[o["id"]] = o
    unicos("pops", r.pops, "id")
    for i, o in enumerate(r.pops):
        res = o.get("pai_reserva")
        if res is not None and res not in pops:
            erro("pops", i, f"pai_reserva {res} precisa ser outro POP")
        if res is not None and res == o.get("id"):
            erro("pops", i, "um POP não pode ser o próprio pai reserva")

    olts = {}
    for i, o in enumerate(r.olts):
        if not campos("olts", i, o, ("id", "pop_id", "nome", "ip_gerencia", "portas_pon"),
                      {"id": int, "pop_id": int, "nome": str, "portas_pon": int}):
            continue
        pop = pops.get(o["pop_id"])
        if pop is None:
            erro("olts", i, f"pop_id {o['pop_id']} não existe")
        m = NOME_OLT.fullmatch(o["nome"])
        if not m:
            erro("olts", i, "nome fora do padrão OLT-CEN-01")
        elif pop and m.group(1) != pop.get("sigla"):
            erro("olts", i, f"a sigla do nome ({m.group(1)}) precisa ser a do POP ({pop.get('sigla')})")
        if not 1 <= o["portas_pon"] <= 64:
            erro("olts", i, "portas_pon entre 1 e 64")
        nome_unico("olts", i, o["nome"])
        ip_unico("olts", i, ip_em("olts", i, o, REDE_OLTS, "OLT simulada"))
        coord("olts", i, o)
        olts[o["id"]] = o
    unicos("olts", r.olts, "id")

    pons = {}
    por_olt: dict[int, set] = {}
    for i, o in enumerate(r.portas_pon):
        if not campos("portas_pon", i, o, ("id", "olt_id", "slot", "porta"),
                      {"id": int, "olt_id": int, "slot": int, "porta": int}):
            continue
        olt = olts.get(o["olt_id"])
        if olt is None:
            erro("portas_pon", i, f"olt_id {o['olt_id']} não existe")
            continue
        if not (1 <= o["slot"] <= 16 and 1 <= o["porta"] <= 64):
            erro("portas_pon", i, "slot de 1 a 16 e porta de 1 a 64")
        chave = (o["slot"], o["porta"])
        if chave in por_olt.setdefault(o["olt_id"], set()):
            erro("portas_pon", i, f"slot/porta {o['slot']}/{o['porta']} repetido na OLT {olt['nome']}")
        por_olt[o["olt_id"]].add(chave)
        pons[o["id"]] = o
    unicos("portas_pon", r.portas_pon, "id")
    for oid, conj in por_olt.items():
        if oid in olts and len(conj) > olts[oid]["portas_pon"]:
            erros.append(f"olts: {olts[oid]['nome']} tem {len(conj)} portas PON, mais que portas_pon={olts[oid]['portas_pon']}")

    ctos = {}
    por_pon: dict[int, int] = {}
    for i, o in enumerate(r.ctos):
        if not campos("ctos", i, o, ("id", "porta_pon_id", "nome", "capacidade", "bairro"),
                      {"id": int, "porta_pon_id": int, "nome": str, "capacidade": int, "bairro": str}):
            continue
        pon = pons.get(o["porta_pon_id"])
        if pon is None:
            erro("ctos", i, f"porta_pon_id {o['porta_pon_id']} não existe")
            continue
        m = NOME_CTO.fullmatch(o["nome"])
        sigla = pops.get(olts[pon["olt_id"]]["pop_id"], {}).get("sigla")
        if not m:
            erro("ctos", i, "nome fora do padrão CTO-CEN-0001")
        elif m.group(1) != sigla:
            erro("ctos", i, f"a sigla do nome ({m.group(1)}) precisa ser a do POP ({sigla})")
        if not 1 <= o["capacidade"] <= 64:
            erro("ctos", i, "capacidade de 1 a 64 portas (o padrão é 8)")
        por_pon[o["porta_pon_id"]] = por_pon.get(o["porta_pon_id"], 0) + 1
        nome_unico("ctos", i, o["nome"])
        coord("ctos", i, o)
        ctos[o["id"]] = o
    unicos("ctos", r.ctos, "id")
    for pid, n in por_pon.items():
        if n > MAX_CTOS_POR_PON:
            erros.append(f"portas_pon: a porta id {pid} tem {n} CTOs (máximo {MAX_CTOS_POR_PON}, divisão 1:8)")

    clientes = {}
    for i, o in enumerate(r.clientes):
        if not campos("clientes", i, o, ("id", "codigo", "situacao"), {"id": int, "codigo": str, "situacao": str}):
            continue
        if not CODIGO.fullmatch(o["codigo"]):
            erro("clientes", i, "codigo inválido (letras, números, ponto, barra, hífen; até 40)")
        if o["situacao"] not in SITUACOES:
            erro("clientes", i, "situacao: ativo, suspenso ou cancelado")
        proibidos = sorted({"nome", "cpf", "cnpj", "documento", "telefone", "email", "endereco", "lat", "lon"} & set(o))
        if proibidos:
            erro("clientes", i, "campos pessoais fora do contrato (LGPD): " + ", ".join(proibidos))
        clientes[o["id"]] = o
    unicos("clientes", r.clientes, "id")
    unicos("clientes", r.clientes, "codigo")

    portas_usadas: dict[tuple, int] = {}
    cliente_usado: dict[int, int] = {}
    for i, o in enumerate(r.onus):
        if not campos("onus", i, o, ("id", "cto_id", "porta_cto", "numero_serie", "cliente_id"),
                      {"id": int, "cto_id": int, "porta_cto": int, "numero_serie": str}):
            continue
        cto = ctos.get(o["cto_id"])
        if cto is None:
            erro("onus", i, f"cto_id {o['cto_id']} não existe")
            continue
        if not 1 <= o["porta_cto"] <= cto["capacidade"]:
            erro("onus", i, f"porta_cto {o['porta_cto']} fora da capacidade da {cto['nome']} ({cto['capacidade']})")
        if (o["cto_id"], o["porta_cto"]) in portas_usadas:
            erro("onus", i, f"porta {o['porta_cto']} da {cto['nome']} já ocupada pela ONU [{portas_usadas[(o['cto_id'], o['porta_cto'])]}]")
        portas_usadas.setdefault((o["cto_id"], o["porta_cto"]), i)
        if not SERIE.fullmatch(o["numero_serie"]):
            erro("onus", i, "numero_serie de 8 a 16 letras maiúsculas e números")
        cid = o["cliente_id"]
        if cid is not None:
            if cid not in clientes:
                erro("onus", i, f"cliente_id {cid} não existe")
            elif cid in cliente_usado:
                erro("onus", i, f"cliente_id {cid} já tem a ONU [{cliente_usado[cid]}]")
            cliente_usado.setdefault(cid, i)
        rx = o.get("rx_base_dbm")
        if rx is not None and (not isinstance(rx, (int, float)) or not -35 <= rx <= -5):
            erro("onus", i, "rx_base_dbm entre −35 e −5 dBm")
    unicos("onus", r.onus, "id")
    unicos("onus", r.onus, "numero_serie")
    return erros


def resumo(r: Rede) -> dict:
    return {"nucleo": len(r.nucleo), "pops": len(r.pops), "olts": len(r.olts), "portas_pon": len(r.portas_pon),
            "ctos": len(r.ctos), "clientes": len(r.clientes), "onus": len(r.onus)}


def carregar(engine: Engine, pasta: str | Path, adaptador: str = "simulado", slug: str = SLUG,
             nome: str = NOME, usuarios: list | None = None) -> dict:
    """Cria o provedor fictício e carrega a rede. Recusa se o contrato tiver erro (nada é gravado)."""
    from . import provedores
    from .auth import audit
    from .clientes import recontar
    from .cycle import run_cycle
    from .security import hash_password
    if adaptador not in ADAPTADORES:
        raise ValueError(f"adaptador {adaptador!r} desconhecido (use: {', '.join(ADAPTADORES)})")
    r = ler(pasta)
    erros = validar(r)
    if erros:
        raise ContratoInvalido(erros)
    if provedores.por_slug(engine, slug) is not None:
        raise ValueError(f"O provedor {slug} já existe. Para recarregar: --recriar")
    pid = provedores.criar(engine, slug, nome)
    senhas = {}
    with engine.begin() as conn:
        conn.execute(text("UPDATE provedores SET ficticio = true WHERE id = :p"), {"p": pid})
        for u, n, perfil in (USUARIOS if usuarios is None else usuarios):
            s = secrets.token_urlsafe(12)
            conn.execute(text("INSERT INTO users (provedor_id, username, name, password_hash, role) VALUES (:p, :u, :n, :h, :r)"),
                         {"p": pid, "u": u, "n": n, "h": hash_password(s), "r": perfil})
            senhas[u] = s

        def novo(nome_, tipo, pai=None, ip=None, lat=None, lon=None, regiao=None, bairro=None, capacidade=None,
                 adapt=None):
            return conn.execute(text(
                "INSERT INTO devices (id, provedor_id, name, type, parent_id, ip, latitude, longitude, regiao, bairro, "
                "capacidade, adaptador) VALUES (gen_random_uuid(), :p, :n, :t, :pai, CAST(:ip AS inet), :la, :lo, :rg, :b, "
                ":c, :a) RETURNING id"),
                {"p": pid, "n": nome_, "t": tipo, "pai": pai, "ip": ip, "la": lat, "lo": lon, "rg": regiao, "b": bairro,
                 "c": capacidade, "a": adapt}).scalar_one()

        ids_nucleo = {}
        pendentes = list(r.nucleo)
        while pendentes:                                   # pais antes dos filhos
            for o in list(pendentes):
                if o.get("pai") is None or o["pai"] in ids_nucleo:
                    ids_nucleo[o["id"]] = novo(o["nome"], "router", ids_nucleo.get(o.get("pai")), o["ip_gerencia"],
                                               o.get("lat"), o.get("lon"))
                    pendentes.remove(o)
        ids_pop = {o["id"]: novo(o["nome"], "pop", ids_nucleo[o["pai"]], o["ip_gerencia"], o.get("lat"), o.get("lon"),
                                 o["regiao"], ", ".join(o["bairros"])[:80]) for o in r.pops}
        for o in r.pops:
            if o.get("pai_reserva") is not None:
                conn.execute(text("UPDATE devices SET backup_parent_id = :r WHERE id = :i"),
                             {"r": ids_pop[o["pai_reserva"]], "i": ids_pop[o["id"]]})
        pop_de = {o["id"]: o for o in r.pops}
        ids_olt = {o["id"]: novo(o["nome"], "olt", ids_pop[o["pop_id"]], o["ip_gerencia"], o.get("lat"), o.get("lon"),
                                 pop_de[o["pop_id"]]["regiao"], adapt=adaptador) for o in r.olts}
        olt_de = {o["id"]: o for o in r.olts}
        ids_pon = {}
        for o in r.portas_pon:
            olt = olt_de[o["olt_id"]]
            ids_pon[o["id"]] = novo(nome_pon(olt["nome"], o["slot"], o["porta"]), "pon", ids_olt[o["olt_id"]],
                                    lat=olt.get("lat"), lon=olt.get("lon"), regiao=pop_de[olt["pop_id"]]["regiao"])
        pon_de = {o["id"]: o for o in r.portas_pon}
        ids_cto = {}
        for o in r.ctos:
            olt = olt_de[pon_de[o["porta_pon_id"]]["olt_id"]]
            ids_cto[o["id"]] = novo(o["nome"], "cto", ids_pon[o["porta_pon_id"]], lat=o.get("lat"), lon=o.get("lon"),
                                    regiao=pop_de[olt["pop_id"]]["regiao"], bairro=o["bairro"], capacidade=o["capacidade"])
        ids_cli = {}
        for o in r.clientes:
            ids_cli[o["id"]] = conn.execute(text(
                "INSERT INTO clientes (provedor_id, codigo, plano, situacao, criado_por) VALUES (:p, :c, :pl, :s, 'altamira') "
                "RETURNING id"), {"p": pid, "c": o["codigo"], "pl": o.get("plano"), "s": o["situacao"]}).scalar_one()
        if r.onus:
            conn.execute(text(
                "INSERT INTO onus (provedor_id, numero_serie, cliente_id, device_id, porta_cto, modelo) "
                "VALUES (:p, :s, :c, :d, :pc, :m)"),
                [{"p": pid, "s": o["numero_serie"], "c": ids_cli.get(o["cliente_id"]), "d": ids_cto[o["cto_id"]],
                  "pc": o["porta_cto"], "m": o.get("modelo")} for o in r.onus])
        audit("provedor_criado", "cli", slug, "rede fictícia de Altamira: " + json.dumps(resumo(r)), conn=conn, provedor=pid)
    recontar(engine, pid, "altamira")
    run_cycle(engine, provedor=pid)                       # primeira leitura das ONUs
    return {"provedor": pid, "senhas": senhas, **resumo(r)}
