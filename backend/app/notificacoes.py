"""Avisos para o NOC por Telegram e/ou e-mail.

Os eventos (chamado aberto ou resolvido, coletor sem sinal ou de volta, backup que falhou)
entram numa fila no banco, na mesma transação do evento. O agendador envia a fila: uma rede
lenta não atrasa a coleta, e um aviso não se perde se a API reiniciar ou a internet cair.
Sem nenhum canal configurado, os avisos ficam só no histórico (estado "sem_canal").

Multi-tenant: o bot do Telegram e o servidor de e-mail são da plataforma (.env); o destino
(chat e endereços) é de cada provedor. O provedor da plataforma usa TELEGRAM_CHAT_ID e
NOTIFY_EMAIL_TO do .env quando não tem destino próprio.
"""
import json
import smtplib
import ssl
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.message import EmailMessage

from sqlalchemy import text
from sqlalchemy.engine import Engine

from .config import settings
from .provedores import Provedor, obter, principal

MAX_TENTATIVAS = 5
LOTE = 20
TIPOS = {"chamado_aberto", "chamado_resolvido", "chamado_reaberto", "equipamento_oscilando", "coletor_sem_sinal",
         "coletor_voltou", "backup_falhou", "teste", "atendimento_escalado"}


def enfileirar(conn, provedor: int | None, tipo: str, titulo: str, texto: str) -> None:
    """Grava o aviso na fila do provedor, dentro da transação de quem chama (o evento e o aviso
    andam juntos). Sem provedor, vai para o da plataforma (ex.: backup que falhou)."""
    assert tipo in TIPOS, tipo
    conn.execute(text("INSERT INTO notificacoes (provedor_id, tipo, titulo, texto) VALUES (:p, :t, :ti, :tx)"),
                 {"p": provedor or principal(conn), "t": tipo, "ti": titulo[:200], "tx": texto})


def link(caminho: str) -> str:
    """Link para a tela, se o endereço da plataforma (APP_URL) estiver configurado."""
    return f"\n{settings.app_url.rstrip('/')}/app/#/{caminho}" if settings.app_url else ""


def destinos(prov: Provedor) -> dict[str, str]:
    """Canal -> destino, só dos canais que funcionam para este provedor."""
    saida = {}
    chat = prov.telegram_chat_id or (settings.telegram_chat_id if prov.plataforma else None)
    if settings.telegram_bot_configurado and chat:
        saida["telegram"] = chat
    para = prov.email_para or (settings.notify_email_to if prov.plataforma else None)
    if settings.smtp_configurado and para:
        saida["email"] = para
    return saida


def canais_configurados(prov: Provedor) -> list[str]:
    return list(destinos(prov))


def _sem_segredos(msg: str) -> str:
    """Mensagens de erro vão para o banco e para a tela: nunca com o token ou a senha."""
    for s in (settings.telegram_bot_token, settings.smtp_password):
        if s and s.get_secret_value():
            msg = msg.replace(s.get_secret_value(), "***")
    return msg[:500]


# ---------- canais ----------
def enviar_telegram(titulo: str, texto: str, chat_id: str, timeout: float = 10) -> None:
    token = settings.telegram_bot_token.get_secret_value()
    corpo = json.dumps({"chat_id": chat_id, "text": f"{titulo}\n\n{texto}",
                        "disable_web_page_preview": True}).encode()
    req = urllib.request.Request(f"{settings.telegram_api_url}/bot{token}/sendMessage", data=corpo,
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
            resposta = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            motivo = json.loads(e.read()).get("description", "")
        except Exception:
            motivo = ""
        raise RuntimeError(f"Telegram recusou (HTTP {e.code}){': ' + motivo if motivo else ''}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise RuntimeError(f"Telegram inacessível: {getattr(e, 'reason', e)}") from None
    if not resposta.get("ok"):
        raise RuntimeError(f"Telegram recusou: {resposta.get('description', 'sem detalhe')}")


def enviar_email(titulo: str, texto: str, para: str, timeout: float = 15) -> None:
    msg = EmailMessage()
    msg["Subject"] = f"[ProvNOC] {titulo}"
    msg["From"] = settings.smtp_from
    msg["To"] = ", ".join(e.strip() for e in para.split(",") if e.strip())
    msg.set_content(texto)
    contexto = ssl.create_default_context()
    try:
        if settings.smtp_port == 465:
            servidor = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=timeout, context=contexto)
        else:
            servidor = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=timeout)
        with servidor:
            if settings.smtp_port != 465 and settings.smtp_starttls:
                servidor.starttls(context=contexto)
            if settings.smtp_user:
                senha = settings.smtp_password.get_secret_value() if settings.smtp_password else ""
                servidor.login(settings.smtp_user, senha)
            servidor.send_message(msg)
    except (smtplib.SMTPException, OSError) as e:
        raise RuntimeError(f"e-mail não enviado: {e}") from None


ENVIAR = {"telegram": enviar_telegram, "email": enviar_email}


def enviar_agora(titulo: str, texto: str, prov: Provedor) -> dict[str, str]:
    """Tenta todos os canais do provedor e devolve o resultado de cada um ("ok" ou o erro)."""
    resultado = {}
    for canal, destino in destinos(prov).items():
        try:
            ENVIAR[canal](titulo, texto, destino)
            resultado[canal] = "ok"
        except Exception as e:
            resultado[canal] = _sem_segredos(str(e))
    return resultado


