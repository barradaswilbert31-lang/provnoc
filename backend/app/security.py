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


def create_token(username: str) -> str:
    agora = datetime.now(timezone.utc)
    payload = {"sub": username, "iat": agora,
               "exp": agora + timedelta(minutes=settings.access_token_minutes)}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> str | None:
    try:
        dados = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"],
                           options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        return None
    return dados["sub"]