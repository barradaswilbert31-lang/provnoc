import time

import jwt

from app.config import settings
from app.security import create_token, decode_token, hash_password, verify_password


def test_hash_difere_a_cada_vez_e_verifica():
    a = hash_password("uma-senha-longa-123")
    b = hash_password("uma-senha-longa-123")
    assert a != b and a.startswith("scrypt$")
    assert verify_password("uma-senha-longa-123", a)
    assert not verify_password("outra-senha-123456", a)


def test_hash_malformado_nao_estoura():
    assert not verify_password("x", "lixo")


def test_token_ida_e_volta():
    assert decode_token(create_token("ana")) == "ana"


def test_token_adulterado_expirado_ou_de_outra_chave():
    assert decode_token(create_token("ana") + "x") is None
    expirado = jwt.encode({"sub": "ana", "exp": int(time.time()) - 10},
                          settings.jwt_secret, algorithm="HS256")
    assert decode_token(expirado) is None
    outro = jwt.encode({"sub": "ana", "exp": int(time.time()) + 600},
                       "outra-chave-qualquer-com-mais-de-32-caracteres", algorithm="HS256")
    assert decode_token(outro) is None