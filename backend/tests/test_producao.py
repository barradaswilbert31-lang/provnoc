"""AMBIENTE=producao: a API não sobe com o que só serve em laboratório."""
import secrets
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings

RAIZ = Path(__file__).resolve().parents[2]
BOA = {"database_url": "postgresql+pg8000://provnoc:x@db:5432/provnoc", "jwt_secret": secrets.token_urlsafe(48),
       "ambiente": "producao", "enable_simulation": False, "scheduler_mode": "coleta",
       "app_url": "https://noc.exemplo.net"}


def _settings(**mudar):
    return Settings(_env_file=None, **{**BOA, **mudar})


def test_configuracao_de_producao_correta_sobe():
    assert _settings().ambiente == "producao"


@pytest.mark.parametrize("mudar, trecho", [
    ({"enable_simulation": True}, "ENABLE_SIMULATION"),
    ({"scheduler_mode": "simulacao"}, "SCHEDULER_MODE"),
    ({"jwt_secret": "troque-por-uma-chave-aleatoria-de-32-ou-mais-caracteres"}, "JWT_SECRET"),
    ({"jwt_secret": "a" * 40}, "JWT_SECRET"),
    ({"app_url": "http://noc.exemplo.net"}, "APP_URL"),
])
def test_producao_recusa_configuracao_de_laboratorio(mudar, trecho):
    with pytest.raises(ValidationError, match=trecho):
        _settings(**mudar)


def test_desenvolvimento_continua_aceitando_simulacao():
    s = _settings(ambiente="desenvolvimento", enable_simulation=True, scheduler_mode="simulacao",
                  jwt_secret="troque-por-uma-chave-aleatoria-de-32-ou-mais-caracteres")
    assert s.enable_simulation


def test_arquivos_de_implantacao_coerentes():
    """O compose não publica a porta do banco nem a da API, e a API sobe em modo de produção."""
    compose = (RAIZ / "deploy" / "docker-compose.yml").read_text(encoding="utf-8")
    assert "name: provnoc-producao" in compose          # não se mistura com o compose de desenvolvimento
    assert "AMBIENTE: producao" in compose
    assert compose.count("ports:") == 1                  # só o Caddy
    dockerfile = (RAIZ / "deploy" / "Dockerfile").read_text(encoding="utf-8")
    assert "USER provnoc" in dockerfile and "--proxy-headers" in dockerfile
    exemplo = (RAIZ / "deploy" / "env.exemplo").read_text(encoding="utf-8")
    assert "\nJWT_SECRET=\n" in exemplo and "\nPOSTGRES_PASSWORD=\n" in exemplo   # sem segredo de exemplo
