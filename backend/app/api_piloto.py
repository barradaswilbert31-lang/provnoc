"""Rotas do piloto: avaliação do chamado pelo NOC e relatório P1 a P6."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from . import piloto
from .auth import Usuario, exigir, ip_de
from .db import engine
from .provedores import obter

router = APIRouter()


class Avaliacao(BaseModel):
    avaliacao: str = Field(max_length=12)
    clientes: int | None = Field(None, ge=0, le=1_000_000)
    nota: str | None = Field(None, max_length=300)


@router.post("/incidents/{incident_id}/avaliacao")
def avaliar_chamado(incident_id: int, body: Avaliacao, request: Request, user: Usuario = Depends(exigir("noc", "gestor"))):
    try:
        piloto.avaliar(engine, user.provedor_id, incident_id, body.avaliacao, body.clientes, body.nota,
                       user.username, ip_de(request))
    except LookupError as e:
        raise HTTPException(404, str(e).strip("'"))
    except piloto.AvaliacaoInvalida as e:
        raise HTTPException(422, str(e))
    return {"ok": True}


@router.get("/piloto/relatorio")
def relatorio_do_piloto(dias: int | None = Query(None, ge=1, le=366), user: Usuario = Depends(exigir("noc", "gestor"))):
    return piloto.relatorio(engine, user.provedor_id, *piloto.periodo(dias))


@router.get("/piloto/relatorio.md", response_class=PlainTextResponse)
def relatorio_em_markdown(dias: int | None = Query(None, ge=1, le=366), user: Usuario = Depends(exigir("noc", "gestor"))):
    rel = piloto.relatorio(engine, user.provedor_id, *piloto.periodo(dias))
    nome = obter(engine, user.provedor_id).nome
    return PlainTextResponse(piloto.markdown(rel, f"Relatório do piloto do ProvNOC: {nome}"),
                             media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="relatorio-piloto.md"'})
