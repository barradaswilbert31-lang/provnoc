"""Coletores remotos: registro, autenticação por token e recebimento dos lotes de medições.

O coletor roda dentro da rede do provedor e abre a conexão (HTTPS de saída). A plataforma
nunca entra na rede do provedor (documento técnico, seção 6.2, modelo A).
"""
import hashlib
import re
import secrets
from dataclasses import dataclass
from typing import Literal
from datetime import datetime, timedelta, timezone

from ipaddress import IPv4Address

from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from .collector import alvos, aplicar
from .locks import trava
from .provedores import principal

NOME_COLETOR = re.compile(r"[a-z0-9][a-z0-9._-]{2,29}")
PREFIXO = "pnc_"                          # facilita achar um token vazado em logs ou commits
TOLERANCIA_RELOGIO = timedelta(seconds=120)   # lote mais velho que isso não decide estado
SEM_SINAL_APOS = timedelta(seconds=180)       # 3 ciclos de 60 s sem lote = coletor sem sinal


class NomeInvalido(ValueError):
    pass


class NomeRepetido(ValueError):
    pass


class LoteForaDoTempo(ValueError):
    pass


@dataclass
class Coletor:
    id: int
    name: str
    provedor_id: int     # o coletor só mede e só atualiza os equipamentos do próprio provedor


# ---------- formato do lote (seção 11.1 do documento técnico) ----------
class Icmp(BaseModel):
    ok: bool
    rtt_ms: float | None = Field(None, ge=0, le=60000)


class Snmp(BaseModel):
    ok: bool
    rtt_ms: float | None = Field(None, ge=0, le=60000)
    uptime_s: int | None = Field(None, ge=0)
    if_status: int | None = Field(None, ge=1, le=7)   # ifOperStatus


class Item(BaseModel):
    device: str = Field(min_length=1, max_length=100)
    icmp: Icmp
    snmp: Snmp | None = None


class LeituraOnu(BaseModel):
    serie: str = Field(pattern=r"^[A-Z0-9]{8,16}$")
    status: Literal["online", "offline"]
    motivo: Literal["los", "dying_gasp", "desconhecido"] | None = None
    rx_dbm: float | None = Field(None, ge=-60, le=10)


class OltLida(BaseModel):
    """O que o coletor leu de uma OLT: as ONUs, ou ok falso se a OLT não respondeu."""
    olt: str = Field(min_length=1, max_length=100)
    ok: bool
    erro: str | None = Field(None, max_length=300)
    leituras: list[LeituraOnu] = Field(default_factory=list, max_length=10000)


class Wifi(BaseModel):
    banda: str = Field(max_length=20)
    ativo: bool


class LeituraCpe(BaseModel):
    serie: str = Field(pattern=r"^[A-Z0-9]{8,16}$")
    acs_id: str | None = Field(None, max_length=200)
    fabricante: str | None = Field(None, max_length=60)
    modelo: str | None = Field(None, max_length=60)
    firmware: str | None = Field(None, max_length=60)
    ultimo_contato: datetime | None = None
    uptime_s: int | None = Field(None, ge=0)
    wifi: list[Wifi] = Field(default_factory=list, max_length=8)
    aparelhos: int | None = Field(None, ge=0, le=1000)


class AcsLido(BaseModel):
    """O que o coletor leu do ACS (GenieACS) do provedor."""
    ok: bool
    erro: str | None = Field(None, max_length=300)
    leituras: list[LeituraCpe] = Field(default_factory=list, max_length=20000)


class TarefaFeita(BaseModel):
    id: int
    ok: bool
    resultado: str | None = Field(None, max_length=300)


class Lote(BaseModel):
    sent_at: datetime
    items: list[Item] = Field(default_factory=list, max_length=2000)
    onus: list[OltLida] = Field(default_factory=list, max_length=200)
    acs: AcsLido | None = None
    tarefas_acs: list[TarefaFeita] = Field(default_factory=list, max_length=100)


class VizinhoLldp(BaseModel):
    porta_local: str = Field(max_length=64)
    vizinho: str = Field(min_length=1, max_length=100)
    porta_vizinho: str | None = Field(None, max_length=64)
    ip_vizinho: IPv4Address | None = None


class EquipamentoLldp(BaseModel):
    device: str = Field(min_length=1, max_length=100)
    vizinhos: list[VizinhoLldp] = Field(default_factory=list, max_length=200)


class LoteLldp(BaseModel):
    """O que o coletor leu pelo LLDP em cada equipamento (seção 6.7 do documento técnico)."""
    sent_at: datetime
    equipamentos: list[EquipamentoLldp] = Field(default_factory=list, max_length=2000)


