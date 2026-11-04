from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import text

from .db import engine
from .security import ler_token

oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)
COOKIE_SESSAO = "provnoc_sessao"
METODOS_SEGUROS = {"GET", "HEAD", "OPTIONS"}
CABECALHO_CSRF = "X-ProvNOC"


@dataclass
class Usuario:
    id: int
    username: str
    name: str
    role: str
    provedor_id: int
    provedor_nome: str = ""
    plataforma: bool = False     # usuário do provedor que hospeda a plataforma
    ficticio: bool = False       # provedor de rede fictícia (laboratório)


def ip_de(request: Request) -> str | None:
    return request.client.host if request.client else None


def audit(action, username=None, obj=None, detail=None, ip=None, conn=None, provedor=None):
    """Grava na auditoria. Sem `provedor`, o evento é do provedor do usuário (se o usuário existe);
    eventos sem dono (usuário inexistente, sistema) ficam visíveis só para a plataforma."""
    sql = text("INSERT INTO audit_log (username, action, object, detail, ip, provedor_id) "
               "VALUES (:u, :a, :o, :d, :ip, coalesce(CAST(:p AS integer), "
               "(SELECT provedor_id FROM users WHERE username = :u)))")
    params = {"u": username[:30] if username else None, "a": action,
              "o": obj[:120] if obj else None, "d": detail, "ip": ip, "p": provedor}
    if conn is not None:
        conn.execute(sql, params)
    else:
        with engine.begin() as c:
            c.execute(sql, params)


def usuario_atual(request: Request, token: str | None = Depends(oauth2)) -> Usuario:
    """Aceita o token no cabeçalho Authorization (API, scripts) ou no cookie HttpOnly (interface).

    Pelo cookie, que o navegador envia sozinho, um pedido que altera dados também precisa do
    cabeçalho X-ProvNOC: outro site não consegue enviá-lo (proteção contra CSRF).
    """
    erro = HTTPException(401, "Não autenticado", headers={"WWW-Authenticate": "Bearer"})
    via_cookie = False
    if not token:
        token = request.cookies.get(COOKIE_SESSAO)
        via_cookie = bool(token)
    lido = ler_token(token) if token else None
    if not lido:
        raise erro
    username, versao = lido
    if via_cookie and request.method not in METODOS_SEGUROS and request.headers.get(CABECALHO_CSRF) != "1":
        audit("csrf_recusado", username, request.url.path, request.method, ip_de(request))
        raise HTTPException(403, "Pedido sem o cabeçalho X-ProvNOC (proteção contra CSRF)")
    with engine.connect() as conn:
        u = conn.execute(
            text("SELECT u.id, u.username, u.name, u.role, u.active, u.session_version, u.provedor_id, "
                 "p.nome AS provedor_nome, p.plataforma, p.ficticio, p.ativo AS provedor_ativo "
                 "FROM users u JOIN provedores p ON p.id = u.provedor_id WHERE u.username = :u"),
            {"u": username}).one_or_none()
    if u is None or not u.active or not u.provedor_ativo or u.session_version != versao:
        raise erro
    return Usuario(u.id, u.username, u.name, u.role, u.provedor_id, u.provedor_nome, u.plataforma, u.ficticio)


def so_plataforma(request: Request, user: Usuario) -> None:
    """Recursos da plataforma inteira (backup, Zabbix do .env): só o provedor que a hospeda."""
    if not user.plataforma:
        audit("acesso_negado", user.username, request.url.path, "recurso da plataforma", ip_de(request))
        raise HTTPException(403, "Recurso disponível só para o provedor que hospeda a plataforma")


def exigir(*perfis: str):
    def dependencia(request: Request, user: Usuario = Depends(usuario_atual)) -> Usuario:
        if user.role not in perfis:
            audit("acesso_negado", user.username, request.url.path,
                  request.method, ip_de(request))
            raise HTTPException(403, "Perfil sem permissão para esta ação")
        return user
    return dependencia