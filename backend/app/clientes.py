"""Cadastro técnico de clientes e das ONUs deles.

O cadastro é pseudonimizado (LGPD, minimização): o ProvNOC guarda o código do cliente no ERP,
o plano, a situação e a ONU. Nome, CPF, telefone e endereço continuam só no ERP; o atendente
já está com o ERP aberto quando o cliente liga. Na importação, as outras colunas do relatório
são lidas em memória e descartadas.
"""
import csv
import io
import re
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from .acesso import classificar, limites_do_provedor, olt_de
from .auth import audit
from .correlation import PASSIVOS
from .erp import normalizar

CODIGO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,39}")
SERIE = re.compile(r"[A-Z0-9]{8,16}")      # GPON: 4 letras do fabricante + 8 hexadecimais (ou 16 hex)
SITUACOES = ("ativo", "suspenso", "cancelado")
MAX_PLANO = 60
MAX_MODELO = 40
MAX_LISTA = 100
ORDEM_COR = {"vermelho": 0, "amarelo": 1, "cinza": 2, "verde": 3}
MAX_LINHAS = 20_000
MAX_CARACTERES = 4 * 1024 * 1024

# cabeçalhos aceitos na importação (comparados sem acento, maiúscula ou pontuação)
COLUNAS = {
    "codigo": ["codigo", "cod cliente", "codigo cliente", "id cliente", "cliente id", "id", "contrato",
               "codigo contrato", "id contrato", "login"],
    "onu": ["onu", "serial", "serial onu", "sn", "sn onu", "numero de serie", "numero serie", "gpon sn",
            "serial gpon", "mac serial", "onu serial"],
    "ponto": ["ponto", "cto", "caixa", "caixa ftth", "pon", "porta pon", "nap", "ponto de acesso"],
    "plano": ["plano", "plano contratado", "velocidade", "produto"],
    "situacao": ["situacao", "status", "situacao contrato", "status contrato"],
    "modelo": ["modelo", "modelo onu", "equipamento"],
}
SITUACAO_ALIASES = {"ativo": "ativo", "ativa": "ativo", "a": "ativo", "normal": "ativo", "liberado": "ativo",
                    "habilitado": "ativo", "suspenso": "suspenso", "suspensa": "suspenso", "bloqueado": "suspenso",
                    "bloqueada": "suspenso", "reduzido": "suspenso", "cancelado": "cancelado",
                    "cancelada": "cancelado", "inativo": "cancelado", "inativa": "cancelado"}


class ClienteInvalido(ValueError):
    pass


@dataclass
class Dados:
    codigo: str
    onu: str | None = None
    ponto: str | None = None
    plano: str | None = None
    situacao: str = "ativo"
    modelo: str | None = None


def normalizar_serie(s: str | None) -> str | None:
    s = re.sub(r"[^A-Za-z0-9]", "", s or "").upper()
    return s or None


def validar(d: Dados, pontos: dict[str, str]) -> list[str]:
    """Erros de um cadastro (lista vazia: ok). pontos: CTOs e portas PON do provedor -> tipo."""
    erros = []
    if not CODIGO.fullmatch(d.codigo or ""):
        erros.append("Código inválido: use o código do cliente no ERP (letras, números, ponto, barra, hífen; até 40).")
    if d.situacao not in SITUACOES:
        erros.append("Situação inválida: use ativo, suspenso ou cancelado.")
    if d.plano and len(d.plano) > MAX_PLANO:
        erros.append(f"Plano: até {MAX_PLANO} caracteres.")
    if d.modelo and len(d.modelo) > MAX_MODELO:
        erros.append(f"Modelo: até {MAX_MODELO} caracteres.")
    if d.onu is not None and not SERIE.fullmatch(d.onu):
        erros.append("Nº de série da ONU inválido: de 8 a 16 letras e números (ex.: HWTC1A2B3C4D).")
    if d.onu and not d.ponto:
        erros.append("Informe a CTO ou porta PON onde a ONU está ligada.")
    if d.ponto and d.ponto not in pontos:
        erros.append(f"Ponto '{d.ponto}' não existe: use uma CTO ou porta PON da topologia.")
    if d.ponto and not d.onu:
        erros.append("Informe o nº de série da ONU instalada nesse ponto.")
    return erros


def pontos(conn, provedor: int) -> dict[str, str]:
    """CTOs e portas PON do provedor (onde uma ONU pode ser ligada), nome -> tipo."""
    return {r.name: r.type for r in conn.execute(text(
        "SELECT name, type FROM devices WHERE provedor_id = :p AND type IN ('cto','pon') ORDER BY name"),
        {"p": provedor})}