def receber_lldp(engine: Engine, coletor: "Coletor", lote: LoteLldp) -> dict:
    from .lldp import gravar
    leituras = {e.device: [{**v.model_dump(), "ip_vizinho": str(v.ip_vizinho) if v.ip_vizinho else None}
                           for v in e.vizinhos] for e in lote.equipamentos}
    gravados, ignorados = gravar(engine, coletor.provedor_id, leituras, f"coletor {coletor.name}")
    return {"gravados": gravados, "ignorados": ignorados[:50]}


# ---------- tokens ----------
def hash_token(token: str) -> str:
    # O token tem 256 bits aleatórios: um sha256 basta (não é senha escolhida por pessoa,
    # então scrypt não acrescenta proteção e deixaria cada lote lento).
    return hashlib.sha256(token.encode()).hexdigest()


def registrar(engine: Engine, nome: str, provedor: int | None = None) -> tuple[int, str]:
    """Cria o coletor do provedor e devolve (id, token). O token só existe aqui: o banco guarda o hash."""
    if not NOME_COLETOR.fullmatch(nome):
        raise NomeInvalido("Nome inválido: use 3 a 30 caracteres entre a-z, 0-9, ponto, _ e -")
    token = PREFIXO + secrets.token_urlsafe(32)
    try:
        with engine.begin() as conn:
            cid = conn.execute(text(
                "INSERT INTO collectors (provedor_id, name, token_hash) VALUES (:p, :n, :h) RETURNING id"),
                {"p": provedor or principal(conn), "n": nome, "h": hash_token(token)}).scalar_one()
    except IntegrityError:
        raise NomeRepetido("Já existe um coletor com esse nome")
    return cid, token


def autenticar(engine: Engine, token: str) -> Coletor | None:
    if not token.startswith(PREFIXO) or len(token) > 100:
        return None
    with engine.connect() as conn:
        r = conn.execute(text("SELECT c.id, c.name, c.provedor_id FROM collectors c "
                              "JOIN provedores p ON p.id = c.provedor_id "
                              "WHERE c.token_hash = :h AND c.active AND p.ativo"),
                         {"h": hash_token(token)}).one_or_none()
    return Coletor(r.id, r.name, r.provedor_id) if r else None


def revogar(engine: Engine, cid: int, provedor: int | None = None) -> str | None:
    """Desativa o coletor (o token deixa de valer na hora). Devolve o nome, ou None se não existe
    (ou é de outro provedor)."""
    with engine.begin() as conn:
        return conn.execute(text(
            "UPDATE collectors SET active = false, revoked_at = coalesce(revoked_at, now()) "
            "WHERE id = :i AND provedor_id = :p RETURNING name"),
            {"i": cid, "p": provedor or principal(conn)}).scalar_one_or_none()


def listar(engine: Engine, provedor: int | None = None) -> list[dict]:
    agora = datetime.now(timezone.utc)
    with engine.connect() as conn:
        linhas = conn.execute(text(
            "SELECT id, name, active, created_at, revoked_at, last_seen_at, last_ip "
            "FROM collectors WHERE provedor_id = :p ORDER BY name"), {"p": provedor or principal(conn)}).all()
    saida = []
    for r in linhas:
        if not r.active:
            situacao = "revogado"
        elif r.last_seen_at is None:
            situacao = "nunca_enviou"
        elif agora - r.last_seen_at > SEM_SINAL_APOS:
            situacao = "sem_sinal"   # alerta sobre a coleta, e não sobre a rede
        else:
            situacao = "ok"
        saida.append({"id": r.id, "nome": r.name, "situacao": situacao,
                      "criado_em": r.created_at, "revogado_em": r.revoked_at,
                      "ultimo_sinal": r.last_seen_at, "ultimo_ip": r.last_ip})
    return saida


# ---------- configuração e lotes ----------
def configuracao(engine: Engine, intervalo: int, provedor: int | None = None) -> dict:
    """O que o coletor deve medir: só equipamentos do provedor com IP (CTOs são passivas), e as
    OLTs cujas ONUs ele lê (adaptador SNMP), com os números de série das ONUs cadastradas."""
    return {"intervalo": intervalo,
            "alvos": [{"name": a["name"], "ip": a["ip"], "if_index": a["if_index"]}
                      for a in alvos(engine, provedor) if a["ip"]],
            "olts": olts_do_coletor(engine, provedor), **acs_do_coletor(engine, provedor)}


