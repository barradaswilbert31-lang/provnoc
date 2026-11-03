"""Atendimento ao cliente: o cliente pede, o NOC tria com os dados do monitoramento e encaminha.

O sistema sugere o encaminhamento; o NOC aceita ou muda (justificando); quem atende registra o
que encontrou. Sugerido, decidido e encontrado ficam gravados: a comparação mostra se as regras
de sugestão acertam (indicador "o sistema acertou X% dos encaminhamentos").
"""
from datetime import date

from sqlalchemy import text
from sqlalchemy.engine import Engine

from .auth import audit
from .notificacoes import enfileirar, link

ENCAMINHAMENTOS = {
    "vincular": "Vincular à falha de rede",
    "remoto": "Tentativa remota",
    "orientar": "Orientar o cliente",
    "visita": "Visita da equipe de campo",
    "verificar_olt": "Verificar a OLT",
}
ESTADO_INICIAL = {"vincular": "vinculado", "remoto": "remoto", "orientar": "orientacao", "visita": "visita",
                  "verificar_olt": "remoto"}
ABERTOS = ("remoto", "orientacao", "visita", "vinculado", "escalado")
CANAIS = ("telefone", "whatsapp", "balcao", "outro")
TURNOS = ("manha", "tarde")
DIAGNOSTICOS = {
    "rede": "Falha de rede (CTO, splitter, fibra, OLT)",
    "drop_conector": "Cabo drop ou conector",
    "onu": "ONU com defeito",
    "roteador_wifi": "Roteador ou Wi-Fi do cliente",
    "energia_cliente": "Energia na casa do cliente",
    "sem_defeito": "Sem defeito encontrado",
    "outro": "Outro",
}
# o encaminhamento que teria sido o certo, dado o que o técnico encontrou
IDEAL = {"rede": "vincular", "drop_conector": "visita", "onu": "visita", "roteador_wifi": "remoto",
         "energia_cliente": "orientar", "sem_defeito": "remoto"}
MAX_TEXTO = 300
AVISO_PESSOAL = "Não escreva nome, CPF, telefone ou endereço: esses dados ficam no ERP."


class AtendimentoInvalido(ValueError):
    pass


def sugerir(c: dict, coletiva: dict | None) -> dict:
    """O encaminhamento sugerido para a ficha do cliente (c, de clientes.obter) e o porquê."""
    def s(cod, texto):
        return {"codigo": cod, "titulo": ENCAMINHAMENTOS[cod], "texto": texto}
    if coletiva:
        extra = f" ({coletiva['causa_provavel']})" if coletiva.get("causa_provavel") else ""
        return s("vincular", f"Falha coletiva em andamento em {coletiva['raiz']} ({coletiva['code']}){extra}. "
                             "Vincule o pedido ao chamado de rede, sem visita, e avise o cliente que é uma falha geral.")
    if not c.get("onu"):
        return s("remoto", "Cliente sem ONU cadastrada: confira o cadastro antes de qualquer visita.")
    if c["situacao"] != "ativo":
        return s("remoto", f"Cliente {c['situacao']} no cadastro: confira a situação no ERP primeiro.")
    if c["status"] == "sem_leitura":
        return s("verificar_olt", "Sem leitura recente da OLT: verifique a OLT antes de concluir qualquer coisa.")
    if c["status"] == "offline":
        if c["motivo"] == "dying_gasp":
            return s("orientar", "A ONU avisou que perdeu energia (dying gasp): peça para o cliente conferir a "
                                 "tomada e a fonte. Visita só se continuar.")
        if c["motivo"] == "los":
            return s("visita", "ONU fora do ar com perda de sinal (LOS), sem falha coletiva: provável cabo drop "
                               "rompido, conector solto ou ONU. Agende a equipe de campo.")
        return s("orientar", "ONU fora do ar sem motivo informado pela OLT: confirme com o cliente se ela está "
                             "ligada. Se estiver ligada e sem sinal, agende visita.")
    if c.get("sinal_fora"):
        return s("visita", f"ONU no ar, mas com o sinal fora da faixa ({c['porque']}): limpeza ou troca de "
                           "conector, ou o drop. Agende a equipe de campo.")
    if c["cor"] == "amarelo":
        return s("visita", f"{c['porque']} com sinal bom: provável fonte, ONU ou energia instável. Agende visita.")
    cpe = (c.get("roteador") or {}).get("cpe")
    if cpe and cpe["wifi"] and not any(w["ativo"] for w in cpe["wifi"]):
        return s("remoto", "Conexão óptica saudável, mas o Wi-Fi do roteador está desligado (TR-069): oriente o "
                           "cliente a religar ou religue pela gerência. Visita só se não resolver.")
    if cpe and cpe["sem_contato"]:
        return s("remoto", "Conexão óptica saudável, mas o roteador não fala com a gerência TR-069 há mais de um dia: "
                           "confira se ele está ligado e conectado à ONU antes de uma visita.")
    return s("remoto", "Conexão óptica saudável: o problema tende a estar no roteador ou no Wi-Fi. Tente resolver "
                       "à distância (reiniciar o roteador, conferir o Wi-Fi) antes de uma visita.")