def _limpo(v) -> str | None:
    v = (v or "").strip()
    return v or None


def _dados(corpo: dict) -> Dados:
    return Dados(codigo=(corpo.get("codigo") or "").strip(), onu=normalizar_serie(corpo.get("onu")),
                 ponto=_limpo(corpo.get("ponto")), plano=_limpo(corpo.get("plano")),
                 situacao=(corpo.get("situacao") or "ativo").strip().lower(), modelo=_limpo(corpo.get("modelo")))


def _gravar(conn, provedor: int, d: Dados, usuario: str, cliente_id: int | None) -> int:
    if cliente_id is None:
        cliente_id = conn.execute(text(
            "INSERT INTO clientes (provedor_id, codigo, plano, situacao, criado_por) "
            "VALUES (:p, :c, :pl, :s, :u) RETURNING id"),
            {"p": provedor, "c": d.codigo, "pl": d.plano, "s": d.situacao, "u": usuario}).scalar_one()
    else:
        conn.execute(text(
            "UPDATE clientes SET codigo = :c, plano = :pl, situacao = :s, alterado_por = :u, alterado_em = now() "
            "WHERE id = :i AND provedor_id = :p"),
            {"p": provedor, "c": d.codigo, "pl": d.plano, "s": d.situacao, "u": usuario, "i": cliente_id})
    atual = conn.execute(text("SELECT id, numero_serie FROM onus WHERE cliente_id = :c"), {"c": cliente_id}).one_or_none()
    if d.onu is None:
        if atual is not None:          # ONU retirada: o histórico dela sai junto
            conn.execute(text("DELETE FROM onus WHERE id = :i"), {"i": atual.id})
        return cliente_id
    ponto = conn.execute(text("SELECT id FROM devices WHERE provedor_id = :p AND name = :n"),
                         {"p": provedor, "n": d.ponto}).scalar_one()
    if atual is not None and atual.numero_serie == d.onu:
        conn.execute(text("UPDATE onus SET device_id = :d, modelo = :m WHERE id = :i"),
                     {"d": ponto, "m": d.modelo, "i": atual.id})
        return cliente_id
    if atual is not None:              # troca de ONU: a nova começa sem histórico
        conn.execute(text("DELETE FROM onus WHERE id = :i"), {"i": atual.id})
    conn.execute(text(
        "INSERT INTO onus (provedor_id, numero_serie, cliente_id, device_id, modelo) VALUES (:p, :s, :c, :d, :m)"),
        {"p": provedor, "s": d.onu, "c": cliente_id, "d": ponto, "m": d.modelo})
    return cliente_id


def _conflito(e: IntegrityError) -> ClienteInvalido:
    msg = str(e.orig)
    if "uq_clientes_provedor_codigo" in msg:
        return ClienteInvalido("Já existe um cliente com esse código.")
    if "uq_onus_provedor_serie" in msg:
        return ClienteInvalido("Essa ONU (nº de série) já está ligada a outro cliente.")
    return ClienteInvalido("Cadastro em conflito com outro registro.")


def criar(engine: Engine, provedor: int, corpo: dict, usuario: str, ip: str | None = None) -> int:
    d = _dados(corpo)
    with engine.connect() as conn:
        erros = validar(d, pontos(conn, provedor))
    if erros:
        raise ClienteInvalido(" ".join(erros))
    try:
        with engine.begin() as conn:
            cid = _gravar(conn, provedor, d, usuario, None)
            audit("cliente_criado", usuario, d.codigo, f"ONU {d.onu or '-'} em {d.ponto or '-'}", ip, conn)
    except IntegrityError as e:
        raise _conflito(e) from None
    return cid


def editar(engine: Engine, provedor: int, cliente_id: int, corpo: dict, usuario: str, ip: str | None = None) -> None:
    d = _dados(corpo)
    with engine.connect() as conn:
        antes = conn.execute(text("SELECT codigo FROM clientes WHERE id = :i AND provedor_id = :p"),
                             {"i": cliente_id, "p": provedor}).one_or_none()
        if antes is None:
            raise LookupError("Cliente não encontrado")
        erros = validar(d, pontos(conn, provedor))
    if erros:
        raise ClienteInvalido(" ".join(erros))
    try:
        with engine.begin() as conn:
            _gravar(conn, provedor, d, usuario, cliente_id)
            audit("cliente_alterado", usuario, d.codigo,
                  (f"código {antes.codigo} -> {d.codigo}; " if antes.codigo != d.codigo else "")
                  + f"situação {d.situacao}, ONU {d.onu or '-'} em {d.ponto or '-'}", ip, conn)
    except IntegrityError as e:
        raise _conflito(e) from None