def acs_do_coletor(engine: Engine, provedor: int | None) -> dict:
    """Se o ACS do provedor é um GenieACS que a plataforma não alcança (sem ACS_URL no .env), o
    coletor lê os roteadores e executa os pedidos de reinício."""
    from . import acs
    from .config import settings
    with engine.connect() as conn:
        p = provedor or principal(conn)
        if acs.modo_do_provedor(conn, p) != "genieacs" or settings.acs_url:
            return {}
        series = conn.execute(text("SELECT numero_serie FROM onus WHERE provedor_id = :p ORDER BY 1"), {"p": p}).scalars().all()
        return {"acs": {"series": series}, "tarefas_acs": acs.pendentes(conn, p)}


def olts_do_coletor(engine: Engine, provedor: int | None) -> list[dict]:
    from .acesso import olt_de
    from .adaptadores import ADAPTADORES
    from .repository import load_rede
    with engine.connect() as conn:
        p = provedor or principal(conn)
        olts = {r.name: r for r in conn.execute(text(
            "SELECT name, host(ip) AS ip, adaptador FROM devices WHERE provedor_id = :p AND type = 'olt' "
            "AND ip IS NOT NULL AND adaptador IS NOT NULL ORDER BY name"), {"p": p})
            if getattr(ADAPTADORES.get(r.adaptador), "remoto", False)}
        if not olts:
            return []
        onus = conn.execute(text("SELECT o.numero_serie, d.name AS ponto FROM onus o JOIN devices d ON d.id = o.device_id "
                                 "WHERE o.provedor_id = :p ORDER BY o.numero_serie"), {"p": p}).all()
    rede = load_rede(engine, p)
    series: dict[str, list[str]] = {n: [] for n in olts}
    for o in onus:
        dono = olt_de(rede, o.ponto)
        if dono in series:
            series[dono].append(o.numero_serie)
    return [{"nome": n, "ip": r.ip, "adaptador": r.adaptador, "onus": series[n]} for n, r in olts.items()]


def _sinal(engine: Engine, coletor: Coletor, ip: str | None) -> None:
    with engine.begin() as conn:
        conn.execute(text("UPDATE collectors SET last_seen_at = now(), last_ip = :ip WHERE id = :i"),
                     {"ip": ip, "i": coletor.id})


def receber(engine: Engine, coletor: Coletor, lote: Lote, ip: str | None) -> dict:
    """Registra o sinal do coletor e aplica o lote como um ciclo de coleta.

    Lote vazio é só sinal de vida (heartbeat). Equipamentos desconhecidos ou sem IP são ignorados.
    """
    sent_at = lote.sent_at if lote.sent_at.tzinfo else lote.sent_at.replace(tzinfo=timezone.utc)
    if abs(datetime.now(timezone.utc) - sent_at) > TOLERANCIA_RELOGIO:
        # Lote atrasado (fila depois de queda de rede) ou relógio errado: aplicar agora
        # mudaria estados com base em dados velhos.
        raise LoteForaDoTempo("sent_at fora da tolerância de 120 s: confira o relógio do coletor")
    _sinal(engine, coletor, ip)
    if not lote.items:
        return {"aplicado": False, "motivo": "sinal de vida", "ignorados": []}

    todos = alvos(engine, coletor.provedor_id)
    com_ip = {a["name"] for a in todos if a["ip"]}
    diretos: dict[str, bool] = {}
    amostras: dict[str, dict] = {}
    ignorados = []
    for it in lote.items:
        if it.device not in com_ip:
            ignorados.append(it.device)
            continue
        snmp_ok = bool(it.snmp and it.snmp.ok)
        diretos[it.device] = it.icmp.ok or snmp_ok
        if snmp_ok:
            amostras[it.device] = {"rtt_ms": it.snmp.rtt_ms, "uptime_s": it.snmp.uptime_s,
                                   "if_status": it.snmp.if_status}

    from . import acs
    from .adaptadores import LeituraOnu as Leitura
    onus = {o.olt: ([Leitura(x.serie, x.status, x.motivo, x.rx_dbm) for x in o.leituras] if o.ok else None)
            for o in lote.onus}
    acs_remoto = None
    if lote.acs is not None:
        acs_remoto = {"ok": lote.acs.ok, "erro": lote.acs.erro, "leituras": [
            acs.LeituraCpe(**{**x.model_dump(), "wifi": [w.model_dump() for w in x.wifi]}) for x in lote.acs.leituras]}
    for t in lote.tarefas_acs:
        acs.concluir(engine, t.id, t.ok, t.resultado, coletor.provedor_id)
    with trava(engine, "ciclo") as consegui:
        if not consegui:
            return {"aplicado": False, "motivo": "outro ciclo em andamento", "ignorados": ignorados}
        mudancas = aplicar(engine, diretos, amostras, todos, coletor.provedor_id, onus, acs_remoto)
    return {"aplicado": True, "mudancas": mudancas, "ignorados": ignorados[:50]}
