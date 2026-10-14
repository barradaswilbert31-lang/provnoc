import uuid
from datetime import datetime

from sqlalchemy import (CheckConstraint, DateTime, ForeignKey, Index, Integer,
                        String, Text, func, text)
from sqlalchemy.dialects.postgresql import INET, UUID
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