_LINHAS = """
SELECT c.id, c.codigo, c.plano, c.situacao, c.criado_por, c.criado_em, c.alterado_por, c.alterado_em,
       o.id AS onu_id, o.numero_serie, o.modelo, o.status, o.motivo, o.rx_dbm, o.status_desde, o.ultima_leitura,
       d.name AS ponto, d.type AS ponto_tipo,
       (SELECT count(*) FROM onu_eventos e WHERE e.onu_id = o.id AND e.para = 'offline'
          AND e.at > now() - interval '24 hours') AS quedas_24h
FROM clientes c
LEFT JOIN onus o ON o.cliente_id = c.id
LEFT JOIN devices d ON d.id = o.device_id
WHERE c.provedor_id = :p
"""


def _item(r, lim, rede) -> dict:
    if r.onu_id is None:
        cor, porque = ("cinza", "Sem ONU cadastrada") if r.situacao == "ativo" else \
            classificar("sem_leitura", None, 0, r.situacao, lim)
    else:
        cor, porque = classificar(r.status, r.rx_dbm, r.quedas_24h, r.situacao, lim)
    return {"id": r.id, "codigo": r.codigo, "plano": r.plano, "situacao": r.situacao,
            "onu": r.numero_serie, "modelo": r.modelo, "ponto": r.ponto, "ponto_tipo": r.ponto_tipo,
            "olt": olt_de(rede, r.ponto), "status": r.status, "motivo": r.motivo,
            "rx_dbm": round(r.rx_dbm, 2) if r.rx_dbm is not None else None,
            "status_desde": r.status_desde, "ultima_leitura": r.ultima_leitura,
            "quedas_24h": r.quedas_24h, "cor": cor, "porque": porque,
            # o sinal sozinho já explica a cor (o atendimento sugere visita para conector/drop)
            "sinal_fora": r.status == "online" and r.rx_dbm is not None
                          and not lim.bom <= r.rx_dbm <= lim.maximo}


def listar(engine: Engine, provedor: int, q: str | None = None, situacao: str | None = None,
           cor: str | None = None, ponto: str | None = None, limite: int = MAX_LISTA) -> dict:
    """Clientes com a cor de cada um. Busca por código, nº de série ou ponto (CTO/PON).
    ponto filtra quem está nele ou abaixo dele (uma porta PON inclui as CTOs dela)."""
    from .repository import load_rede
    sql, args = _LINHAS, {"p": provedor}
    if q and q.strip():
        sql += " AND (c.codigo ILIKE :q OR o.numero_serie ILIKE :qs OR d.name ILIKE :q)"
        args["q"] = f"%{q.strip()}%"
        args["qs"] = f"%{normalizar_serie(q) or q.strip()}%"
    if situacao:
        sql += " AND c.situacao = :s"
        args["s"] = situacao
    rede = load_rede(engine, provedor)
    with engine.connect() as conn:
        lim = limites_do_provedor(conn, provedor)
        linhas = conn.execute(text(sql + " ORDER BY c.codigo"), args).all()
    itens = [_item(r, lim, rede) for r in linhas]
    if ponto:
        abaixo = _subarvore(rede, ponto)
        itens = [i for i in itens if i["ponto"] in abaixo]
    contagem = {c: 0 for c in ("verde", "amarelo", "vermelho", "cinza")}
    for i in itens:
        contagem[i["cor"]] += 1
    if cor:
        itens = [i for i in itens if i["cor"] == cor]
    itens.sort(key=lambda i: (ORDEM_COR[i["cor"]], i["codigo"]))   # quem precisa de atenção primeiro
    return {"total": len(itens), "por_cor": contagem, "itens": itens[:limite], "limite": limite}


def _subarvore(rede, nome: str) -> set[str]:
    saida, fila = {nome}, [nome]
    while fila:
        atual = fila.pop()
        for n in rede.values():
            if n.parent == atual and n.name not in saida:
                saida.add(n.name)
                fila.append(n.name)
    return saida


