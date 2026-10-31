import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Provedor(Base):
    """Provedor atendido pela plataforma (multi-tenant). Quem hospeda o ProvNOC é o da plataforma."""
    __tablename__ = "provedores"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(30), unique=True)
    nome: Mapped[str] = mapped_column(String(100))
    plataforma: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # destino dos avisos deste provedor (o bot e o servidor de e-mail são da plataforma, no .env)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(64))
    email_para: Mapped[str | None] = mapped_column(String(400))

    __table_args__ = (
        # um único provedor da plataforma
        Index("uq_provedores_plataforma", "plataforma", unique=True, postgresql_where=text("plataforma")),
    )


def _provedor() -> Mapped[int]:
    return mapped_column(ForeignKey("provedores.id"), index=True)


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provedor_id: Mapped[int] = _provedor()
    # o pai é do mesmo provedor (garantido pela chave estrangeira composta abaixo)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    # pai reserva (segundo uplink, anel): o equipamento só fica isolado se os dois pais caírem
    backup_parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    name: Mapped[str] = mapped_column(String(100))
    type: Mapped[str] = mapped_column(String(20))
    ip: Mapped[str | None] = mapped_column(INET)
    clients: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(10), default="up", server_default="up")
    status_since: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    fail_streak: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ok_streak: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    sim_fault: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    snmp_if_index: Mapped[int | None] = mapped_column(Integer)   # interface cujo estado o SNMP lê
    # interface monitorada caída com o equipamento no ar (com histerese, como o estado)
    if_caida: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    if_fail_streak: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    if_ok_streak: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    __table_args__ = (
        CheckConstraint("type IN ('router','pop','olt','cto','switch','radio')", name="ck_devices_type"),
        CheckConstraint("status IN ('up','down','unknown')", name="ck_devices_status"),
        CheckConstraint("clients >= 0", name="ck_devices_clients"),
        UniqueConstraint("provedor_id", "name", name="uq_devices_provedor_nome"),
        UniqueConstraint("id", "provedor_id", name="uq_devices_id_provedor"),
        ForeignKeyConstraint(["parent_id", "provedor_id"], ["devices.id", "devices.provedor_id"],
                             name="fk_devices_pai_mesmo_provedor"),
        ForeignKeyConstraint(["backup_parent_id", "provedor_id"], ["devices.id", "devices.provedor_id"],
                             name="fk_devices_reserva_mesmo_provedor"),
        CheckConstraint("backup_parent_id IS NULL OR (backup_parent_id <> id AND backup_parent_id "
                        "IS DISTINCT FROM parent_id)", name="ck_devices_reserva"),
    )


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    provedor_id: Mapped[int] = _provedor()
    root_device_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    status: Mapped[str] = mapped_column(String(15), default="open", server_default="open")
    priority: Mapped[str] = mapped_column(String(10))
    clients: Mapped[int] = mapped_column(Integer, default=0)
    suppressed_count: Mapped[int] = mapped_column(Integer, default=0)
    assigned_to: Mapped[str] = mapped_column(String(30), default="NOC", server_default="NOC")
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    merged_into_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"))
    # quantas vezes a mesma causa raiz caiu de novo logo depois de resolvida (oscilação)
    reaberturas: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # queda: a causa raiz está fora do ar; interface: está no ar, mas a interface monitorada caiu
    tipo: Mapped[str] = mapped_column(String(12), default="queda", server_default="queda")

    __table_args__ = (
        CheckConstraint(
            "status IN ('open','in_progress','waiting','resolved','closed','merged')",
            name="ck_incidents_status"),
        CheckConstraint("priority IN ('Crítica','Alta','Baixa')", name="ck_incidents_priority"),
        CheckConstraint("tipo IN ('queda','interface')", name="ck_incidents_tipo"),
        ForeignKeyConstraint(["root_device_id", "provedor_id"], ["devices.id", "devices.provedor_id"],
                             name="fk_incidents_raiz_mesmo_provedor"),
        # no máximo um incidente ativo por causa raiz (deduplicação garantida pelo banco)
        Index("uq_incidente_ativo_por_raiz", "root_device_id", unique=True,
              postgresql_where=text("status IN ('open','in_progress','waiting')")),
    )


class IncidentEvent(Base):
    __tablename__ = "incident_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    author: Mapped[str] = mapped_column(String(30), default="sistema", server_default="sistema")
    description: Mapped[str] = mapped_column(Text)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    provedor_id: Mapped[int] = _provedor()
    username: Mapped[str] = mapped_column(String(30), unique=True)   # único na plataforma: o login não pede o provedor
    name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(10))
    active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    session_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # logout incrementa
    # verificação em duas etapas (TOTP): segredo em base32; enquanto totp_ativo é falso,
    # o segredo é só a ativação em andamento
    totp_segredo: Mapped[str | None] = mapped_column(String(64))
    totp_ativo: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    totp_ultimo_passo: Mapped[int | None] = mapped_column(BigInteger)   # impede reusar um código
    totp_recuperacao: Mapped[list | None] = mapped_column(JSONB)        # hashes dos códigos de uso único

    __table_args__ = (
        CheckConstraint("role IN ('noc','tecnico','gestor')", name="ck_users_role"),
    )


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    username: Mapped[str | None] = mapped_column(String(30))
    # vazio em eventos sem dono (usuário inexistente, sistema): só a plataforma vê
    provedor_id: Mapped[int | None] = mapped_column(ForeignKey("provedores.id"))
    action: Mapped[str] = mapped_column(String(30))
    object: Mapped[str | None] = mapped_column(String(120))
    detail: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(String(45))

    # o limite de tentativas de login por IP conta as falhas recentes de um endereço
    __table_args__ = (Index("ix_audit_log_ip_action_at", "ip", "action", "at"),
                      Index("ix_audit_log_provedor_id", "provedor_id", "id"))