def _texto(v: str | None, campo: str) -> str | None:
    v = (v or "").strip()
    if len(v) > MAX_TEXTO:
        raise AtendimentoInvalido(f"{campo}: até {MAX_TEXTO} caracteres.")
    return v or None


def _evento(conn, aid: int, autor: str, descricao: str) -> None:
    conn.execute(text("INSERT INTO atendimento_eventos (atendimento_id, at, autor, descricao) "
                      "VALUES (:a, clock_timestamp(), :u, :d)"), {"a": aid, "u": autor, "d": descricao})


def _data(v) -> date | None:
    if not v:
        return None
    try:
        d = v if isinstance(v, date) else date.fromisoformat(str(v))
    except ValueError:
        raise AtendimentoInvalido("Data da visita inválida (use AAAA-MM-DD).") from None
    if d < date.today():
        raise AtendimentoInvalido("A data da visita não pode estar no passado.")
    return d


def abrir(engine: Engine, provedor: int, cliente_id: int, corpo: dict, usuario: str, ip: str | None = None) -> int:
    """Registra o pedido com o retrato da conexão, a sugestão e a decisão do NOC."""
    from .ficha import montar
    ficha = montar(engine, provedor, cliente_id, None)
    canal = corpo.get("canal") or "telefone"
    if canal not in CANAIS:
        raise AtendimentoInvalido("Canal inválido: use telefone, whatsapp, balcao ou outro.")
    sug = ficha["sugestao"]["codigo"]
    enc = corpo.get("encaminhamento") or sug
    if enc not in ENCAMINHAMENTOS:
        raise AtendimentoInvalido("Encaminhamento inválido.")
    just = _texto(corpo.get("justificativa"), "Justificativa")
    if enc != sug and not just:
        raise AtendimentoInvalido("Explique por que o encaminhamento é diferente do sugerido "
                                  f"({ENCAMINHAMENTOS[sug]}).")
    coletiva = ficha["falha_coletiva"]
    if enc == "vincular" and not coletiva:
        raise AtendimentoInvalido("Não há falha de rede ativa no caminho deste cliente para vincular.")
    data, turno = None, None
    if enc == "visita":
        data, turno = _data(corpo.get("data_visita")), corpo.get("turno") or None
        if turno is not None and turno not in TURNOS:
            raise AtendimentoInvalido("Turno inválido: manha ou tarde.")
    retrato = {k: ficha[k] for k in ("cor", "porque", "status", "motivo", "rx_dbm", "quedas_24h", "onu", "ponto")}
    retrato["caminho"] = ficha["caminho"]
    retrato["falha_coletiva"] = coletiva["code"] if coletiva else None
    estado = ESTADO_INICIAL[enc]
    with engine.begin() as conn:
        aid = conn.execute(text(
            "INSERT INTO atendimentos (provedor_id, cliente_id, aberto_por, canal, relato, retrato, sugestao, "
            "encaminhamento, justificativa, incident_id, estado, data_visita, turno) VALUES (:p, :c, :u, :ca, :r, "
            "CAST(:rt AS jsonb), :s, :e, :j, :i, :st, :dv, :t) RETURNING id"),
            {"p": provedor, "c": cliente_id, "u": usuario, "ca": canal, "r": _texto(corpo.get("relato"), "Relato"),
             "rt": _json(retrato), "s": sug, "e": enc, "j": just,
             "i": coletiva["id"] if enc == "vincular" else None, "st": estado, "dv": data, "t": turno}).scalar_one()
        _evento(conn, aid, usuario, f"Pedido registrado ({canal}). Conexão: {ficha['porque']}.")
        _evento(conn, aid, "sistema", f"Sugestão: {ENCAMINHAMENTOS[sug]}.")
        _evento(conn, aid, usuario, f"Encaminhado: {ENCAMINHAMENTOS[enc]}"
                + (f" (diferente da sugestão: {just})" if enc != sug else "")
                + (f", vinculado ao {coletiva['code']}" if enc == "vincular" else "")
                + (f", visita em {data.strftime('%d/%m/%Y')}" + (f" ({turno})" if turno else "") if data else ""))
        audit("atendimento_aberto", usuario, codigo(aid), f"cliente {ficha['codigo']}: {enc} (sugestão {sug})", ip, conn)
    return aid


