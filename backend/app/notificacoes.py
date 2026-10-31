"""Avisos para o NOC por Telegram e/ou e-mail.

Os eventos (chamado aberto ou resolvido, coletor sem sinal ou de volta, backup que falhou)
entram numa fila no banco, na mesma transação do evento. O agendador envia a fila: uma rede
lenta não atrasa a coleta, e um aviso não se perde se a API reiniciar ou a internet cair.
Sem nenhum canal configurado, os avisos ficam só no histórico (estado "sem_canal").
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

MAX_TENTATIVAS = 5
LOTE = 20
TIPOS = {"chamado_aberto", "chamado_resolvido", "coletor_sem_sinal", "coletor_voltou", "backup_falhou", "teste"}


def enfileirar(conn, tipo: str, titulo: str, texto: str) -> None:
    """Grava o aviso na fila, dentro da transação de quem chama (o evento e o aviso andam juntos)."""
    assert tipo in TIPOS, tipo
    conn.execute(text("INSERT INTO notificacoes (tipo, titulo, texto) VALUES (:t, :ti, :tx)"),
                 {"t": tipo, "ti": titulo[:200], "tx": texto})


def link(caminho: str) -> str:
    """Link para a tela, se o endereço da plataforma (APP_URL) estiver configurado."""
    return f"\n{settings.app_url.rstrip('/')}/app/#/{caminho}" if settings.app_url else ""


def canais_configurados() -> list[str]:
    return [c for c, ok in (("telegram", settings.telegram_configurado), ("email", settings.email_configurado)) if ok]


def _sem_segredos(msg: str) -> str:
    """Mensagens de erro vão para o banco e para a tela: nunca com o token ou a senha."""
    for s in (settings.telegram_bot_token, settings.smtp_password):
        if s and s.get_secret_value():
            msg = msg.replace(s.get_secret_value(), "***")
    return msg[:500]


# ---------- canais ----------
def enviar_telegram(titulo: str, texto: str, timeout: float = 10) -> None:
    token = settings.telegram_bot_token.get_secret_value()
    corpo = json.dumps({"chat_id": settings.telegram_chat_id, "text": f"{titulo}\n\n{texto}",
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


def enviar_email(titulo: str, texto: str, timeout: float = 15) -> None:
    msg = EmailMessage()
    msg["Subject"] = f"[ProvNOC] {titulo}"
    msg["From"] = settings.smtp_from
    msg["To"] = ", ".join(e.strip() for e in settings.notify_email_to.split(",") if e.strip())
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


def enviar_agora(titulo: str, texto: str) -> dict[str, str]:
    """Tenta todos os canais configurados e devolve o resultado de cada um ("ok" ou o erro)."""
    resultado = {}
    for canal in canais_configurados():
        try:
            ENVIAR[canal](titulo, texto)
            resultado[canal] = "ok"
        except Exception as e:
            resultado[canal] = _sem_segredos(str(e))
    return resultado


# ---------- fila ----------
def despachar(engine: Engine, limite: int = LOTE) -> dict[str, int]:
    """Envia os avisos pendentes. Um canal que já deu certo não é repetido na nova tentativa;
    depois de MAX_TENTATIVAS, o aviso fica como "falhou"."""
    canais = canais_configurados()
    with engine.begin() as conn:
        if not canais:
            n = conn.execute(text("UPDATE notificacoes SET estado = 'sem_canal' WHERE estado = 'pendente'")).rowcount
            return {"enviadas": 0, "falhas": 0, "sem_canal": n}
        pendentes = conn.execute(text(
            "SELECT id, titulo, texto, tentativas, canais FROM notificacoes WHERE estado = 'pendente' "
            "ORDER BY id LIMIT :n"), {"n": limite}).all()
    contagem = {"enviadas": 0, "falhas": 0, "sem_canal": 0}
    for p in pendentes:
        feito = dict(p.canais or {})
        for canal in canais:
            if feito.get(canal) == "ok":
                continue                        # já entregue por este canal: não manda de novo
            try:
                ENVIAR[canal](p.titulo, p.texto)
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
                "SELECT id, name, active, last_seen_at, alerta_sem_sinal_em FROM collectors FOR UPDATE")).all():
            if not c.active or c.last_seen_at is None:
                if c.alerta_sem_sinal_em is not None:   # revogado: só esquece o aviso
                    conn.execute(text("UPDATE collectors SET alerta_sem_sinal_em = NULL WHERE id = :i"), {"i": c.id})
                continue
            sem_sinal = agora - c.last_seen_at > SEM_SINAL_APOS
            if sem_sinal and c.alerta_sem_sinal_em is None:
                minutos = int((agora - c.last_seen_at).total_seconds() // 60)
                enfileirar(conn, "coletor_sem_sinal", f"Coletor {c.name} sem sinal",
                           f"O coletor remoto {c.name} não envia medições há {minutos} min. É falha na coleta, "
                           "e não na rede: os equipamentos medidos por ele podem estar desatualizados."
                           + link("coletores"))
                conn.execute(text("UPDATE collectors SET alerta_sem_sinal_em = now() WHERE id = :i"), {"i": c.id})
                avisos.append(f"{c.name} sem sinal")
            elif not sem_sinal and c.alerta_sem_sinal_em is not None:
                fora = int((agora - c.alerta_sem_sinal_em).total_seconds() // 60)
                enfileirar(conn, "coletor_voltou", f"Coletor {c.name} voltou",
                           f"O coletor remoto {c.name} voltou a enviar medições (aviso de sem sinal há {fora} min)."
                           + link("coletores"))
                conn.execute(text("UPDATE collectors SET alerta_sem_sinal_em = NULL WHERE id = :i"), {"i": c.id})
                avisos.append(f"{c.name} voltou")
    return avisos


def resumo(engine: Engine, limite: int = 30) -> dict:
    with engine.connect() as conn:
        recentes = conn.execute(text(
            "SELECT id, criada_em, tipo, titulo, estado, tentativas, canais, enviada_em, ultimo_erro "
            "FROM notificacoes ORDER BY id DESC LIMIT :n"), {"n": limite}).all()
        pendentes = conn.execute(text("SELECT count(*) FROM notificacoes WHERE estado = 'pendente'")).scalar()
    return {"canais": {"telegram": settings.telegram_configurado, "email": settings.email_configurado},
            "pendentes": pendentes, "recentes": [dict(r._mapping) for r in recentes]}