class Measurement(Base):
    __tablename__ = "measurements"

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ok: Mapped[bool]
    rtt_ms: Mapped[float | None] = mapped_column(Float)  # tempo de resposta do SNMP
    uptime_s: Mapped[int | None] = mapped_column(BigInteger)
    if_status: Mapped[int | None] = mapped_column(SmallInteger)  # ifOperStatus: 1 = up, 2 = down

    __table_args__ = (Index("ix_measurements_device_at", "device_id", "at"),)


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    kind: Mapped[str] = mapped_column(String(20), default="fora_do_ar", server_default="fora_do_ar")
    incident_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"), index=True)
    suppressed: Mapped[bool] = mapped_column(default=False, server_default=text("false"))

class Collector(Base):
    """Coletor remoto: roda na rede do provedor e envia as medições por HTTPS."""
    __tablename__ = "collectors"

    id: Mapped[int] = mapped_column(primary_key=True)
    provedor_id: Mapped[int] = _provedor()
    name: Mapped[str] = mapped_column(String(30))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # sha256 do token; o token não é guardado
    active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_ip: Mapped[str | None] = mapped_column(String(45))
    # quando o aviso de "sem sinal" foi enfileirado; volta a NULL quando o coletor volta
    alerta_sem_sinal_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("provedor_id", "name", name="uq_collectors_provedor_nome"),)


class TopologyImport(Base):
    """Uma importação de topologia gravada, com o antes e o depois de cada equipamento afetado."""
    __tablename__ = "topology_imports"

    id: Mapped[int] = mapped_column(primary_key=True)
    provedor_id: Mapped[int] = _provedor()
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    username: Mapped[str | None] = mapped_column(String(30))
    created: Mapped[int] = mapped_column(Integer, default=0)
    updated: Mapped[int] = mapped_column(Integer, default=0)
    # {nome: {"antes": {type, parent, ip, clients} ou null (criado), "depois": {...}}}
    changes: Mapped[dict] = mapped_column(JSONB)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    undone_by: Mapped[str | None] = mapped_column(String(30))


class Notificacao(Base):
    """Fila de avisos (Telegram, e-mail). Gravada na mesma transação do evento; o agendador envia
    depois, então uma rede lenta não atrasa a coleta e nada se perde se a API reiniciar."""
    __tablename__ = "notificacoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    provedor_id: Mapped[int] = _provedor()
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    tipo: Mapped[str] = mapped_column(String(30))
    titulo: Mapped[str] = mapped_column(String(200))
    texto: Mapped[str] = mapped_column(Text)
    # pendente, enviada, falhou (desistiu depois de várias tentativas) ou sem_canal
    estado: Mapped[str] = mapped_column(String(12), default="pendente", server_default="pendente", index=True)
    tentativas: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    canais: Mapped[dict | None] = mapped_column(JSONB)   # resultado por canal: {"telegram": "ok", ...}
    enviada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ultimo_erro: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("estado IN ('pendente','enviada','falhou','sem_canal')", name="ck_notificacoes_estado"),
    )


class LldpVizinho(Base):
    """O que um equipamento contou pelo LLDP na última leitura (uma linha por vizinho; uma linha
    com vizinho vazio quando ele não viu ninguém). Base da sugestão de topologia."""
    __tablename__ = "lldp_vizinhos"

    id: Mapped[int] = mapped_column(primary_key=True)
    provedor_id: Mapped[int] = _provedor()
    device_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    porta_local: Mapped[str] = mapped_column(String(64))
    vizinho: Mapped[str] = mapped_column(String(100))         # lldpRemSysName
    porta_vizinho: Mapped[str | None] = mapped_column(String(64))
    ip_vizinho: Mapped[str | None] = mapped_column(INET)
    origem: Mapped[str] = mapped_column(String(40))           # "local" ou "coletor <nome>"
    coletado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["device_id", "provedor_id"], ["devices.id", "devices.provedor_id"],
                             name="fk_lldp_equipamento_mesmo_provedor", ondelete="CASCADE"),
    )


class Manutencao(Base):
    """Janela de manutenção programada: o equipamento e tudo abaixo dele não abrem chamado."""
    __tablename__ = "manutencoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    provedor_id: Mapped[int] = _provedor()
    device_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fim: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    motivo: Mapped[str] = mapped_column(String(200))
    criada_por: Mapped[str] = mapped_column(String(30))
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    cancelada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelada_por: Mapped[str | None] = mapped_column(String(30))

    __table_args__ = (
        CheckConstraint("fim > inicio", name="ck_manutencoes_periodo"),
        ForeignKeyConstraint(["device_id", "provedor_id"], ["devices.id", "devices.provedor_id"],
                             name="fk_manutencoes_equipamento_mesmo_provedor", ondelete="CASCADE"),
    )
