import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("devices.id"), index=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    type: Mapped[str] = mapped_column(String(20))
    ip: Mapped[str | None] = mapped_column(INET)
    clients: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(10), default="up", server_default="up")
    status_since: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    fail_streak: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ok_streak: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    sim_fault: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    snmp_if_index: Mapped[int | None] = mapped_column(Integer)   # interface cujo estado o SNMP lê

    __table_args__ = (
        CheckConstraint("type IN ('router','pop','olt','cto','switch','radio')", name="ck_devices_type"),
        CheckConstraint("status IN ('up','down','unknown')", name="ck_devices_status"),
        CheckConstraint("clients >= 0", name="ck_devices_clients"),
    )


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    root_device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devices.id"), index=True)
    status: Mapped[str] = mapped_column(String(15), default="open", server_default="open")
    priority: Mapped[str] = mapped_column(String(10))
    clients: Mapped[int] = mapped_column(Integer, default=0)
    suppressed_count: Mapped[int] = mapped_column(Integer, default=0)
    assigned_to: Mapped[str] = mapped_column(String(30), default="NOC", server_default="NOC")
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    merged_into_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"))

    __table_args__ = (
        CheckConstraint(
            "status IN ('open','in_progress','waiting','resolved','closed','merged')",
            name="ck_incidents_status"),
        CheckConstraint("priority IN ('Crítica','Alta','Baixa')", name="ck_incidents_priority"),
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
    username: Mapped[str] = mapped_column(String(30), unique=True)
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
    action: Mapped[str] = mapped_column(String(30))
    object: Mapped[str | None] = mapped_column(String(120))
    detail: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(String(45))

    # o limite de tentativas de login por IP conta as falhas recentes de um endereço
    __table_args__ = (Index("ix_audit_log_ip_action_at", "ip", "action", "at"),)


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
    name: Mapped[str] = mapped_column(String(30), unique=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # sha256 do token; o token não é guardado
    active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_ip: Mapped[str | None] = mapped_column(String(45))
    # quando o aviso de "sem sinal" foi enfileirado; volta a NULL quando o coletor volta
    alerta_sem_sinal_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TopologyImport(Base):
    """Uma importação de topologia gravada, com o antes e o depois de cada equipamento afetado."""
    __tablename__ = "topology_imports"

    id: Mapped[int] = mapped_column(primary_key=True)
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
