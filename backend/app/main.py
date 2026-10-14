from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .config import settings
from .correlation import descendants, fail, root_causes
from .db import engine
from .incidents import _evento, codigo, historico, listar, sync_incidents
from .repository import load_rede, restore_all, save_status

app = FastAPI(title="ProvNOC", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # interface React em desenvolvimento
    allow_methods=["*"],
    allow_headers=["*"],
)

ATIVOS = {"open", "in_progress", "waiting"}
TRANSICOES = {
    "open": {"in_progress"},
    "in_progress": {"waiting", "resolved"},
    "waiting": {"in_progress", "resolved"},
    "resolved": {"closed", "in_progress"},
}


class Alteracao(BaseModel):
    status: Literal["in_progress", "waiting", "resolved", "closed"] | None = None
    assigned_to: Literal["NOC", "Técnico de campo"] | None = None
    author: str = Field(default="NOC", max_length=30)


def _lista() -> list[dict]:
    return [
        {"id": r.id, "code": codigo(r.id), "root": r.root, "status": r.status,
         "priority": r.priority, "clients": r.clients, "suppressed_count": r.suppressed_count}
        for r in listar(engine)
    ]


def _exigir_simulacao() -> None:
    if not settings.enable_simulation:
        raise HTTPException(404, "Simulação desativada neste ambiente")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/topology")
def topology():
    rede = load_rede(engine)
    raizes = set(root_causes(rede))
    resposta = []
    for n in sorted(rede.values(), key=lambda x: x.name):
        total = sum(rede[x].clients for x in [n.name] + descendants(rede, n.name))
        papel = None
        if n.status == "down":
            papel = "causa_raiz" if n.name in raizes else "suprimido"
        resposta.append({"name": n.name, "type": n.type, "parent": n.parent,
                         "status": n.status, "role": papel,
                         "clients": n.clients, "clients_total": total})
    return resposta


@app.get("/incidents")
def incidents(status: str | None = None):
    lista = _lista()
    return [i for i in lista if status is None or i["status"] == status]


@app.get("/incidents/{incident_id}")
def incident_detail(incident_id: int):
    with engine.connect() as conn:
        inc = conn.execute(text(
            "SELECT i.id, i.status, i.priority, i.clients, i.assigned_to, i.opened_at, "
            "i.resolved_at, i.merged_into_id, d.name AS root "
            "FROM incidents i JOIN devices d ON d.id = i.root_device_id WHERE i.id = :i"),
            {"i": incident_id}).one_or_none()
    if inc is None:
        raise HTTPException(404, "Incidente não encontrado")

    rede = load_rede(engine)
    raiz = rede[inc.root]
    ativo = inc.status in ATIVOS
    abaixo = descendants(rede, inc.root) if ativo else []
    return {
        "id": inc.id, "code": codigo(inc.id), "status": inc.status,
        "priority": inc.priority, "clients": inc.clients, "assigned_to": inc.assigned_to,
        "opened_at": inc.opened_at, "resolved_at": inc.resolved_at,
        "merged_into": codigo(inc.merged_into_id) if inc.merged_into_id else None,
        "root": {"name": raiz.name, "type": raiz.type, "parent": raiz.parent,
                 "parent_status": rede[raiz.parent].status if raiz.parent else None},
        # só faz sentido enquanto o incidente está ativo
        "affected": [{"name": x, "clients": rede[x].clients, "status": rede[x].status}
                     for x in ([inc.root] + abaixo)],
        "suppressed": sorted(x for x in abaixo if rede[x].status == "down"),
        "timeline": [{"at": e.at, "author": e.author, "description": e.description}
                     for e in historico(engine, incident_id)],
    }


@app.patch("/incidents/{incident_id}")
def update_incident(incident_id: int, body: Alteracao):
    if body.status is None and body.assigned_to is None:
        raise HTTPException(422, "Informe status e/ou assigned_to")
    try:
        with engine.begin() as conn:
            inc = conn.execute(text(
                "SELECT i.id, i.status, d.name AS root FROM incidents i "
                "JOIN devices d ON d.id = i.root_device_id WHERE i.id = :i FOR UPDATE OF i"),
                {"i": incident_id}).one_or_none()
            if inc is None:
                raise HTTPException(404, "Incidente não encontrado")

            if body.status:
                if body.status not in TRANSICOES.get(inc.status, set()):
                    raise HTTPException(409, f"Transição {inc.status} → {body.status} não permitida")
                if body.status == "resolved":
                    estado = conn.execute(text("SELECT status FROM devices WHERE name = :n"),
                                          {"n": inc.root}).scalar_one()
                    if estado == "down":
                        raise HTTPException(409, f"{inc.root} ainda está fora do ar")
                if body.status == "resolved":
                    extra = ", resolved_at = now()"
                elif body.status == "in_progress" and inc.status == "resolved":
                    extra = ", resolved_at = NULL"
                else:
                    extra = ""
                conn.execute(text(f"UPDATE incidents SET status = :s{extra} WHERE id = :i"),
                             {"s": body.status, "i": incident_id})
                _evento(conn, incident_id, f"Status alterado: {inc.status} → {body.status}", body.author)

            if body.assigned_to:
                conn.execute(text("UPDATE incidents SET assigned_to = :a WHERE id = :i"),
                             {"a": body.assigned_to, "i": incident_id})
                _evento(conn, incident_id, f"Atribuído a {body.assigned_to}", body.author)
    except IntegrityError:
        raise HTTPException(409, "Já existe incidente ativo para esta causa raiz")
    return incident_detail(incident_id)


@app.post("/simulate/queda/{nome}")
def simular_queda(nome: str):
    _exigir_simulacao()
    rede = load_rede(engine)
    if nome not in rede:
        raise HTTPException(404, f"Equipamento '{nome}' não existe")
    fail(rede, nome)
    save_status(engine, rede)
    return {"resumo": sync_incidents(engine), "incidentes": _lista()}


@app.post("/simulate/restaurar")
def simular_restauracao():
    _exigir_simulacao()
    restore_all(engine)
    return {"resumo": sync_incidents(engine), "incidentes": _lista()}