# ---------- fila ----------
def despachar(engine: Engine, limite: int = LOTE) -> dict[str, int]:
    """Envia os avisos pendentes. Um canal que já deu certo não é repetido na nova tentativa;
    depois de MAX_TENTATIVAS, o aviso fica como "falhou"."""
    contagem = {"enviadas": 0, "falhas": 0, "sem_canal": 0}
    with engine.begin() as conn:
        # sem canal para o provedor, o aviso fica só no histórico
        provedores = {}
        for pid in conn.execute(text("SELECT DISTINCT provedor_id FROM notificacoes WHERE estado = 'pendente'")).scalars():
            provedores[pid] = destinos(obter(conn, pid))
        sem = [pid for pid, d in provedores.items() if not d]
        if sem:
            contagem["sem_canal"] = conn.execute(text(
                "UPDATE notificacoes SET estado = 'sem_canal' WHERE estado = 'pendente' AND provedor_id = ANY(:s)"),
                {"s": sem}).rowcount
        pendentes = conn.execute(text(
            "SELECT id, provedor_id, titulo, texto, tentativas, canais FROM notificacoes WHERE estado = 'pendente' "
            "ORDER BY id LIMIT :n"), {"n": limite}).all()
    for p in pendentes:
        canais = provedores[p.provedor_id]
        feito = dict(p.canais or {})
        for canal, destino in canais.items():
            if feito.get(canal) == "ok":
                continue                        # já entregue por este canal: não manda de novo
            try:
                ENVIAR[canal](p.titulo, p.texto, destino)
                feito[canal] = "ok"
            except Exception as e:
                feito[canal] = _sem_segredos(str(e))
        erros = [f"{c}: {r}" for c, r in feito.items() if c in canais and r != "ok"]
        tentativas = p.tentativas + 1
        estado = "enviada" if not erros else ("falhou" if tentativas >= MAX_TENTATIVAS else "pendente")
        with engine.begin() as conn:
            conn.execute(text(
                "UPDATE notificacoes SET estado = :e, tentativas = :t, canais = CAST(:c AS jsonb), "
                "ultimo_erro = :u, enviada_em = CASE WHEN :e = 'enviada' THEN now() ELSE enviada_em END "
                "WHERE id = :i"),
                {"e": estado, "t": tentativas, "c": json.dumps(feito), "u": "; ".join(erros) or None, "i": p.id})
        contagem["enviadas" if estado == "enviada" else "falhas"] += 1
    return contagem


# ---------- coletores sem sinal ----------
def verificar_coletores(engine: Engine) -> list[str]:
    """Avisa uma vez quando um coletor fica sem sinal, e outra quando ele volta."""
    from .remoto import SEM_SINAL_APOS
    agora = datetime.now(timezone.utc)
    avisos = []
    with engine.begin() as conn:
        for c in conn.execute(text(
                "SELECT id, provedor_id, name, active, last_seen_at, alerta_sem_sinal_em FROM collectors FOR UPDATE")).all():
            if not c.active or c.last_seen_at is None:
                if c.alerta_sem_sinal_em is not None:   # revogado: só esquece o aviso
                    conn.execute(text("UPDATE collectors SET alerta_sem_sinal_em = NULL WHERE id = :i"), {"i": c.id})
                continue
            sem_sinal = agora - c.last_seen_at > SEM_SINAL_APOS
            if sem_sinal and c.alerta_sem_sinal_em is None:
                minutos = int((agora - c.last_seen_at).total_seconds() // 60)
                enfileirar(conn, c.provedor_id, "coletor_sem_sinal", f"Coletor {c.name} sem sinal",
                           f"O coletor remoto {c.name} não envia medições há {minutos} min. É falha na coleta, "
                           "e não na rede: os equipamentos medidos por ele podem estar desatualizados."
                           + link("coletores"))
                conn.execute(text("UPDATE collectors SET alerta_sem_sinal_em = now() WHERE id = :i"), {"i": c.id})
                avisos.append(f"{c.name} sem sinal")
            elif not sem_sinal and c.alerta_sem_sinal_em is not None:
                fora = int((agora - c.alerta_sem_sinal_em).total_seconds() // 60)
                enfileirar(conn, c.provedor_id, "coletor_voltou", f"Coletor {c.name} voltou",
                           f"O coletor remoto {c.name} voltou a enviar medições (aviso de sem sinal há {fora} min)."
                           + link("coletores"))
                conn.execute(text("UPDATE collectors SET alerta_sem_sinal_em = NULL WHERE id = :i"), {"i": c.id})
                avisos.append(f"{c.name} voltou")
    return avisos


def resumo(engine: Engine, provedor: int | None = None, limite: int = 30) -> dict:
    with engine.connect() as conn:
        prov = obter(conn, provedor or principal(conn))
        recentes = conn.execute(text(
            "SELECT id, criada_em, tipo, titulo, estado, tentativas, canais, enviada_em, ultimo_erro "
            "FROM notificacoes WHERE provedor_id = :p ORDER BY id DESC LIMIT :n"), {"p": prov.id, "n": limite}).all()
        pendentes = conn.execute(text("SELECT count(*) FROM notificacoes WHERE estado = 'pendente' AND provedor_id = :p"),
                                 {"p": prov.id}).scalar()
    d = destinos(prov)
    return {"canais": {"telegram": "telegram" in d, "email": "email" in d},
            # o que a plataforma oferece (bot e servidor de e-mail) e o destino próprio do provedor
            "plataforma": {"telegram": settings.telegram_bot_configurado, "email": settings.smtp_configurado},
            "destino": {"telegram_chat_id": prov.telegram_chat_id, "email_para": prov.email_para,
                        "usa_env": prov.plataforma},
            "pendentes": pendentes, "recentes": [dict(r._mapping) for r in recentes]}
