"""Provedor de demonstração da rede de acesso (FTTH), para a apresentação.

Cria um provedor separado ("demo-ftth"), com a rede do plano: 2 OLTs, 4 portas PON em cada,
2 CTOs por porta e 15 ONUs por CTO (240 clientes), lidas pelo simulador de OLT. Fica isolado
do provedor da plataforma (onde rodam os testes) e não tem destino de avisos: nada sai para o
Telegram ou o e-mail.
"""
import random
import secrets

from sqlalchemy import text
from sqlalchemy.engine import Engine

from . import provedores
from .auth import audit
from .security import hash_password

SLUG = "demo-ftth"
NOME = "Demonstração FTTH"
PLANOS = ["300 Mega", "500 Mega", "600 Mega", "1 Giga"]
USUARIOS = [("gestor.ftth", "Gestor da demonstração", "gestor"), ("noc.ftth", "NOC da demonstração", "noc"),
            ("tecnico.ftth", "Técnico da demonstração", "tecnico")]
SUSPENSOS = {17, 88, 203}
CANCELADOS = {150}


def rede() -> list[tuple[str, str, str | None]]:
    """(nome, tipo, pai) da rede de demonstração."""
    nos = [("Borda-FTTH", "router", None), ("POP-Centro", "pop", "Borda-FTTH")]
    for olt in ("A", "B"):
        nos.append((f"OLT-{olt}", "olt", "POP-Centro"))
        for p in range(1, 5):
            nos.append((f"PON-{olt}{p}", "pon", f"OLT-{olt}"))
            for c in (1, 2):
                nos.append((f"CTO-{olt}{p}-{c}", "cto", f"PON-{olt}{p}"))
    return nos


def criar(engine: Engine, onus_por_cto: int = 15, slug: str | None = None, nome: str | None = None,
          usuarios: list | None = None) -> dict:
    """Cria o provedor de demonstração. Devolve as senhas geradas (mostradas uma vez só)."""
    slug, nome = slug or SLUG, nome or NOME
    usuarios = USUARIOS if usuarios is None else usuarios
    if provedores.por_slug(engine, slug) is not None:
        raise ValueError(f"O provedor {slug} já existe. Para recriar: python -m app.cli ftth-demo --recriar")
    pid = provedores.criar(engine, slug, nome)
    rng = random.Random(2026)
    senhas = {}
    with engine.begin() as conn:
        for u, nome_u, perfil in usuarios:
            senha = secrets.token_urlsafe(12)
            conn.execute(text("INSERT INTO users (provedor_id, username, name, password_hash, role) "
                              "VALUES (:p, :u, :n, :h, :r)"),
                         {"p": pid, "u": u, "n": nome_u, "h": hash_password(senha), "r": perfil})
            senhas[u] = senha
        ids = {}
        for nome, tipo, pai in rede():
            ids[nome] = conn.execute(text(
                "INSERT INTO devices (id, provedor_id, name, type, parent_id, adaptador) "
                "VALUES (gen_random_uuid(), :p, :n, :t, :pai, :a) "
                "RETURNING id"), {"p": pid, "n": nome, "t": tipo, "pai": ids.get(pai),
                                  "a": "simulado" if tipo == "olt" else None}).scalar_one()
        n = 0
        for nome, tipo, _ in rede():
            if tipo != "cto":
                continue
            for _ in range(onus_por_cto):
                n += 1
                situacao = "suspenso" if n in SUSPENSOS else "cancelado" if n in CANCELADOS else "ativo"
                cid = conn.execute(text(
                    "INSERT INTO clientes (provedor_id, codigo, plano, situacao, criado_por) "
                    "VALUES (:p, :c, :pl, :s, 'demonstracao') RETURNING id"),
                    {"p": pid, "c": f"{100000 + n}", "pl": rng.choice(PLANOS), "s": situacao}).scalar_one()
                conn.execute(text(
                    "INSERT INTO onus (provedor_id, numero_serie, cliente_id, device_id, modelo) "
                    "VALUES (:p, :s, :c, :d, :m)"),
                    {"p": pid, "s": f"DEMO{n:08X}", "c": cid, "d": ids[nome],
                     "m": rng.choice(["HG8145V5", "F670L", "AN5506-04"])})
        audit("provedor_criado", "cli", slug, f"rede FTTH simulada: {n} clientes", conn=conn, provedor=pid)
    from .clientes import recontar
    from .cycle import run_cycle
    recontar(engine, pid, "demonstracao")
    run_cycle(engine, provedor=pid)          # primeira leitura das ONUs pelo simulador
    return {"provedor": pid, "clientes": n, "senhas": senhas}


def apagar(engine: Engine, slug: str = SLUG) -> bool:
    """Remove o provedor de demonstração e tudo o que é dele."""
    p = provedores.por_slug(engine, slug)
    if p is None:
        return False
    with engine.begin() as conn:
        q = {"p": p.id}
        conn.execute(text("DELETE FROM atendimentos WHERE provedor_id = :p"), q)
        conn.execute(text("DELETE FROM onus WHERE provedor_id = :p"), q)
        conn.execute(text("DELETE FROM clientes WHERE provedor_id = :p"), q)
        conn.execute(text("DELETE FROM incident_events WHERE incident_id IN (SELECT id FROM incidents WHERE provedor_id = :p)"), q)
        conn.execute(text("DELETE FROM alerts WHERE device_id IN (SELECT id FROM devices WHERE provedor_id = :p)"), q)
        conn.execute(text("UPDATE incidents SET merged_into_id = NULL WHERE provedor_id = :p"), q)
        conn.execute(text("DELETE FROM incidents WHERE provedor_id = :p"), q)
        conn.execute(text("DELETE FROM measurements WHERE device_id IN (SELECT id FROM devices WHERE provedor_id = :p)"), q)
        conn.execute(text("DELETE FROM manutencoes WHERE provedor_id = :p"), q)
        conn.execute(text("DELETE FROM lldp_vizinhos WHERE provedor_id = :p"), q)
        conn.execute(text("UPDATE devices SET parent_id = NULL, backup_parent_id = NULL WHERE provedor_id = :p"), q)
        conn.execute(text("DELETE FROM devices WHERE provedor_id = :p"), q)
        conn.execute(text("DELETE FROM notificacoes WHERE provedor_id = :p"), q)
        conn.execute(text("DELETE FROM topology_imports WHERE provedor_id = :p"), q)
        conn.execute(text("DELETE FROM collectors WHERE provedor_id = :p"), q)
        conn.execute(text("DELETE FROM audit_log WHERE provedor_id = :p"), q)
        conn.execute(text("DELETE FROM users WHERE provedor_id = :p"), q)
        conn.execute(text("DELETE FROM provedores WHERE id = :p"), q)
    return True