def _json(v) -> str:
    import json
    return json.dumps(v, default=str, ensure_ascii=False)


def codigo(aid: int) -> str:
    return f"ATD-{aid:04d}"


def _carregar(conn, provedor: int, aid: int, travar: bool = False):
    return conn.execute(text(
        "SELECT a.*, c.codigo AS cliente FROM atendimentos a JOIN clientes c ON c.id = a.cliente_id "
        "WHERE a.id = :a AND a.provedor_id = :p" + (" FOR UPDATE OF a" if travar else "")),
        {"a": aid, "p": provedor}).one_or_none()


def _visivel(a, user) -> bool:
    """O técnico vê a fila de campo (visitas e escalados) e o que ele mesmo atendeu."""
    return user is None or user.role != "tecnico" or a.estado in ("visita", "escalado") or a.tecnico == user.username


def _dict(a, eventos=None) -> dict:
    d = {"id": a.id, "code": codigo(a.id), "cliente_id": a.cliente_id, "cliente": a.cliente, "aberto_por": a.aberto_por,
         "aberto_em": a.aberto_em, "canal": a.canal, "relato": a.relato, "retrato": a.retrato,
         "sugestao": a.sugestao, "encaminhamento": a.encaminhamento, "justificativa": a.justificativa,
         "incident_id": a.incident_id, "incident_code": f"INC-{a.incident_id:04d}" if a.incident_id else None,
         "estado": a.estado, "data_visita": a.data_visita, "turno": a.turno, "tecnico": a.tecnico,
         "diagnostico": a.diagnostico, "solucao": a.solucao, "cor_ao_fechar": a.cor_ao_fechar,
         "fechado_por": a.fechado_por, "fechado_em": a.fechado_em,
         "acertou": (IDEAL.get(a.diagnostico) == a.sugestao) if a.diagnostico in IDEAL else None}
    if eventos is not None:
        d["eventos"] = [{"at": e.at, "autor": e.autor, "descricao": e.descricao} for e in eventos]
    return d


def obter(engine: Engine, provedor: int, aid: int, user) -> dict:
    with engine.connect() as conn:
        a = _carregar(conn, provedor, aid)
        if a is None or not _visivel(a, user):
            raise LookupError("Atendimento não encontrado")
        eventos = conn.execute(text("SELECT at, autor, descricao FROM atendimento_eventos WHERE atendimento_id = :a "
                                    "ORDER BY id"), {"a": aid}).all()
    return _dict(a, eventos)


