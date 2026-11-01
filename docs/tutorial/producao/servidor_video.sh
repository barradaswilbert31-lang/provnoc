#!/bin/sh
# API de gravação: banco provnoc_video, simulação ligada; agendador, backup automático, Telegram, e-mail e Zabbix desligados.
AQUI=$(cd "$(dirname "$0")" && pwd)
cd "$AQUI/../../../backend"
export DATABASE_URL='postgresql+pg8000://provnoc:provnoc_dev@localhost:5433/provnoc_video'
export ENABLE_SIMULATION=true SCHEDULER_ENABLED=false BACKUP_ENABLED=false BACKUP_DIR="$AQUI/bk"
export TELEGRAM_BOT_TOKEN= TELEGRAM_CHAT_ID= TELEGRAM_API_URL=http://127.0.0.1:9 SMTP_HOST= NOTIFY_EMAIL_TO=
export ZABBIX_URL= ZABBIX_TOKEN= APP_URL= ACCESS_TOKEN_MINUTES=480 SNMP_COMMUNITY= SNMP_VERSION=2c
exec ../.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8790
