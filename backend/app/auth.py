from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import text

from .db import engine
from .security import decode_token

oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")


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


def usuario_atual(token: str = Depends(oauth2)) -> Usuario:
    erro = HTTPException(401, "Não autenticado", headers={"WWW-Authenticate": "Bearer"})
    username = decode_token(token)
    if not username:
        raise erro
    with engine.connect() as conn:
        u = conn.execute(
            text("SELECT id, username, name, role, active FROM users WHERE username = :u"),
            {"u": username}).one_or_none()
    if u is None or not u.active:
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