def obter(engine: Engine, provedor: int, cliente_id: int) -> dict:
    from .repository import load_rede
    with engine.connect() as conn:
        lim = limites_do_provedor(conn, provedor)
        r = conn.execute(text(_LINHAS + " AND c.id = :i"), {"p": provedor, "i": cliente_id}).one_or_none()
    if r is None:
        raise LookupError("Cliente não encontrado")
    return _item(r, lim, load_rede(engine, provedor))


def caminho(rede, ponto: str | None) -> list[str]:
    """Do ponto da ONU até a raiz: [CTO, porta PON, OLT, POP, ...]."""
    saida, vistos, atual = [], set(), ponto
    while atual and atual in rede and atual not in vistos:
        saida.append(atual)
        vistos.add(atual)
        atual = rede[atual].parent
    return saida


# ---------- importação (CSV ou relatório do ERP) ----------
def _achar(cabecalho_norm: list[str], aliases: list[str]) -> int | None:
    for a in aliases:
        if a in cabecalho_norm:
            return cabecalho_norm.index(a)
    return None


def importar(engine: Engine, provedor: int, texto: str, usuario: str, aplicar: bool, ip: str | None = None) -> dict:
    """Lê o CSV (ou o relatório do ERP), mostra o que muda e, com aplicar, grava tudo ou nada.

    Colunas reconhecidas: código, ONU, ponto (CTO/PON), plano, situação e modelo. As demais
    (nome, CPF, endereço...) são ignoradas e não saem da memória.
    """
    texto = (texto or "").lstrip("﻿")
    if not texto.strip():
        raise ClienteInvalido("O arquivo está vazio.")
    if len(texto) > MAX_CARACTERES or "\x00" in texto:
        raise ClienteInvalido("Arquivo grande demais ou que não é texto.")
    sep = max([";", ",", "\t"], key=texto.splitlines()[0].count)
    leitor = csv.reader(io.StringIO(texto), delimiter=sep)
    try:
        cabecalho = [c.strip() for c in next(leitor)]
    except (StopIteration, csv.Error):
        raise ClienteInvalido("Não foi possível ler o cabeçalho.") from None
    norm = [normalizar(c) for c in cabecalho]
    idx = {campo: _achar(norm, aliases) for campo, aliases in COLUNAS.items()}
    if idx["codigo"] is None:
        raise ClienteInvalido("Falta a coluna do código do cliente (codigo). Colunas: " + ", ".join(cabecalho))
    usadas = {i for i in idx.values() if i is not None}
    ignoradas = [c for i, c in enumerate(cabecalho) if i not in usadas]

    with engine.connect() as conn:
        pts = pontos(conn, provedor)
        existentes = {r.codigo: r for r in conn.execute(text(
            "SELECT c.id, c.codigo, c.plano, c.situacao, o.numero_serie, o.modelo, d.name AS ponto FROM clientes c "
            "LEFT JOIN onus o ON o.cliente_id = c.id LEFT JOIN devices d ON d.id = o.device_id "
            "WHERE c.provedor_id = :p"), {"p": provedor})}
        series_de = {r.numero_serie: r.codigo for r in conn.execute(text(
            "SELECT o.numero_serie, c.codigo FROM onus o JOIN clientes c ON c.id = o.cliente_id "
            "WHERE o.provedor_id = :p"), {"p": provedor})}
    from .erp import chave_cto
    por_chave = {}
    for n in pts:
        por_chave.setdefault(chave_cto(n), []).append(n)

    def campo(linha, nome):
        i = idx[nome]
        return linha[i].strip() if i is not None and i < len(linha) else ""

    linhas, erros, vistos_cod, vistos_sn = [], [], {}, {}
    n = 0
    try:
        for linha in leitor:
            if not any(c.strip() for c in linha):
                continue
            n += 1
            if n > MAX_LINHAS:
                raise ClienteInvalido(f"O arquivo passa de {MAX_LINHAS} linhas.")
            num = leitor.line_num
            sit_txt = normalizar(campo(linha, "situacao")) if idx["situacao"] is not None else "ativo"
            sit = SITUACAO_ALIASES.get(sit_txt) or SITUACAO_ALIASES.get(sit_txt.split(" ")[0] if sit_txt else "", None)
            ponto_txt = campo(linha, "ponto")
            ponto = None
            if ponto_txt:
                achados = [ponto_txt] if ponto_txt in pts else por_chave.get(chave_cto(ponto_txt), [])
                ponto = achados[0] if len(achados) == 1 else ponto_txt
            d = Dados(codigo=campo(linha, "codigo"), onu=normalizar_serie(campo(linha, "onu")), ponto=ponto,
                      plano=campo(linha, "plano") or None, situacao=sit or "?", modelo=campo(linha, "modelo") or None)
            e = validar(d, pts)
            if sit is None:
                e = [x for x in e if not x.startswith("Situação")]
                e.append(f"Situação '{campo(linha, 'situacao')}' não reconhecida: use ativo, suspenso ou cancelado.")
            if d.codigo in vistos_cod:
                e.append(f"Código repetido (também na linha {vistos_cod[d.codigo]}).")
            if d.onu and d.onu in vistos_sn:
                e.append(f"ONU repetida (também na linha {vistos_sn[d.onu]}).")
            if d.onu and series_de.get(d.onu) not in (None, d.codigo):
                e.append(f"A ONU {d.onu} já é do cliente {series_de[d.onu]}.")
            vistos_cod.setdefault(d.codigo, num)
            if d.onu:
                vistos_sn.setdefault(d.onu, num)
            if e:
                erros.append({"linha": num, "codigo": d.codigo, "erros": e})
                continue
            ex = existentes.get(d.codigo)
            if ex is None:
                acao = "criar"
            elif (ex.plano, ex.situacao, ex.numero_serie, ex.ponto, ex.modelo) == (d.plano, d.situacao, d.onu, d.ponto, d.modelo):
                acao = "igual"
            else:
                acao = "atualizar"
            linhas.append((acao, d, ex.id if ex else None))
    except csv.Error as e:
        raise ClienteInvalido(f"Erro de leitura na linha {leitor.line_num}: {e}") from None

    resumo = {"colunas_usadas": {k: cabecalho[i] for k, i in idx.items() if i is not None},
              "colunas_ignoradas": ignoradas, "linhas": n,
              "criar": sum(1 for a, _, _ in linhas if a == "criar"),
              "atualizar": sum(1 for a, _, _ in linhas if a == "atualizar"),
              "iguais": sum(1 for a, _, _ in linhas if a == "igual"),
              "erros": erros[:100], "total_erros": len(erros),
              "exemplos": [{"acao": a, "codigo": d.codigo, "onu": d.onu, "ponto": d.ponto, "situacao": d.situacao}
                           for a, d, _ in linhas if a != "igual"][:20],
              "aplicado": False}
    if not aplicar:
        return resumo
    if erros:
        raise ClienteInvalido(f"Corrija as {len(erros)} linha(s) com erro antes de importar (nada foi gravado).")
    try:
        with engine.begin() as conn:
            for acao, d, cid in linhas:
                if acao != "igual":
                    _gravar(conn, provedor, d, usuario, cid)
            audit("clientes_importados", usuario, f"{resumo['criar']} novos, {resumo['atualizar']} atualizados",
                  "colunas ignoradas: " + (", ".join(ignoradas) or "nenhuma"), ip, conn)
    except IntegrityError as e:
        raise _conflito(e) from None
    resumo["aplicado"] = True
    return resumo


