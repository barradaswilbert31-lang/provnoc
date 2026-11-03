"""Rotas da rede de acesso: cadastro de clientes, ONUs, ficha do cliente e configuração."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

from . import clientes
from .auth import Usuario, audit, exigir, ip_de, usuario_atual
from .db import engine

router = APIRouter()
EDITA = ("noc", "gestor")


class CadastroCliente(BaseModel):
    codigo: str = Field(max_length=40)
    onu: str | None = Field(None, max_length=40)
    ponto: str | None = Field(None, max_length=100)
    plano: str | None = Field(None, max_length=60)
    situacao: str = Field("ativo", max_length=10)
    modelo: str | None = Field(None, max_length=40)


class ImportacaoClientes(BaseModel):
    csv: str = Field(max_length=clientes.MAX_CARACTERES)
    aplicar: bool = False


def _erro(e: Exception):
    if isinstance(e, LookupError):
        raise HTTPException(404, str(e).strip("'"))
    raise HTTPException(422, str(e))


@router.get("/clientes")
def listar_clientes(q: str | None = Query(None, max_length=60), situacao: str | None = None,
                    cor: str | None = None, ponto: str | None = Query(None, max_length=100),
                    limite: int = Query(clientes.MAX_LISTA, ge=1, le=5000), user: Usuario = Depends(usuario_atual)):
    return clientes.listar(engine, user.provedor_id, q, situacao, cor, ponto, limite)


@router.get("/clientes/pontos")
def pontos_de_ligacao(user: Usuario = Depends(usuario_atual)):
    """CTOs e portas PON onde uma ONU pode ser ligada."""
    with engine.connect() as conn:
        return [{"nome": n, "tipo": t} for n, t in clientes.pontos(conn, user.provedor_id).items()]


@router.post("/clientes", status_code=201)
def criar_cliente(body: CadastroCliente, request: Request, user: Usuario = Depends(exigir(*EDITA))):
    try:
        cid = clientes.criar(engine, user.provedor_id, body.model_dump(), user.username, ip_de(request))
    except clientes.ClienteInvalido as e:
        _erro(e)
    return clientes.obter(engine, user.provedor_id, cid)


@router.put("/clientes/{cliente_id}")
def editar_cliente(cliente_id: int, body: CadastroCliente, request: Request,
                   user: Usuario = Depends(exigir(*EDITA))):
    try:
        clientes.editar(engine, user.provedor_id, cliente_id, body.model_dump(), user.username, ip_de(request))
    except (clientes.ClienteInvalido, LookupError) as e:
        _erro(e)
    return clientes.obter(engine, user.provedor_id, cliente_id)


@router.post("/clientes/importar")
def importar_clientes(body: ImportacaoClientes, request: Request, user: Usuario = Depends(exigir(*EDITA))):
    try:
        return clientes.importar(engine, user.provedor_id, body.csv, user.username, body.aplicar, ip_de(request))
    except clientes.ClienteInvalido as e:
        _erro(e)


@router.post("/clientes/recontar")
def recontar_clientes(request: Request, user: Usuario = Depends(exigir(*EDITA))):
    return clientes.recontar(engine, user.provedor_id, user.username, ip_de(request))


@router.get("/clientes/{cliente_id}")
def ficha_do_cliente(cliente_id: int, user: Usuario = Depends(usuario_atual)):
    from . import ficha
    try:
        return ficha.montar(engine, user.provedor_id, cliente_id, user)
    except LookupError as e:
        _erro(e)


# ---------- configuração da rede de acesso ----------
class Limites(BaseModel):
    bom: float = Field(ge=-40, le=0)
    minimo: float = Field(ge=-40, le=0)
    maximo: float = Field(ge=-40, le=10)
    quedas_amarelo: int = Field(ge=1, le=100)


class Adaptador(BaseModel):
    adaptador: str | None = Field(None, max_length=20)


@router.get("/acesso/config")
def configuracao_do_acesso(user: Usuario = Depends(exigir(*EDITA))):
    from .adaptadores import ADAPTADORES
    with engine.connect() as conn:
        lim = conn.execute(text("SELECT onu_rx_bom, onu_rx_min, onu_rx_max, onu_quedas_amarelo FROM provedores "
                                "WHERE id = :p"), {"p": user.provedor_id}).one()
        olts = conn.execute(text(
            "SELECT name, adaptador, status FROM devices WHERE provedor_id = :p AND type = 'olt' ORDER BY name"),
            {"p": user.provedor_id}).all()
    from . import acs
    from .config import settings
    with engine.connect() as conn:
        modo_acs = acs.modo_do_provedor(conn, user.provedor_id)
    return {"limites": {"bom": lim.onu_rx_bom, "minimo": lim.onu_rx_min, "maximo": lim.onu_rx_max,
                        "quedas_amarelo": lim.onu_quedas_amarelo},
            "acs": modo_acs, "acs_modos": acs.MODOS,
            "acs_onde": "plataforma" if modo_acs != "genieacs" or settings.acs_url else "coletor",
            "adaptadores": {k: a.descricao for k, a in ADAPTADORES.items()},
            "olts": [{"nome": o.name, "adaptador": o.adaptador, "status": o.status} for o in olts]}


@router.put("/acesso/limites")
def definir_limites(body: Limites, request: Request, user: Usuario = Depends(exigir("gestor"))):
    if not body.minimo < body.bom < body.maximo:
        raise HTTPException(422, "Os limites precisam seguir: mínimo < bom < máximo (ex.: -27 < -25 < -8).")
    with engine.begin() as conn:
        conn.execute(text("UPDATE provedores SET onu_rx_bom = :b, onu_rx_min = :mi, onu_rx_max = :ma, "
                          "onu_quedas_amarelo = :q WHERE id = :p"),
                     {"b": body.bom, "mi": body.minimo, "ma": body.maximo, "q": body.quedas_amarelo,
                      "p": user.provedor_id})
        audit("limites_sinal", user.username, "provedor",
              f"bom {body.bom}, mínimo {body.minimo}, máximo {body.maximo}, quedas {body.quedas_amarelo}",
              ip_de(request), conn)
    return configuracao_do_acesso(user)


@router.put("/acesso/olts/{nome}")
def definir_adaptador(nome: str, body: Adaptador, request: Request, user: Usuario = Depends(exigir("gestor"))):
    from .adaptadores import ADAPTADORES
    valor = (body.adaptador or "").strip() or None
    if valor is not None and valor not in ADAPTADORES:
        raise HTTPException(422, "Adaptador desconhecido: use " + ", ".join(ADAPTADORES))
    with engine.begin() as conn:
        n = conn.execute(text("UPDATE devices SET adaptador = :a WHERE provedor_id = :p AND name = :n AND type = 'olt'"),
                         {"a": valor, "p": user.provedor_id, "n": nome}).rowcount
        if not n:
            raise HTTPException(404, "OLT não encontrada")
        audit("olt_adaptador", user.username, nome, valor or "sem leitura de ONUs", ip_de(request), conn)
    return configuracao_do_acesso(user)


@router.get("/acesso/resumo")
def resumo_do_acesso(user: Usuario = Depends(usuario_atual)):
    from . import acesso
    from .repository import load_rede
    rede = load_rede(engine, user.provedor_id)
    with engine.connect() as conn:
        return acesso.resumo(conn, user.provedor_id, rede)


# ---------- atendimento ----------
class NovoAtendimento(BaseModel):
    canal: str = Field("telefone", max_length=10)
    relato: str | None = Field(None, max_length=300)
    encaminhamento: str | None = Field(None, max_length=16)
    justificativa: str | None = Field(None, max_length=300)
    data_visita: str | None = Field(None, max_length=10)
    turno: str | None = Field(None, max_length=5)


class AcaoAtendimento(BaseModel):
    nota: str | None = Field(None, max_length=300)
    diagnostico: str | None = Field(None, max_length=16)
    solucao: str | None = Field(None, max_length=300)
    data_visita: str | None = Field(None, max_length=10)
    turno: str | None = Field(None, max_length=5)


def _negado(request: Request, user: Usuario, motivo: str):
    audit("acesso_negado", user.username, request.url.path, motivo, ip_de(request))
    raise HTTPException(403, "Perfil sem permissão para esta ação")


@router.post("/clientes/{cliente_id}/atendimentos", status_code=201)
def abrir_atendimento(cliente_id: int, body: NovoAtendimento, request: Request,
                      user: Usuario = Depends(exigir(*EDITA))):
    from . import atendimento
    try:
        aid = atendimento.abrir(engine, user.provedor_id, cliente_id, body.model_dump(), user.username, ip_de(request))
    except (atendimento.AtendimentoInvalido, LookupError) as e:
        _erro(e)
    return atendimento.obter(engine, user.provedor_id, aid, user)


@router.get("/atendimentos")
def listar_atendimentos(estado: str | None = Query(None, max_length=12), user: Usuario = Depends(usuario_atual)):
    from . import atendimento
    return atendimento.listar(engine, user.provedor_id, user, estado)


@router.get("/atendimentos/metricas")
def metricas_de_atendimento(user: Usuario = Depends(exigir(*EDITA))):
    from . import atendimento
    return atendimento.metricas(engine, user.provedor_id)


@router.get("/atendimentos/{aid}")
def detalhe_do_atendimento(aid: int, user: Usuario = Depends(usuario_atual)):
    from . import atendimento
    try:
        return atendimento.obter(engine, user.provedor_id, aid, user)
    except LookupError as e:
        _erro(e)


@router.post("/atendimentos/{aid}/{acao}")
def agir_no_atendimento(aid: int, acao: str, body: AcaoAtendimento, request: Request,
                        user: Usuario = Depends(usuario_atual)):
    from . import atendimento
    try:
        return atendimento.agir(engine, user.provedor_id, aid, acao, body.model_dump(), user, ip_de(request))
    except PermissionError:
        _negado(request, user, f"atendimento: {acao}")
    except (atendimento.AtendimentoInvalido, LookupError) as e:
        _erro(e)


@router.get("/incidents/{incident_id}/atendimentos")
def atendimentos_do_incidente(incident_id: int, user: Usuario = Depends(usuario_atual)):
    from . import atendimento
    return atendimento.listar(engine, user.provedor_id, user, incident_id=incident_id)


@router.post("/incidents/{incident_id}/atendimentos/fechar-verdes")
def fechar_atendimentos_verdes(incident_id: int, request: Request, user: Usuario = Depends(exigir(*EDITA))):
    from . import atendimento
    try:
        return atendimento.fechar_vinculados_verdes(engine, user.provedor_id, incident_id, user.username,
                                                    ip_de(request))
    except (atendimento.AtendimentoInvalido, LookupError) as e:
        _erro(e)


# ---------- simulação da rede de acesso (laboratório) ----------
SIM_ONU = {"los": ("los", None), "energia": ("dying_gasp", None), "atenuar": (None, 7.0), "normal": (None, 0.0)}
SIM_PONTO = {"energia": ("dying_gasp", None), "atenuar": (None, 8.0), "normal": (None, 0.0)}


def _sim_ok(request: Request, user: Usuario):
    from .config import settings
    if not settings.enable_simulation:
        raise HTTPException(404, "Simulação desativada neste ambiente")
    if user.role != "noc":
        _negado(request, user, "simulação")


@router.post("/simulate/onu/{cliente_id}/{acao}")
def simular_onu(cliente_id: int, acao: str, request: Request, user: Usuario = Depends(usuario_atual)):
    """los: fibra ou conector; energia: dying gasp; atenuar: sinal 7 dB pior; normal: volta tudo."""
    _sim_ok(request, user)
    if acao not in SIM_ONU:
        raise HTTPException(422, "Ação: los, energia, atenuar ou normal")
    falha, aten = SIM_ONU[acao]
    with engine.begin() as conn:
        n = conn.execute(text(
            "UPDATE onus SET sim_falha = :f, sim_atenuacao = coalesce(CAST(:a AS float8), sim_atenuacao) "
            "WHERE cliente_id = :c AND provedor_id = :p"),
            {"f": falha, "a": aten, "c": cliente_id, "p": user.provedor_id}).rowcount
        if not n:
            raise HTTPException(404, "Cliente sem ONU cadastrada")
        audit("simulacao_onu", user.username, f"cliente {cliente_id}", acao, ip_de(request), conn)
    return {"ok": True, "acao": acao}


@router.post("/simulate/ponto/{nome}/{acao}")
def simular_ponto(nome: str, acao: str, request: Request, user: Usuario = Depends(usuario_atual)):
    """Todas as ONUs abaixo de um equipamento: energia (falta de luz no bairro), atenuar (splitter
    ou fibra degradando) ou normal. A fibra rompida é a falha comum da topologia."""
    _sim_ok(request, user)
    if acao not in SIM_PONTO:
        raise HTTPException(422, "Ação: energia, atenuar ou normal")
    from .clientes import _subarvore
    from .repository import load_rede
    rede = load_rede(engine, user.provedor_id)
    if nome not in rede:
        raise HTTPException(404, "Equipamento não encontrado")
    falha, aten = SIM_PONTO[acao]
    with engine.begin() as conn:
        n = conn.execute(text(
            "UPDATE onus o SET sim_falha = :f, sim_atenuacao = coalesce(CAST(:a AS float8), o.sim_atenuacao) "
            "FROM devices d WHERE d.id = o.device_id AND o.provedor_id = :p AND d.name = ANY(CAST(:n AS text[]))"),
            {"f": falha, "a": aten, "p": user.provedor_id, "n": sorted(_subarvore(rede, nome))}).rowcount
        audit("simulacao_ponto", user.username, nome, f"{acao} em {n} ONUs", ip_de(request), conn)
    return {"ok": True, "acao": acao, "onus": n}



# ---------- roteadores dos clientes (TR-069) ----------
class ModoAcs(BaseModel):
    acs: str | None = Field(None, max_length=12)


@router.put("/acesso/acs")
def definir_acs(body: ModoAcs, request: Request, user: Usuario = Depends(exigir("gestor"))):
    from . import acs
    valor = (body.acs or "").strip() or None
    if valor is not None and valor not in acs.MODOS:
        raise HTTPException(422, "Gerência dos roteadores: simulado, genieacs ou vazio")
    with engine.begin() as conn:
        conn.execute(text("UPDATE provedores SET acs = :a WHERE id = :p"), {"a": valor, "p": user.provedor_id})
        audit("acs_configurado", user.username, "provedor", valor or "sem gerência TR-069", ip_de(request), conn)
    return configuracao_do_acesso(user)


@router.post("/clientes/{cliente_id}/roteador/reiniciar")
def reiniciar_roteador(cliente_id: int, request: Request, user: Usuario = Depends(exigir(*EDITA))):
    from . import acs
    try:
        return acs.reiniciar(engine, user.provedor_id, cliente_id, user.username, ip_de(request))
    except LookupError as e:
        raise HTTPException(409 if "pendente" in str(e) else 422, str(e).strip("'"))


SIM_ROTEADOR = {"sem_contato": ("sim_sem_contato", True), "wifi_desligado": ("sim_wifi_desligado", True)}


@router.post("/simulate/roteador/{cliente_id}/{acao}")
def simular_roteador(cliente_id: int, acao: str, request: Request, user: Usuario = Depends(usuario_atual)):
    """sem_contato: o roteador para de falar com o ACS; wifi_desligado: as redes Wi-Fi desligam;
    normal: volta tudo."""
    _sim_ok(request, user)
    if acao not in ("sem_contato", "wifi_desligado", "normal"):
        raise HTTPException(422, "Ação: sem_contato, wifi_desligado ou normal")
    sets = ("sim_sem_contato = false, sim_wifi_desligado = false" if acao == "normal"
            else f"{SIM_ROTEADOR[acao][0]} = true")
    with engine.begin() as conn:
        n = conn.execute(text(f"UPDATE cpes SET {sets} FROM onus o WHERE o.id = cpes.onu_id AND o.cliente_id = :c "
                              "AND o.provedor_id = :p"), {"c": cliente_id, "p": user.provedor_id}).rowcount
        if not n:
            raise HTTPException(404, "O ACS ainda não conhece o roteador deste cliente")
        if acao == "sem_contato":            # o último contato fica para trás, como se fizesse dias
            conn.execute(text("UPDATE cpes SET ultimo_contato = now() - interval '2 days' FROM onus o "
                              "WHERE o.id = cpes.onu_id AND o.cliente_id = :c"), {"c": cliente_id})
        audit("simulacao_roteador", user.username, f"cliente {cliente_id}", acao, ip_de(request), conn)
    return {"ok": True, "acao": acao}