def listar(engine: Engine, provedor: int, user, estado: str | None = None, incident_id: int | None = None) -> list[dict]:
    sql = ("SELECT a.*, c.codigo AS cliente FROM atendimentos a JOIN clientes c ON c.id = a.cliente_id "
           "WHERE a.provedor_id = :p")
    args: dict = {"p": provedor}
    if estado == "abertos":
        sql += " AND a.estado IN ('remoto','orientacao','visita','vinculado','escalado')"
    elif estado:
        sql += " AND a.estado = :e"
        args["e"] = estado
    if incident_id is not None:
        sql += " AND a.incident_id = :i"
        args["i"] = incident_id
    with engine.connect() as conn:
        linhas = conn.execute(text(sql + " ORDER BY a.id DESC LIMIT 500"), args).all()
    return [_dict(a) for a in linhas if _visivel(a, user)]


def do_cliente(engine: Engine, provedor: int, cliente_id: int, user) -> list[dict]:
    with engine.connect() as conn:
        linhas = conn.execute(text(
            "SELECT a.*, c.codigo AS cliente FROM atendimentos a JOIN clientes c ON c.id = a.cliente_id "
            "WHERE a.provedor_id = :p AND a.cliente_id = :c ORDER BY a.id DESC LIMIT 20"),
            {"p": provedor, "c": cliente_id}).all()
    return [_dict(a) for a in linhas if _visivel(a, user)]


def _cor_atual(engine: Engine, provedor: int, cliente_id: int) -> tuple[str, str]:
    from .clientes import obter as obter_cliente
    c = obter_cliente(engine, provedor, cliente_id)
    return c["cor"], c["porque"]


