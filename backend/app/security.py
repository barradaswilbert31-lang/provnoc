import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt

from .config import settings

# scrypt (biblioteca padrão do Python). Os parâmetros ficam gravados em cada hash,
# então podem ser reforçados no futuro sem invalidar as senhas já guardadas.
_N, _R, _P = 2**15, 8, 3
_MAXMEM = 64 * 1024 * 1024


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P,
                        maxmem=_MAXMEM, dklen=32)
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        alg, n, r, p, salt, dk = stored.split("$")
        if alg != "scrypt":
            return False
        calc = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt),
                              n=int(n), r=int(r), p=int(p), maxmem=_MAXMEM, dklen=32)
        return hmac.compare_digest(calc, base64.b64decode(dk))
    except (ValueError, TypeError):
        return False


# usado quando o usuário não existe, para o tempo de resposta não revelar isso
DUMMY_HASH = hash_password("senha-falsa-para-tempo-constante")


def create_token(username: str, versao: int = 0) -> str:
    """versao: a sessão do usuário no banco (users.session_version). O logout a incrementa,
    e todo token emitido antes deixa de valer na hora."""
    agora = datetime.now(timezone.utc)
    payload = {"sub": username, "sv": versao, "iat": agora,
               "exp": agora + timedelta(minutes=settings.access_token_minutes)}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def ler_token(token: str) -> tuple[str, int] | None:
    """Devolve (usuário, versão da sessão), ou None se o token é inválido ou expirou."""
    try:
        dados = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"],
                           options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        return None
    if "typ" in dados:          # desafio do 2FA (ou outro tipo): não é sessão
        return None
    versao = dados.get("sv", 0)
    if not isinstance(dados["sub"], str) or not isinstance(versao, int):
        return None
    return dados["sub"], versao


DESAFIO_MINUTOS = 5


def criar_desafio(username: str, versao: int) -> str:
    """Prova curta de que a senha já foi conferida, à espera do código do 2FA.
    Não abre sessão: ler_token recusa qualquer token com 'typ'."""
    agora = datetime.now(timezone.utc)
    return jwt.encode({"sub": username, "sv": versao, "typ": "2fa", "iat": agora,
                       "exp": agora + timedelta(minutes=DESAFIO_MINUTOS)},
                      settings.jwt_secret, algorithm="HS256")


def ler_desafio(token: str) -> tuple[str, int] | None:
    try:
        dados = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"],
                           options={"require": ["exp", "sub", "typ"]})
    except jwt.PyJWTError:
        return None
    if dados.get("typ") != "2fa" or not isinstance(dados["sub"], str) or not isinstance(dados.get("sv"), int):
        return None
    return dados["sub"], dados["sv"]


def decode_token(token: str) -> str | None:
    lido = ler_token(token)
    return lido[0] if lido else None