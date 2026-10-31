# Imagem da API do ProvNOC (FastAPI + interface web). Construída a partir da raiz do repositório:
#   docker compose -f deploy/docker-compose.yml build
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# ping para o coletor local (modo coleta); o resto é Python puro
RUN apt-get update \
 && apt-get install -y --no-install-recommends iputils-ping \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY deploy/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/alembic.ini ./alembic.ini
COPY backend/web ./web

# sem root: a API não precisa de nenhum privilégio
RUN useradd --system --uid 10001 --no-create-home provnoc \
 && mkdir -p /backups && chown provnoc /backups
USER provnoc

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"

# Aplica as migrações e sobe a API. --proxy-headers: o IP do cliente e o https vêm do Caddy
# (X-Forwarded-For e X-Forwarded-Proto). A porta 8000 só existe na rede interna do compose,
# então só o Caddy fala com ela.
CMD ["sh", "-c", "python -m alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips '*' --no-server-header"]