def agir(engine: Engine, provedor: int, aid: int, acao: str, corpo: dict, user, ip: str | None = None) -> dict:
    """Ações sobre um atendimento aberto: visita, vincular, escalar, ausente, resolver, cancelar."""
    from .ficha import montar
    papel = user.role
    with engine.connect() as conn:
        a = _carregar(conn, provedor, aid)
    if a is None or not _visivel(a, user):
        raise LookupError("Atendimento não encontrado")
    if a.estado not in ABERTOS:
        raise AtendimentoInvalido("Este atendimento já foi encerrado.")
    permitido = {
        "visita": ("noc", "gestor"), "vincular": ("noc", "gestor"), "cancelar": ("noc", "gestor"),
        "escalar": ("noc", "gestor", "tecnico"), "ausente": ("noc", "gestor", "tecnico"),
        "assumir": ("tecnico",), "resolver": ("noc", "gestor", "tecnico"),
    }
    if acao not in permitido:
        raise AtendimentoInvalido("Ação desconhecida.")
    if papel not in permitido[acao]:
        raise PermissionError(acao)
    if papel == "tecnico" and a.estado not in ("visita", "escalado"):
        raise PermissionError(acao)
    nota = _texto(corpo.get("nota"), "Observação")
    sets: dict = {}
    eventos: list[str] = []
    aviso = None
    if acao == "visita":
        if a.estado == "visita":
            raise AtendimentoInvalido("O atendimento já está na fila de visitas.")
        data, turno = _data(corpo.get("data_visita")), corpo.get("turno") or None
        if turno is not None and turno not in TURNOS:
            raise AtendimentoInvalido("Turno inválido: manha ou tarde.")
        sets = {"estado": "visita", "data_visita": data, "turno": turno, "encaminhamento": "visita"}
        eventos.append("Encaminhado para visita da equipe de campo"
                       + (f" em {data.strftime('%d/%m/%Y')}" + (f" ({turno})" if turno else "") if data else ""))
    elif acao == "vincular":
        ficha = montar(engine, provedor, a.cliente_id, None)
        col = ficha["falha_coletiva"]
        if not col:
            raise AtendimentoInvalido("Não há falha de rede ativa no caminho deste cliente.")
        sets = {"estado": "vinculado", "incident_id": col["id"], "encaminhamento": "vincular"}
        eventos.append(f"Vinculado ao {col['code']} ({col['raiz']})")
    elif acao == "assumir":
        sets = {"tecnico": user.username}
        eventos.append(f"Visita assumida por {user.username}")
    elif acao == "ausente":
        if a.estado != "visita":
            raise AtendimentoInvalido("Só uma visita pode ficar com cliente ausente.")
        sets = {"data_visita": None, "turno": None}
        eventos.append("Cliente ausente na visita: reagendar")
    elif acao == "escalar":
        if not nota:
            raise AtendimentoInvalido("Descreva o que foi encontrado fora da casa do cliente (ex.: CTO sem sinal).")
        ficha = montar(engine, provedor, a.cliente_id, None)
        col = ficha["falha_coletiva"]
        if col:
            sets = {"estado": "vinculado", "incident_id": col["id"]}
            eventos.append(f"Escalado para a rede e vinculado ao {col['code']} ({col['raiz']}): {nota}")
        else:
            sets = {"estado": "escalado"}
            eventos.append(f"Escalado para a rede: {nota}")
            aviso = (f"{codigo(aid)} escalado para a rede",
                     f"{user.username} encontrou um problema fora da casa do cliente {a.cliente}: {nota}\n"
                     f"Caminho: {' → '.join(ficha['caminho'])}" + link(f"atendimento/{aid}"))
    elif acao == "cancelar":
        if not nota:
            raise AtendimentoInvalido("Informe o motivo do cancelamento.")
        sets = {"estado": "cancelado", "fechado_por": user.username}
        eventos.append(f"Cancelado: {nota}")
    elif acao == "resolver":
        diag = corpo.get("diagnostico")
        if diag not in DIAGNOSTICOS:
            raise AtendimentoInvalido("Informe o que foi encontrado (diagnóstico).")
        cor, porque = _cor_atual(engine, provedor, a.cliente_id)
        if cor != "verde" and not nota:
            raise AtendimentoInvalido(f"A conexão do cliente não está verde ({porque}). Para fechar assim, "
                                      "explique na observação.")
        sets = {"estado": "resolvido", "diagnostico": diag, "solucao": _texto(corpo.get("solucao"), "Solução"),
                "cor_ao_fechar": cor, "fechado_por": user.username}
        if papel == "tecnico" and not a.tecnico:
            sets["tecnico"] = user.username
        eventos.append(f"Resolvido: {DIAGNOSTICOS[diag]}" + (f". {sets['solucao']}" if sets["solucao"] else "")
                       + f". Conexão ao fechar: {porque}" + (f" ({nota})" if nota and cor != "verde" else ""))
    if nota and acao not in ("escalar", "cancelar", "resolver"):
        eventos.append(f"Observação: {nota}")
    with engine.begin() as conn:
        atual = _carregar(conn, provedor, aid, travar=True)
        if atual.estado != a.estado:
            raise AtendimentoInvalido("O atendimento mudou enquanto você editava. Abra de novo.")
        if sets:
            if sets.get("estado") in ("resolvido", "cancelado"):
                extra = ", fechado_em = now()"
            else:
                extra = ""
            conn.execute(text("UPDATE atendimentos SET " + ", ".join(f"{k} = :{k}" for k in sets) + extra
                              + " WHERE id = :id"), {**sets, "id": aid})
        for e in eventos:
            _evento(conn, aid, user.username, e)
        if aviso:
            enfileirar(conn, provedor, "atendimento_escalado", aviso[0], aviso[1])
        audit("atendimento_" + acao, user.username, codigo(aid), eventos[0] if eventos else None, ip, conn)
    return obter(engine, provedor, aid, user)