def recontar(engine: Engine, provedor: int, usuario: str, ip: str | None = None) -> dict:
    """A contagem de clientes de cada CTO/porta PON passa a ser a do cadastro (clientes ativos com
    ONU ligada nela). Só mexe nos pontos que têm ONU cadastrada."""
    with engine.begin() as conn:
        linhas = conn.execute(text(
            "SELECT d.id, d.name, d.clients AS antes, count(c.id) FILTER (WHERE c.situacao = 'ativo') AS agora "
            "FROM devices d JOIN onus o ON o.device_id = d.id LEFT JOIN clientes c ON c.id = o.cliente_id "
            "WHERE d.provedor_id = :p GROUP BY d.id, d.name, d.clients ORDER BY d.name"), {"p": provedor}).all()
        mudou = [r for r in linhas if r.antes != r.agora]
        for r in mudou:
            conn.execute(text("UPDATE devices SET clients = :c WHERE id = :i"), {"c": r.agora, "i": r.id})
        if mudou:
            audit("clientes_recontados", usuario, f"{len(mudou)} pontos",
                  "; ".join(f"{r.name}: {r.antes} -> {r.agora}" for r in mudou[:30]), ip, conn)
    return {"pontos": len(linhas), "alterados": [{"ponto": r.name, "antes": r.antes, "agora": r.agora} for r in mudou]}


def passivo(tipo: str) -> bool:
    return tipo in PASSIVOS
