"""Ficha do cliente: o painel "Conexão" que o atendente abre quando o cliente liga."""
from sqlalchemy import text
from sqlalchemy.engine import Engine

from . import acs, atendimento, clientes
from .acesso import MOTIVO_TEXTO, limites_do_provedor
from .incidents import codigo as codigo_incidente
from .repository import load_rede

ATIVOS = "('open','in_progress','waiting')"


def falha_coletiva(conn, provedor: int, caminho: list[str]) -> dict | None:
    """O chamado de rede ativo que cobre o cliente: a causa raiz está no caminho dele até a raiz
    (a CTO, a porta PON, a OLT...). O mais próximo do cliente vale."""
    if not caminho:
        return None
    linhas = conn.execute(text(
        "SELECT i.id, i.priority, i.status, i.tipo, i.clients, i.causa_provavel, d.name AS raiz FROM incidents i "
        f"JOIN devices d ON d.id = i.root_device_id WHERE i.provedor_id = :p AND i.status IN {ATIVOS}"),
        {"p": provedor}).all()
    por_raiz = {r.raiz: r for r in linhas}
    for nome in caminho:
        r = por_raiz.get(nome)
        if r is not None:
            return {"id": r.id, "code": codigo_incidente(r.id), "raiz": r.raiz, "priority": r.priority,
                    "status": r.status, "tipo": r.tipo, "clients": r.clients, "causa_provavel": r.causa_provavel}
    return None


def quedas(eventos: list) -> list[dict]:
    """Junta cada ida para offline com a volta seguinte: início, fim, duração e motivo."""
    saida, aberta = [], None
    for e in eventos:                       # em ordem cronológica
        if e.para == "offline":
            aberta = {"inicio": e.at, "fim": None, "motivo": e.motivo,
                      "motivo_texto": MOTIVO_TEXTO.get(e.motivo or "", "")}
            saida.append(aberta)
        elif aberta is not None and e.para == "online":
            aberta["fim"] = e.at
            aberta["duracao_s"] = int((e.at - aberta["inicio"]).total_seconds())
            aberta = None
    return list(reversed(saida))[:20]


def montar(engine: Engine, provedor: int, cliente_id: int, user) -> dict:
    c = clientes.obter(engine, provedor, cliente_id)
    rede = load_rede(engine, provedor)
    caminho = clientes.caminho(rede, c["ponto"])
    with engine.connect() as conn:
        onu_id = conn.execute(text("SELECT id FROM onus WHERE cliente_id = :c"), {"c": cliente_id}).scalar()
        eventos = conn.execute(text(
            "SELECT at, de, para, motivo, rx_dbm FROM onu_eventos WHERE onu_id = :o "
            "AND at > now() - interval '30 days' ORDER BY at, id"), {"o": onu_id}).all() if onu_id else []
        sinal = conn.execute(text(
            "SELECT at, rx_dbm FROM onu_sinal WHERE onu_id = :o AND at > now() - interval '7 days' ORDER BY at"),
            {"o": onu_id}).all() if onu_id else []
        coletiva = falha_coletiva(conn, provedor, caminho)
        sim = conn.execute(text("SELECT sim_falha, sim_atenuacao FROM onus WHERE id = :o"),
                           {"o": onu_id}).one_or_none() if onu_id else None
    with engine.connect() as conn:
        lim = limites_do_provedor(conn, provedor)
        c["roteador"] = acs.resumo_do_cliente(conn, onu_id, acs.modo_do_provedor(conn, provedor))
    c["limites"] = {"bom": lim.bom, "minimo": lim.minimo, "maximo": lim.maximo}
    c["caminho"] = caminho
    c["motivo_texto"] = MOTIVO_TEXTO.get(c["motivo"] or "", None)
    c["quedas"] = quedas(eventos)
    c["sinal"] = [{"at": s.at, "rx_dbm": s.rx_dbm} for s in sinal]
    c["falha_coletiva"] = coletiva
    c["sugestao"] = atendimento.sugerir(c, coletiva)
    c["atendimentos"] = atendimento.do_cliente(engine, provedor, cliente_id, user)
    c["simulacao"] = {"falha": sim.sim_falha, "atenuacao": sim.sim_atenuacao} if sim else None
    return c
