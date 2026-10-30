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


def ip_de(request: Request) -> str | None:
    return request.client.host if request.client else None


def audit(action, username=None, obj=None, detail=None, ip=None, conn=None):
    sql = text("INSERT INTO audit_log (username, action, object, detail, ip) "
               "VALUES (:u, :a, :o, :d, :ip)")
    params = {"u": username[:30] if username else None, "a": action,
              "o": obj[:120] if obj else None, "d": detail, "ip": ip}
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
            text("SELECT id, username, name, role, active, session_version FROM users WHERE username = :u"),
            {"u": username}).one_or_none()
    if u is None or not u.active or u.session_version != versao:
        raise erro
    return Usuario(u.id, u.username, u.name, u.role)


def exigir(*perfis: str):
    def dependencia(request: Request, user: Usuario = Depends(usuario_atual)) -> Usuario:
        if user.role not in perfis:
            audit("acesso_negado", user.username, request.url.path,
                  request.method, ip_de(request))
            raise HTTPException(403, "Perfil sem permissão para esta ação")
        return user
    return dependencia