def fechar_vinculados_verdes(engine: Engine, provedor: int, incident_id: int, usuario: str,
                             ip: str | None = None) -> dict:
    """Ao fim de uma falha de rede: fecha em lote os pedidos vinculados cujo cliente voltou ao verde.
    Os que continuam com problema ficam abertos: o defeito deles era outro."""
    from .clientes import obter as obter_cliente
    with engine.connect() as conn:
        inc = conn.execute(text("SELECT status FROM incidents WHERE id = :i AND provedor_id = :p"),
                           {"i": incident_id, "p": provedor}).one_or_none()
        if inc is None:
            raise LookupError("Incidente não encontrado")
        vinc = conn.execute(text("SELECT id, cliente_id FROM atendimentos WHERE provedor_id = :p AND incident_id = :i "
                                 "AND estado = 'vinculado'"), {"p": provedor, "i": incident_id}).all()
    if inc.status in ("open", "in_progress", "waiting"):
        raise AtendimentoInvalido("A falha de rede ainda está ativa: feche os pedidos depois que ela for resolvida.")
    fechados, pendentes = [], []
    for v in vinc:
        c = obter_cliente(engine, provedor, v.cliente_id)
        (fechados if c["cor"] == "verde" else pendentes).append((v.id, c))
    with engine.begin() as conn:
        for aid, c in fechados:
            conn.execute(text("UPDATE atendimentos SET estado = 'resolvido', diagnostico = 'rede', cor_ao_fechar = 'verde', "
                              "fechado_por = :u, fechado_em = now(), solucao = 'Falha de rede resolvida' "
                              "WHERE id = :a AND estado = 'vinculado'"), {"u": usuario, "a": aid})
            _evento(conn, aid, usuario, f"Fechado em lote: a falha de rede acabou e a conexão voltou ao verde")
        for aid, c in pendentes:
            _evento(conn, aid, "sistema", f"A falha de rede acabou, mas a conexão continua {c['cor']} "
                                          f"({c['porque']}): o defeito deste cliente pode ser outro")
        if fechados:
            audit("atendimentos_lote", usuario, f"INC-{incident_id:04d}", f"{len(fechados)} fechados", ip, conn)
    return {"fechados": [codigo(a) for a, _ in fechados],
            "pendentes": [{"code": codigo(a), "cliente": c["codigo"], "cor": c["cor"], "porque": c["porque"]}
                          for a, c in pendentes]}


def metricas(engine: Engine, provedor: int) -> dict:
    """Sugerido × decidido × encontrado, nos atendimentos resolvidos com diagnóstico."""
    with engine.connect() as conn:
        linhas = conn.execute(text(
            "SELECT sugestao, encaminhamento, diagnostico, estado FROM atendimentos WHERE provedor_id = :p"),
            {"p": provedor}).all()
    total = len(linhas)
    abertos = sum(1 for r in linhas if r.estado in ABERTOS)
    concordou = sum(1 for r in linhas if r.sugestao == r.encaminhamento)
    avaliados = [r for r in linhas if r.estado == "resolvido" and r.diagnostico in IDEAL]
    acertos = sum(1 for r in avaliados if IDEAL[r.diagnostico] == r.sugestao)
    acertos_noc = sum(1 for r in avaliados if IDEAL[r.diagnostico] == r.encaminhamento)
    visitas = [r for r in avaliados if r.encaminhamento == "visita"]
    visitas_evitaveis = sum(1 for r in visitas if IDEAL[r.diagnostico] != "visita")
    pct = lambda a, b: round(a * 100 / b, 1) if b else None  # noqa: E731
    return {"total": total, "abertos": abertos, "avaliados": len(avaliados),
            "concordancia_noc": pct(concordou, total),
            "acerto_sugestao": pct(acertos, len(avaliados)), "acerto_final": pct(acertos_noc, len(avaliados)),
            "visitas": len(visitas), "visitas_evitaveis": visitas_evitaveis}
