"""Carrega a rede simulada no provedor da plataforma: 1 backbone, 2 POPs, 3 OLTs, 12 CTOs, 800 clientes."""
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
engine = create_engine(os.environ["DATABASE_URL"])

CTO_CLIENTES = [65, 70, 60, 55, 60, 62, 58, 60, 75, 80, 70, 85]

# (nome, tipo, pai, ip, clientes) -- clientes só nas folhas (CTOs)
REDE = [
    ("Backbone", "router", None, "10.20.0.1", 0),
    ("POP-A", "pop", "Backbone", "10.20.0.2", 0),
    ("POP-B", "pop", "Backbone", "10.20.0.3", 0),
    ("OLT-01", "olt", "POP-A", "10.20.0.11", 0),
    ("OLT-02", "olt", "POP-A", "10.20.0.12", 0),
    ("OLT-03", "olt", "POP-B", "10.20.0.13", 0),
]
pais_cto = ["OLT-01"] * 4 + ["OLT-02"] * 4 + ["OLT-03"] * 4
for i, (pai, cl) in enumerate(zip(pais_cto, CTO_CLIENTES), start=1):
    REDE.append((f"CTO-{i:02d}", "cto", pai, None, cl))

INSERIR = text(
    "INSERT INTO devices (id, provedor_id, parent_id, name, type, ip, clients) "
    "VALUES (CAST(:id AS uuid), (SELECT id FROM provedores WHERE plataforma), CAST(:parent AS uuid), "
    ":name, :type, CAST(:ip AS inet), :clients)"
)

IMPACTO = text("""
WITH RECURSIVE sub AS (
  SELECT id, clients FROM devices WHERE name = :nome AND provedor_id = (SELECT id FROM provedores WHERE plataforma)
  UNION ALL
  SELECT d.id, d.clients FROM devices d JOIN sub s ON d.parent_id = s.id
)
SELECT count(*), coalesce(sum(clients), 0) FROM sub
""")

ids = {}
with engine.begin() as conn:
    # só a rede da plataforma; apaga também os incidentes, medições e alertas dela
    plataforma = "(SELECT id FROM provedores WHERE plataforma)"
    conn.execute(text(f"DELETE FROM alerts WHERE device_id IN (SELECT id FROM devices WHERE provedor_id = {plataforma})"))
    conn.execute(text(f"DELETE FROM incident_events WHERE incident_id IN (SELECT id FROM incidents WHERE provedor_id = {plataforma})"))
    conn.execute(text(f"UPDATE incidents SET merged_into_id = NULL WHERE provedor_id = {plataforma}"))
    conn.execute(text(f"DELETE FROM incidents WHERE provedor_id = {plataforma}"))
    conn.execute(text(f"UPDATE devices SET parent_id = NULL WHERE provedor_id = {plataforma}"))
    conn.execute(text(f"DELETE FROM devices WHERE provedor_id = {plataforma}"))
    for nome, tipo, pai, ip, clientes in REDE:
        ids[nome] = str(uuid.uuid4())
        conn.execute(INSERIR, {
            "id": ids[nome], "parent": ids[pai] if pai else None,
            "name": nome, "type": tipo, "ip": ip, "clients": clientes,
        })

with engine.connect() as conn:
    for nome in ["OLT-02", "POP-A", "Backbone"]:
        eq, cl = conn.execute(IMPACTO, {"nome": nome}).one()
        print(f"{nome}: {eq} equipamentos (contando ele mesmo), {cl} clientes")