import mimetypes
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .auth import COOKIE_SESSAO, Usuario, audit, exigir, ip_de, so_plataforma, usuario_atual
from .config import settings
from .correlation import descendants, fail, orfaos, root_causes
from .db import engine
from .incidents import OSCILANDO_APOS, _evento, codigo, historico, listar, metricas, sync_incidents
from .repository import load_rede, restore_all, save_status
from .security import DUMMY_HASH, create_token, criar_desafio, hash_password, ler_desafio, verify_password
from . import backup, erp, lldp, manutencao, notificacoes, provedores, totp
import json
from .cycle import DOWN_AFTER, inject_fault, repair_fault, run_cycle, streaks
from .topology_import import (DesfazerRecusado, ImportacaoInexistente, ImportacaoInvalida,
                              carregar_existentes, desfazer, importar, listar_importacoes, previa)
from . import remoto, zabbix
import logging
from contextlib import asynccontextmanager

from .scheduler import criar_agendador

log = logging.getLogger("provnoc")
agendador = None

# o Windows às vezes registra .js como texto puro, e o navegador então recusa o script
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")

def _config_backup() -> dict:
    return {"pasta": settings.backup_dir, "manter": settings.backup_keep,
            "horas": settings.backup_interval_hours, "testar": settings.backup_test_restore}


@asynccontextmanager
async def lifespan(app: FastAPI):
    global agendador
    if settings.scheduler_enabled:
        # criar_agendador recusa configuração ruim aqui, na partida, em vez de
        # deixar a API subir coletando errado a cada minuto
        agendador = criar_agendador(
            engine,
            modo=settings.scheduler_mode,
            intervalo=settings.scheduler_interval,
            retencao_dias=settings.retention_days,
            simulacao_habilitada=settings.enable_simulation,
            backup=_config_backup() if settings.backup_enabled else None,
        )
        agendador.start()
        log.info("coleta automática ligada: %s a cada %ss",
                 settings.scheduler_mode, settings.scheduler_interval)
        if settings.backup_enabled:
            log.info("backup automático a cada %sh em %s", settings.backup_interval_hours, settings.backup_dir)
    else:
        log.info("coleta automática desligada (SCHEDULER_ENABLED=false)")
        if settings.backup_enabled:
            log.warning("BACKUP_ENABLED=true precisa do agendador (SCHEDULER_ENABLED=true); "
                        "sem ele, use python -m app.cli backup")
    yield
    if agendador is not None:
        agendador.parar()

app = FastAPI(title="ProvNOC", version="0.3.0", lifespan=lifespan)
from .api_acesso import router as rotas_do_acesso  # noqa: E402
app.include_router(rotas_do_acesso)
from .api_piloto import router as rotas_do_piloto  # noqa: E402
app.include_router(rotas_do_piloto)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # interface React em desenvolvimento
    allow_methods=["*"],
    allow_headers=["*"],
)

# img-src: as imagens do mapa da rede vêm do OpenStreetMap (só imagens; nenhum script de fora)
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; "
       "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


@app.middleware("http")
async def cabecalhos_de_seguranca(request: Request, call_next):
    resposta = await call_next(request)
    resposta.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.scheme == "https":
        # o navegador passa a usar só HTTPS com este endereço por um ano
        resposta.headers["Strict-Transport-Security"] = "max-age=31536000"
    resposta.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/app"):
        resposta.headers["Content-Security-Policy"] = CSP
        resposta.headers["X-Frame-Options"] = "DENY"
        resposta.headers["Cache-Control"] = "no-store"
    return resposta


ATIVOS = {"open", "in_progress", "waiting"}
TRANSICOES = {
    "open": {"in_progress"},
    "in_progress": {"waiting", "resolved"},
    "waiting": {"in_progress", "resolved"},
    "resolved": {"closed", "in_progress"},
}
TECNICO = "Técnico de campo"
MAX_TENTATIVAS = 5
BLOQUEIO_MINUTOS = 15
LIMITE_POR_IP = 20       # falhas de login de um mesmo endereço em JANELA_IP_MINUTOS
JANELA_IP_MINUTOS = 15
MUITAS_TENTATIVAS = (429, "Muitas tentativas erradas. Tente de novo em alguns minutos.")


class Alteracao(BaseModel):
    status: Literal["in_progress", "waiting", "resolved", "closed"] | None = None
    assigned_to: Literal["NOC", "Técnico de campo"] | None = None


class NovoUsuario(BaseModel):
    username: str = Field(pattern=r"^[a-z0-9._-]{3,30}$")
    name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=12, max_length=128)
    role: Literal["noc", "tecnico", "gestor"]


class EditaUsuario(BaseModel):
    role: Literal["noc", "tecnico", "gestor"] | None = None
    active: bool | None = None


class TrocaSenha(BaseModel):
    senha_atual: str = Field(min_length=1, max_length=128)
    senha_nova: str = Field(min_length=12, max_length=128)


class RedefineSenha(BaseModel):
    senha_nova: str = Field(min_length=12, max_length=128)


def _validar_senha_nova(nova: str, username: str) -> None:
    if username.lower() in nova.lower():
        raise HTTPException(422, "A senha não pode conter o nome de usuário")
    if len(set(nova)) < 4:
        raise HTTPException(422, "A senha precisa variar mais os caracteres")


class Importacao(BaseModel):
    conteudo: str = Field(min_length=1, max_length=262144)
    origem: Literal["csv", "zabbix", "lldp", "erp"] = "csv"   # só para a auditoria


def _lista(provedor: int) -> list[dict]:
    return [
        {"id": r.id, "code": codigo(r.id), "root": r.root, "status": r.status,
         "priority": r.priority, "clients": r.clients,
         "suppressed_count": r.suppressed_count, "assigned_to": r.assigned_to, "reaberturas": r.reaberturas,
         "oscilando": r.reaberturas >= OSCILANDO_APOS, "tipo": r.tipo, "causa_provavel": r.causa_provavel}
        for r in listar(engine, provedor)
    ]


def _visivel(user: Usuario, assigned_to: str) -> bool:
    return user.role != "tecnico" or assigned_to == TECNICO


def _negar(request: Request, user: Usuario, motivo: str):
    audit("acesso_negado", user.username, request.url.path, motivo, ip_de(request))
    raise HTTPException(403, "Perfil sem permissão para esta ação")


def _exigir_simulacao() -> None:
    if not settings.enable_simulation:
        raise HTTPException(404, "Simulação desativada neste ambiente")


# ---------- público ----------
@app.get("/health")
def health():
    return {"status": "ok"}


# ---------- autenticação ----------
def _limite_por_ip(ip: str | None, usuario: str | None) -> None:
    """O bloqueio por conta não segura quem testa uma senha em muitas contas. A conta é feita
    antes do scrypt, então um ataque em massa não gasta CPU. Códigos de 2FA errados também contam."""
    with engine.connect() as conn:
        falhas_ip = conn.execute(text(
            "SELECT count(*) FROM audit_log WHERE ip = :ip AND action IN ('login_falha', '2fa_falha') "
            "AND at > now() - make_interval(mins => :j)"), {"ip": ip, "j": JANELA_IP_MINUTOS}).scalar()
    if ip and falhas_ip >= LIMITE_POR_IP:
        audit("login_limitado", usuario, ip=ip)
        raise HTTPException(429, "Muitas tentativas a partir deste endereço. Tente de novo em alguns minutos.",
                            headers={"Retry-After": str(JANELA_IP_MINUTOS * 60)})


def _registrar_falha(conn, u, username: str, ip: str | None, acao: str, detalhe: str) -> None:
    """Senha ou código errado com a conta já identificada: conta como tentativa de login
    errada (5 seguidas bloqueiam a conta por 15 minutos) e vai para a auditoria."""
    agora = datetime.now(timezone.utc)
    tentativas = u.failed_attempts + 1
    if tentativas >= MAX_TENTATIVAS:
        conn.execute(text("UPDATE users SET failed_attempts = 0, locked_until = :ate WHERE id = :i"),
                     {"ate": agora + timedelta(minutes=BLOQUEIO_MINUTOS), "i": u.id})
        audit("conta_bloqueada", username, None, detalhe, ip, conn)
    else:
        conn.execute(text("UPDATE users SET failed_attempts = :t WHERE id = :i"), {"t": tentativas, "i": u.id})
    audit(acao, username, None, detalhe, ip, conn)


def _bloqueada(u) -> bool:
    return bool(u.locked_until and u.locked_until > datetime.now(timezone.utc))


@app.post("/auth/login")
def login(request: Request, response: Response, form: OAuth2PasswordRequestForm = Depends()):
    ip = ip_de(request)
    agora = datetime.now(timezone.utc)
    resposta = pendente = None
    _limite_por_ip(ip, form.username)
    with engine.begin() as conn:
        u = conn.execute(text(
            "SELECT u.id, u.username, u.name, u.role, u.password_hash, u.failed_attempts, u.locked_until, "
            "u.session_version, u.totp_ativo, u.active AND p.ativo AS active "
            "FROM users u JOIN provedores p ON p.id = u.provedor_id WHERE u.username = :u FOR UPDATE OF u"),
            {"u": form.username}).one_or_none()
        ok = verify_password(form.password, u.password_hash if u else DUMMY_HASH)
        bloqueado = bool(u and u.locked_until and u.locked_until > agora)
        if u and u.active and ok and not bloqueado and u.totp_ativo:
            # senha certa, mas a sessão só abre com o código do app (POST /auth/2fa).
            # As tentativas erradas continuam contando até o código ser aceito.
            audit("login_2fa_pendente", u.username, ip=ip, conn=conn)
            pendente = {"precisa_2fa": True, "desafio": criar_desafio(u.username, u.session_version),
                        "name": u.name}
        elif u and u.active and ok and not bloqueado:
            conn.execute(text("UPDATE users SET failed_attempts = 0, locked_until = NULL, "
                              "last_login_at = now() WHERE id = :i"), {"i": u.id})
            audit("login", u.username, ip=ip, conn=conn)
            token = create_token(u.username, u.session_version)
            resposta = {"access_token": token, "token_type": "bearer", "role": u.role, "name": u.name}
        else:
            if u and u.active and not bloqueado:
                tentativas = u.failed_attempts + 1
                if tentativas >= MAX_TENTATIVAS:
                    conn.execute(text("UPDATE users SET failed_attempts = 0, "
                                      "locked_until = :ate WHERE id = :i"),
                                 {"ate": agora + timedelta(minutes=BLOQUEIO_MINUTOS), "i": u.id})
                    audit("conta_bloqueada", u.username, ip=ip, conn=conn)
                else:
                    conn.execute(text("UPDATE users SET failed_attempts = :t WHERE id = :i"),
                                 {"t": tentativas, "i": u.id})
            audit("login_falha", form.username, ip=ip, conn=conn)
    if pendente:
        return pendente
    if resposta is None:
        # mesma resposta para usuário inexistente, senha errada, conta bloqueada ou inativa
        raise HTTPException(401, "Usuário ou senha inválidos",
                            headers={"WWW-Authenticate": "Bearer"})
    # A interface usa o cookie: HttpOnly (o JavaScript não lê), SameSite=Strict (outro site
    # não o envia) e Secure em HTTPS. O token no corpo continua para a API e os scripts.
    _cookie_sessao(request, response, resposta["access_token"])
    return resposta


@app.post("/auth/logout")
def logout(request: Request, response: Response, user: Usuario = Depends(usuario_atual)):
    """Encerra todas as sessões do usuário: os tokens emitidos até agora deixam de valer."""
    with engine.begin() as conn:
        conn.execute(text("UPDATE users SET session_version = session_version + 1 WHERE id = :i"),
                     {"i": user.id})
        audit("logout", user.username, ip=ip_de(request), conn=conn)
    response.delete_cookie(COOKIE_SESSAO, path="/", httponly=True, samesite="strict",
                           secure=request.url.scheme == "https")
    return {"ok": True}


@app.get("/me")
def me(user: Usuario = Depends(usuario_atual)):
    with engine.connect() as conn:
        ativo = conn.execute(text("SELECT totp_ativo FROM users WHERE id = :i"), {"i": user.id}).scalar()
    return {"id": user.id, "username": user.username, "name": user.name, "role": user.role, "totp_ativo": ativo,
            "provedor": {"id": user.provedor_id, "nome": user.provedor_nome, "plataforma": user.plataforma,
                         "ficticio": user.ficticio}}


def _cookie_sessao(request: Request, response: Response, token: str) -> None:
    response.set_cookie(COOKIE_SESSAO, token, max_age=settings.access_token_minutes * 60,
                        httponly=True, samesite="strict", secure=request.url.scheme == "https", path="/")


@app.post("/me/senha")
def trocar_senha(body: TrocaSenha, request: Request, response: Response,
                 user: Usuario = Depends(usuario_atual)):
    """Troca a própria senha. Exige a senha atual: quem só tem a sessão (um navegador
    esquecido aberto) não consegue tomar a conta. As outras sessões são encerradas."""
    ip = ip_de(request)
    erro = None
    with engine.begin() as conn:
        u = conn.execute(text(
            "SELECT id, password_hash, failed_attempts, locked_until, session_version "
            "FROM users WHERE id = :i FOR UPDATE"), {"i": user.id}).one()
        if _bloqueada(u):
            erro = MUITAS_TENTATIVAS
        elif not verify_password(body.senha_atual, u.password_hash):
            # conta como tentativa de login errada: protege a senha de quem roubou só a sessão
            _registrar_falha(conn, u, user.username, ip, "senha_falha", "senha atual errada")
            erro = (400, "Senha atual incorreta")
        elif body.senha_nova == body.senha_atual:
            erro = (422, "A nova senha precisa ser diferente da atual")
        else:
            _validar_senha_nova(body.senha_nova, user.username)
            versao = u.session_version + 1
            conn.execute(text(
                "UPDATE users SET password_hash = :h, session_version = :v, failed_attempts = 0, "
                "locked_until = NULL WHERE id = :i"),
                {"h": hash_password(body.senha_nova), "v": versao, "i": u.id})
            audit("senha_alterada", user.username, None, "outras sessões encerradas", ip, conn)
    if erro:
        raise HTTPException(*erro)
    # esta sessão continua, com um token da versão nova; as outras deixam de valer
    token = create_token(user.username, versao)
    _cookie_sessao(request, response, token)
    return {"ok": True, "access_token": token, "token_type": "bearer"}


# ---------- verificação em duas etapas (TOTP) ----------
class Desafio2FA(BaseModel):
    desafio: str = Field(min_length=1, max_length=2000)
    codigo: str = Field(min_length=6, max_length=20)


class SenhaAtual(BaseModel):
    senha_atual: str = Field(min_length=1, max_length=128)


class Codigo(BaseModel):
    codigo: str = Field(min_length=6, max_length=20)


class Desativa2FA(BaseModel):
    senha_atual: str = Field(min_length=1, max_length=128)
    codigo: str = Field(min_length=6, max_length=20)


_COLUNAS_2FA = ("users.id, password_hash, failed_attempts, locked_until, session_version, active, "
                "totp_segredo, totp_ativo, totp_ultimo_passo, totp_recuperacao")
_LIMPA_2FA = ("totp_segredo = NULL, totp_ativo = false, totp_ultimo_passo = NULL, totp_recuperacao = NULL")


def _conferir_codigo(conn, u, codigo: str) -> str | None:
    """Aceita o código do app (uma vez só) ou um código de recuperação (que é gasto).
    Devolve como entrou, para a auditoria, ou None se o código não vale."""
    passo = totp.verificar(u.totp_segredo, codigo, u.totp_ultimo_passo)
    if passo is not None:
        conn.execute(text("UPDATE users SET totp_ultimo_passo = :p WHERE id = :i"), {"p": passo, "i": u.id})
        return "código do app"
    restantes = list(u.totp_recuperacao or [])
    h = totp.hash_recuperacao(codigo)
    if len(totp.normalizar_recuperacao(codigo)) == 8 and h in restantes:
        restantes.remove(h)
        conn.execute(text("UPDATE users SET totp_recuperacao = CAST(:r AS jsonb) WHERE id = :i"),
                     {"r": json.dumps(restantes), "i": u.id})
        return f"código de recuperação (restam {len(restantes)})"
    return None


@app.post("/auth/2fa")
def login_2fa(body: Desafio2FA, request: Request, response: Response):
    """Segunda etapa do login: o desafio (senha já conferida) mais o código do app."""
    ip = ip_de(request)
    _limite_por_ip(ip, None)
    expirou = (401, "A etapa do login expirou. Entre de novo com usuário e senha.")
    lido = ler_desafio(body.desafio)
    if not lido:
        raise HTTPException(*expirou)
    username, versao = lido
    erro = resposta = None
    with engine.begin() as conn:
        u = conn.execute(text(f"SELECT username, name, role, p.ativo AS provedor_ativo, {_COLUNAS_2FA} FROM users "
                              "JOIN provedores p ON p.id = users.provedor_id "
                              "WHERE username = :u FOR UPDATE OF users"), {"u": username}).one_or_none()
        if u is None or not u.active or not u.provedor_ativo or u.session_version != versao or not u.totp_ativo:
            erro = expirou
        elif _bloqueada(u):
            erro = MUITAS_TENTATIVAS
        else:
            como = _conferir_codigo(conn, u, body.codigo)
            if como is None:
                _registrar_falha(conn, u, username, ip, "2fa_falha", "código inválido no login")
                erro = (401, "Código inválido")
            else:
                conn.execute(text("UPDATE users SET failed_attempts = 0, locked_until = NULL, "
                                  "last_login_at = now() WHERE id = :i"), {"i": u.id})
                audit("login", username, None, "2FA: " + como, ip, conn)
                token = create_token(username, u.session_version)
                resposta = {"access_token": token, "token_type": "bearer", "role": u.role, "name": u.name}
    if erro:
        raise HTTPException(*erro)
    _cookie_sessao(request, response, resposta["access_token"])
    return resposta


@app.post("/me/2fa/iniciar")
def iniciar_2fa(body: SenhaAtual, request: Request, user: Usuario = Depends(usuario_atual)):
    """Gera o segredo e devolve a chave para o app. Só vale depois de confirmado em /me/2fa/ativar.
    Pede a senha: quem só tem a sessão não consegue amarrar a conta a um celular dele."""
    ip = ip_de(request)
    erro = None
    with engine.begin() as conn:
        u = conn.execute(text(f"SELECT {_COLUNAS_2FA} FROM users WHERE id = :i FOR UPDATE"), {"i": user.id}).one()
        if _bloqueada(u):
            erro = MUITAS_TENTATIVAS
        elif not verify_password(body.senha_atual, u.password_hash):
            _registrar_falha(conn, u, user.username, ip, "senha_falha", "senha atual errada ao ativar o 2FA")
            erro = (400, "Senha atual incorreta")
        elif u.totp_ativo:
            erro = (409, "A verificação em duas etapas já está ativa")
        else:
            segredo = totp.gerar_segredo()
            conn.execute(text("UPDATE users SET totp_segredo = :s, failed_attempts = 0 WHERE id = :i"),
                         {"s": segredo, "i": u.id})
            audit("2fa_iniciado", user.username, None, None, ip, conn)
    if erro:
        raise HTTPException(*erro)
    endereco = totp.uri(segredo, user.username)
    return {"segredo": segredo, "uri": endereco, "qr": totp.qr_svg(endereco), "emissor": totp.EMISSOR}


@app.post("/me/2fa/ativar")
def ativar_2fa(body: Codigo, request: Request, response: Response, user: Usuario = Depends(usuario_atual)):
    """Confirma que o app foi configurado (um código atual) e liga o 2FA. Devolve os códigos de
    recuperação uma única vez e encerra as outras sessões."""
    ip = ip_de(request)
    erro = None
    with engine.begin() as conn:
        u = conn.execute(text(f"SELECT {_COLUNAS_2FA} FROM users WHERE id = :i FOR UPDATE"), {"i": user.id}).one()
        if u.totp_ativo:
            erro = (409, "A verificação em duas etapas já está ativa")
        elif not u.totp_segredo:
            erro = (409, "Comece confirmando a senha para gerar a chave")
        elif _bloqueada(u):
            erro = MUITAS_TENTATIVAS
        else:
            passo = totp.verificar(u.totp_segredo, body.codigo)
            if passo is None:
                _registrar_falha(conn, u, user.username, ip, "2fa_falha", "código inválido na ativação")
                erro = (400, "Código inválido. Confira se a hora do celular está certa e digite o código que aparece agora.")
            else:
                codigos = totp.gerar_recuperacao()
                versao = u.session_version + 1
                conn.execute(text(
                    "UPDATE users SET totp_ativo = true, totp_ultimo_passo = :p, totp_recuperacao = CAST(:r AS jsonb), "
                    "session_version = :v, failed_attempts = 0 WHERE id = :i"),
                    {"p": passo, "r": json.dumps([totp.hash_recuperacao(c) for c in codigos]), "v": versao, "i": u.id})
                audit("2fa_ativado", user.username, None, "outras sessões encerradas", ip, conn)
    if erro:
        raise HTTPException(*erro)
    token = create_token(user.username, versao)
    _cookie_sessao(request, response, token)
    return {"ok": True, "codigos_recuperacao": codigos, "access_token": token, "token_type": "bearer"}


@app.post("/me/2fa/desativar")
def desativar_2fa(body: Desativa2FA, request: Request, user: Usuario = Depends(usuario_atual)):
    """Desliga o 2FA da própria conta: exige a senha e um código (do app ou de recuperação)."""
    ip = ip_de(request)
    erro = None
    with engine.begin() as conn:
        u = conn.execute(text(f"SELECT {_COLUNAS_2FA} FROM users WHERE id = :i FOR UPDATE"), {"i": user.id}).one()
        if not u.totp_ativo:
            erro = (409, "A verificação em duas etapas não está ativa")
        elif _bloqueada(u):
            erro = MUITAS_TENTATIVAS
        elif not verify_password(body.senha_atual, u.password_hash):
            _registrar_falha(conn, u, user.username, ip, "senha_falha", "senha atual errada ao desativar o 2FA")
            erro = (400, "Senha atual incorreta")
        elif _conferir_codigo(conn, u, body.codigo) is None:
            _registrar_falha(conn, u, user.username, ip, "2fa_falha", "código inválido ao desativar o 2FA")
            erro = (400, "Código inválido")
        else:
            conn.execute(text(f"UPDATE users SET {_LIMPA_2FA}, failed_attempts = 0 WHERE id = :i"), {"i": u.id})
            audit("2fa_desativado", user.username, None, None, ip, conn)
    if erro:
        raise HTTPException(*erro)
    return {"ok": True}


# ---------- topologia e incidentes ----------
def _ultimas_medicoes(provedor: int) -> dict[str, dict]:
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT DISTINCT ON (m.device_id) d.name, m.rtt_ms, m.uptime_s, m.if_status "
            "FROM measurements m JOIN devices d ON d.id = m.device_id WHERE d.provedor_id = :p "
            "ORDER BY m.device_id, m.at DESC, m.id DESC"), {"p": provedor}).all()
    return {r.name: {"rtt_ms": float(r.rtt_ms) if r.rtt_ms is not None else None,
                     "uptime_s": r.uptime_s, "if_status": r.if_status} for r in rows}


@app.get("/topology")
def topology(user: Usuario = Depends(usuario_atual)):
    rede = load_rede(engine, user.provedor_id)
    raizes = set(root_causes(rede))
    sem_pai = set(orfaos(rede))
    falhas = streaks(engine, user.provedor_id)
    ultimas = _ultimas_medicoes(user.provedor_id)
    with engine.connect() as conn:
        em_manutencao = manutencao.cobertos(conn, user.provedor_id, rede)
        posicao = {r.name: (r.latitude, r.longitude) for r in conn.execute(text(
            "SELECT name, latitude, longitude FROM devices WHERE provedor_id = :p AND latitude IS NOT NULL"),
            {"p": user.provedor_id})}
    vazio = {"rtt_ms": None, "uptime_s": None, "if_status": None}
    resposta = []
    for n in sorted(rede.values(), key=lambda x: x.name):
        total = sum(rede[x].clients for x in [n.name] + descendants(rede, n.name))
        papel = None
        if n.status == "down":
            papel = "causa_raiz" if n.name in raizes else "suprimido"
        resposta.append({"name": n.name, "type": n.type, "parent": n.parent, "reserva": n.reserva,
                         "orfao": n.name in sem_pai,
                         "status": n.status, "role": papel,
                         "clients": n.clients, "clients_total": total,
                         "fail_streak": falhas.get(n.name, 0), "down_after": DOWN_AFTER,
                         "manutencao": n.name in em_manutencao,
                         "latitude": posicao.get(n.name, (None, None))[0],
                         "longitude": posicao.get(n.name, (None, None))[1],
                         **ultimas.get(n.name, vazio)})
    return resposta


class Posicao(BaseModel):
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)


@app.put("/devices/{nome}/posicao")
def posicionar_equipamento(nome: str, body: Posicao, request: Request, user: Usuario = Depends(exigir("noc", "gestor"))):
    """Coloca (ou tira, com os dois vazios) o equipamento no mapa da rede."""
    if (body.latitude is None) != (body.longitude is None):
        raise HTTPException(422, "Informe latitude e longitude juntas (ou as duas vazias para tirar do mapa)")
    with engine.begin() as conn:
        n = conn.execute(text("UPDATE devices SET latitude = :la, longitude = :lo WHERE provedor_id = :p AND name = :n"),
                         {"la": body.latitude, "lo": body.longitude, "p": user.provedor_id, "n": nome}).rowcount
        if not n:
            raise HTTPException(404, "Equipamento não encontrado")
        audit("equipamento_posicao", user.username, nome,
              f"{body.latitude:.6f}, {body.longitude:.6f}" if body.latitude is not None else "fora do mapa",
              ip_de(request), conn)
    return {"nome": nome, "latitude": body.latitude, "longitude": body.longitude}


@app.get("/devices/{nome}/measurements")
def medicoes_do_equipamento(nome: str, limit: int = Query(60, ge=1, le=500),
                            user: Usuario = Depends(usuario_atual)):
    with engine.connect() as conn:
        did = conn.execute(text("SELECT id FROM devices WHERE provedor_id = :p AND name = :n"),
                           {"n": nome, "p": user.provedor_id}).scalar()
        if did is None:
            raise HTTPException(404, "Equipamento não encontrado")
        linhas = conn.execute(text(
            "SELECT at, ok, rtt_ms, uptime_s, if_status FROM measurements "
            "WHERE device_id = :d ORDER BY at DESC, id DESC LIMIT :lim"), {"d": did, "lim": limit}).all()
    return [{"at": r.at, "ok": r.ok, "rtt_ms": float(r.rtt_ms) if r.rtt_ms is not None else None,
             "uptime_s": r.uptime_s, "if_status": r.if_status} for r in reversed(linhas)]


@app.get("/devices/{nome}")
def detalhe_equipamento(nome: str, user: Usuario = Depends(usuario_atual)):
    with engine.connect() as conn:
        d = conn.execute(text(
            "SELECT d.id, d.name, d.type, host(d.ip) AS ip, d.status, d.status_since, d.clients, "
            "d.snmp_if_index, d.fail_streak, p.name AS parent, r.name AS reserva "
            "FROM devices d LEFT JOIN devices p ON p.id = d.parent_id LEFT JOIN devices r ON r.id = d.backup_parent_id "
            "WHERE d.provedor_id = :p AND d.name = :n"),
            {"n": nome, "p": user.provedor_id}).one_or_none()
        if d is None:
            raise HTTPException(404, "Equipamento não encontrado")
        filhos = conn.execute(text(
            "SELECT c.name, c.type, c.status, c.clients FROM devices c "
            "WHERE c.parent_id = :d ORDER BY c.name"), {"d": d.id}).all()
        inc = conn.execute(text(
            "SELECT i.id, i.status, i.priority, i.assigned_to FROM incidents i "
            "WHERE i.root_device_id = :d "
            "AND i.status IN ('open','in_progress','waiting') ORDER BY i.id DESC LIMIT 1"),
            {"d": d.id}).one_or_none()
        ultima = conn.execute(text(
            "SELECT rtt_ms, uptime_s, if_status FROM measurements "
            "WHERE device_id = :d ORDER BY at DESC, id DESC LIMIT 1"), {"d": d.id}).one_or_none()
    rede = load_rede(engine, user.provedor_id)
    total = sum(rede[x].clients for x in [nome] + descendants(rede, nome))
    with engine.connect() as conn:
        em_manutencao = nome in manutencao.cobertos(conn, user.provedor_id, rede)
    incidente = None
    if inc is not None and _visivel(user, inc.assigned_to):
        incidente = {"id": inc.id, "code": codigo(inc.id), "status": inc.status, "priority": inc.priority}
    return {
        "name": d.name, "type": d.type, "status": d.status, "status_since": d.status_since,
        # o endereço de gerência fica restrito ao NOC e ao gestor
        "ip": d.ip if user.role != "tecnico" else None,
        "clients": d.clients, "clients_total": total, "snmp_if_index": d.snmp_if_index,
        "fail_streak": d.fail_streak, "down_after": DOWN_AFTER, "parent": d.parent, "reserva": d.reserva,
        "manutencao": em_manutencao,
        "children": [{"name": f.name, "type": f.type, "status": f.status, "clients": f.clients}
                     for f in filhos],
        "incident": incidente,
        "last": {"rtt_ms": float(ultima.rtt_ms) if ultima and ultima.rtt_ms is not None else None,
                 "uptime_s": ultima.uptime_s if ultima else None,
                 "if_status": ultima.if_status if ultima else None},
    }


@app.get("/metrics/correlation")
def metricas_correlacao(user: Usuario = Depends(exigir("noc", "gestor"))):
    return metricas(engine, user.provedor_id)


@app.get("/incidents")
def incidents(status: str | None = None, user: Usuario = Depends(usuario_atual)):
    return [i for i in _lista(user.provedor_id)
            if (status is None or i["status"] == status) and _visivel(user, i["assigned_to"])]


def _detalhe(incident_id: int, provedor: int) -> dict:
    with engine.connect() as conn:
        inc = conn.execute(text(
            "SELECT i.id, i.status, i.priority, i.clients, i.assigned_to, i.opened_at, "
            "i.resolved_at, i.merged_into_id, i.reaberturas, i.tipo, i.causa_provavel, i.avaliacao, i.avaliacao_clientes, "
            "i.avaliacao_nota, i.avaliado_por, i.avaliado_em, d.name AS root "
            "FROM incidents i JOIN devices d ON d.id = i.root_device_id WHERE i.id = :i AND i.provedor_id = :p"),
            {"i": incident_id, "p": provedor}).one_or_none()
    if inc is None:
        raise HTTPException(404, "Incidente não encontrado")
    rede = load_rede(engine, provedor)
    raiz = rede[inc.root]
    abaixo = descendants(rede, inc.root) if inc.status in ATIVOS else []
    return {
        "id": inc.id, "code": codigo(inc.id), "status": inc.status,
        "priority": inc.priority, "clients": inc.clients, "assigned_to": inc.assigned_to,
        "opened_at": inc.opened_at, "resolved_at": inc.resolved_at, "reaberturas": inc.reaberturas,
        "oscilando": inc.reaberturas >= OSCILANDO_APOS, "tipo": inc.tipo, "causa_provavel": inc.causa_provavel,
        "avaliacao": {"valor": inc.avaliacao, "clientes": inc.avaliacao_clientes, "nota": inc.avaliacao_nota,
                      "por": inc.avaliado_por, "em": inc.avaliado_em} if inc.avaliacao else None,
        "merged_into": codigo(inc.merged_into_id) if inc.merged_into_id else None,
        "root": {"name": raiz.name, "type": raiz.type, "parent": raiz.parent, "orfao": raiz.name in orfaos(rede),
                 "parent_status": rede[raiz.parent].status if raiz.parent else None},
        "affected": [{"name": x, "clients": rede[x].clients, "status": rede[x].status}
                     for x in ([inc.root] + abaixo)],
        "suppressed": sorted(x for x in abaixo if rede[x].status == "down"),
        "timeline": [{"at": e.at, "author": e.author, "description": e.description}
                     for e in historico(engine, incident_id)],
    }


@app.get("/incidents/{incident_id}")
def incident_detail(incident_id: int, user: Usuario = Depends(usuario_atual)):
    d = _detalhe(incident_id, user.provedor_id)
    if not _visivel(user, d["assigned_to"]):
        raise HTTPException(404, "Incidente não encontrado")
    return d


@app.patch("/incidents/{incident_id}")
def update_incident(incident_id: int, body: Alteracao, request: Request,
                    user: Usuario = Depends(usuario_atual)):
    if body.status is None and body.assigned_to is None:
        raise HTTPException(422, "Informe status e/ou assigned_to")
    if body.status and user.role not in ("noc", "tecnico"):
        _negar(request, user, "alterar status")
    if body.assigned_to and user.role not in ("noc", "gestor"):
        _negar(request, user, "delegar chamado")
    ip = ip_de(request)
    try:
        with engine.begin() as conn:
            inc = conn.execute(text(
                "SELECT i.id, i.status, i.assigned_to, d.status AS root_status, d.name AS root FROM incidents i "
                "JOIN devices d ON d.id = i.root_device_id WHERE i.id = :i AND i.provedor_id = :p FOR UPDATE OF i"),
                {"i": incident_id, "p": user.provedor_id}).one_or_none()
            if inc is None or not _visivel(user, inc.assigned_to):
                raise HTTPException(404, "Incidente não encontrado")

            if body.status:
                if body.status not in TRANSICOES.get(inc.status, set()):
                    raise HTTPException(409, f"Transição {inc.status} → {body.status} não permitida")
                if body.status == "resolved":
                    if inc.root_status == "down":
                        raise HTTPException(409, f"{inc.root} ainda está fora do ar")
                if body.status == "resolved":
                    extra = ", resolved_at = now()"
                elif body.status == "in_progress" and inc.status == "resolved":
                    extra = ", resolved_at = NULL"
                else:
                    extra = ""
                conn.execute(text(f"UPDATE incidents SET status = :s{extra} WHERE id = :i"),
                             {"s": body.status, "i": incident_id})
                _evento(conn, incident_id,
                        f"Status alterado: {inc.status} → {body.status}", user.username)
                audit("chamado_status", user.username, codigo(incident_id),
                      f"{inc.status} -> {body.status}", ip, conn)

            if body.assigned_to:
                conn.execute(text("UPDATE incidents SET assigned_to = :a WHERE id = :i"),
                             {"a": body.assigned_to, "i": incident_id})
                _evento(conn, incident_id, f"Atribuído a {body.assigned_to}", user.username)
                audit("chamado_atribuicao", user.username, codigo(incident_id),
                      body.assigned_to, ip, conn)
    except IntegrityError:
        raise HTTPException(409, "Já existe incidente ativo para esta causa raiz")
    return _detalhe(incident_id, user.provedor_id)


# ---------- manutenção programada ----------
class NovaManutencao(BaseModel):
    equipamento: str = Field(min_length=1, max_length=100)
    inicio: datetime | None = None          # vazio: agora
    fim: datetime
    motivo: str = Field(min_length=3, max_length=200)


@app.get("/manutencoes")
def listar_manutencoes(user: Usuario = Depends(usuario_atual)):
    """Janelas ativas e agendadas primeiro, depois as últimas encerradas ou canceladas."""
    return manutencao.listar(engine, user.provedor_id)


@app.post("/manutencoes", status_code=201)
def agendar_manutencao(body: NovaManutencao, request: Request, user: Usuario = Depends(exigir("noc", "gestor"))):
    """Durante a janela, o equipamento e tudo abaixo dele não abrem chamado nem mandam aviso (NOC e gestor)."""
    try:
        m = manutencao.criar(engine, user.provedor_id, body.equipamento, body.inicio, body.fim, body.motivo,
                             user.username)
    except LookupError:
        raise HTTPException(404, "Equipamento não encontrado")
    except manutencao.ManutencaoInvalida as e:
        raise HTTPException(422, str(e))
    audit("manutencao_agendada", user.username, body.equipamento,
          f"{m['inicio']:%d/%m %H:%M} a {m['fim']:%d/%m %H:%M} UTC: {m['motivo']}"[:300], ip_de(request))
    return m


@app.post("/manutencoes/{mid}/encerrar")
def encerrar_manutencao(mid: int, request: Request, user: Usuario = Depends(exigir("noc", "gestor"))):
    """Encerra agora a janela que está valendo, ou cancela a que ainda não começou."""
    try:
        r = manutencao.encerrar(engine, user.provedor_id, mid, user.username)
    except manutencao.ManutencaoInvalida as e:
        raise HTTPException(409, str(e))
    if r is None:
        raise HTTPException(404, "Janela de manutenção não encontrada")
    audit("manutencao_" + r["acao"], user.username, r["equipamento"], f"janela #{mid}", ip_de(request))
    return r


# ---------- usuários e auditoria (gestor) ----------
@app.get("/users")
def listar_usuarios(user: Usuario = Depends(exigir("gestor"))):
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT id, username, name, role, active, last_login_at, created_at, totp_ativo "
            "FROM users WHERE provedor_id = :p ORDER BY id"), {"p": user.provedor_id}).all()
    return [dict(r._mapping) for r in rows]


@app.post("/users", status_code=201)
def criar_usuario(body: NovoUsuario, request: Request,
                  user: Usuario = Depends(exigir("gestor"))):
    _validar_senha_nova(body.password, body.username)
    try:
        with engine.begin() as conn:
            novo = conn.execute(text(
                "INSERT INTO users (provedor_id, username, name, password_hash, role) "
                "VALUES (:p, :u, :n, :h, :r) RETURNING id"),
                {"p": user.provedor_id, "u": body.username, "n": body.name,
                 "h": hash_password(body.password), "r": body.role}).scalar_one()
            audit("usuario_criado", user.username, body.username, body.role,
                  ip_de(request), conn)
    except IntegrityError:
        raise HTTPException(409, "Nome de usuário já existe")
    return {"id": novo, "username": body.username, "name": body.name, "role": body.role}


@app.patch("/users/{user_id}")
def editar_usuario(user_id: int, body: EditaUsuario, request: Request,
                   user: Usuario = Depends(exigir("gestor"))):
    if body.role is None and body.active is None:
        raise HTTPException(422, "Informe role e/ou active")
    if user_id == user.id and (body.active is False or (body.role and body.role != "gestor")):
        raise HTTPException(409, "Você não pode desativar nem rebaixar a própria conta")
    with engine.begin() as conn:
        alvo = conn.execute(text(
            "SELECT username, role, active FROM users WHERE id = :i AND provedor_id = :p FOR UPDATE"),
            {"i": user_id, "p": user.provedor_id}).one_or_none()
        if alvo is None:
            raise HTTPException(404, "Usuário não encontrado")
        role = body.role or alvo.role
        ativo = alvo.active if body.active is None else body.active
        conn.execute(text("UPDATE users SET role = :r, active = :a WHERE id = :i"),
                     {"r": role, "a": ativo, "i": user_id})
        audit("usuario_alterado", user.username, alvo.username,
              f"perfil {alvo.role}->{role}; ativo {alvo.active}->{ativo}", ip_de(request), conn)
    return {"id": user_id, "username": alvo.username, "role": role, "active": ativo}


@app.post("/users/{user_id}/senha")
def redefinir_senha(user_id: int, body: RedefineSenha, request: Request,
                    user: Usuario = Depends(exigir("gestor"))):
    """Recuperação de acesso: o gestor define uma senha nova (sem e-mail na plataforma).
    Desbloqueia a conta e encerra as sessões abertas da pessoa."""
    if user_id == user.id:
        raise HTTPException(409, "Para a sua própria senha, use Minha conta (exige a senha atual)")
    with engine.begin() as conn:
        alvo = conn.execute(text("SELECT username FROM users WHERE id = :i AND provedor_id = :p FOR UPDATE"),
                            {"i": user_id, "p": user.provedor_id}).one_or_none()
        if alvo is None:
            raise HTTPException(404, "Usuário não encontrado")
        _validar_senha_nova(body.senha_nova, alvo.username)
        conn.execute(text(
            "UPDATE users SET password_hash = :h, session_version = session_version + 1, "
            "failed_attempts = 0, locked_until = NULL WHERE id = :i"),
            {"h": hash_password(body.senha_nova), "i": user_id})
        audit("senha_redefinida", user.username, alvo.username, "sessões encerradas; conta desbloqueada",
              ip_de(request), conn)
    return {"id": user_id, "username": alvo.username, "ok": True}


@app.post("/users/{user_id}/2fa/desativar")
def remover_2fa(user_id: int, request: Request, user: Usuario = Depends(exigir("gestor"))):
    """Para quem perdeu o celular e os códigos de recuperação: o gestor desliga o 2FA da pessoa,
    que entra só com a senha e pode ativar de novo em Minha conta. Encerra as sessões dela."""
    if user_id == user.id:
        raise HTTPException(409, "Para a sua própria conta, use Minha conta (exige a senha e um código)")
    with engine.begin() as conn:
        alvo = conn.execute(text("SELECT username, totp_ativo FROM users WHERE id = :i AND provedor_id = :p "
                                 "FOR UPDATE"), {"i": user_id, "p": user.provedor_id}).one_or_none()
        if alvo is None:
            raise HTTPException(404, "Usuário não encontrado")
        if not alvo.totp_ativo:
            raise HTTPException(409, "A verificação em duas etapas não está ativa para este usuário")
        conn.execute(text(f"UPDATE users SET {_LIMPA_2FA}, session_version = session_version + 1 WHERE id = :i"),
                     {"i": user_id})
        audit("2fa_removido", user.username, alvo.username, "sessões encerradas", ip_de(request), conn)
    return {"id": user_id, "username": alvo.username, "ok": True}


@app.get("/audit")
def auditoria(limit: int = Query(100, ge=1, le=500),
              user: Usuario = Depends(exigir("gestor"))):
    with engine.connect() as conn:
        # eventos sem provedor (usuário inexistente, sistema, coletor negado) são da plataforma
        rows = conn.execute(text(
            "SELECT at, username, action, object, detail, ip FROM audit_log "
            "WHERE provedor_id = :p OR (:plataforma AND provedor_id IS NULL) "
            "ORDER BY id DESC LIMIT :n"), {"n": limit, "p": user.provedor_id, "plataforma": user.plataforma}).all()
    return [dict(r._mapping) for r in rows]


# ---------- simulação (somente NOC, e só se habilitada) ----------
@app.post("/simulate/queda/{nome}")
def simular_queda(nome: str, request: Request, user: Usuario = Depends(exigir("noc"))):
    _exigir_simulacao()
    rede = load_rede(engine, user.provedor_id)
    if nome not in rede:
        raise HTTPException(404, f"Equipamento '{nome}' não existe")
    fail(rede, nome)
    save_status(engine, rede, user.provedor_id)
    audit("simulacao", user.username, nome, "queda", ip_de(request))
    return {"resumo": sync_incidents(engine, user.provedor_id), "incidentes": _lista(user.provedor_id)}


@app.post("/simulate/restaurar")
def simular_restauracao(request: Request, user: Usuario = Depends(exigir("noc"))):
    _exigir_simulacao()
    restore_all(engine, user.provedor_id)
    audit("simulacao", user.username, None, "restaurar", ip_de(request))
    return {"resumo": sync_incidents(engine, user.provedor_id), "incidentes": _lista(user.provedor_id)}


@app.post("/simulate/falha/{nome}")
def injetar_falha(nome: str, request: Request, user: Usuario = Depends(exigir("noc"))):
    _exigir_simulacao()
    try:
        n = inject_fault(engine, nome, user.provedor_id)
    except KeyError:
        raise HTTPException(404, f"Equipamento '{nome}' não existe")
    audit("simulacao", user.username, nome, "falha injetada", ip_de(request))
    return {"equipamentos_afetados": n, "ciclos_para_detectar": DOWN_AFTER}


@app.post("/simulate/reparar/{nome}")
def reparar_falha(nome: str, request: Request, user: Usuario = Depends(exigir("noc"))):
    _exigir_simulacao()
    try:
        n = repair_fault(engine, nome, user.provedor_id)
    except KeyError:
        raise HTTPException(404, f"Equipamento '{nome}' não existe")
    audit("simulacao", user.username, nome, "falha reparada", ip_de(request))
    return {"equipamentos_afetados": n}


@app.post("/simulate/ciclo")
def avancar_ciclo(request: Request, n: int = Query(1, ge=1, le=10),
                  user: Usuario = Depends(exigir("noc"))):
    _exigir_simulacao()
    resumo: list[str] = []
    for _ in range(n):
        resumo += run_cycle(engine, provedor=user.provedor_id)
    audit("simulacao", user.username, None, f"{n} ciclo(s)", ip_de(request))
    return {"resumo": resumo, "incidentes": _lista(user.provedor_id)}


    # ---------- importação de topologia (NOC e gestor) ----------
@app.post("/topology/import/preview")
def previa_importacao(body: Importacao, user: Usuario = Depends(exigir("noc", "gestor"))):
    return previa(engine, body.conteudo, user.provedor_id)


@app.post("/topology/import")
def importar_topologia(body: Importacao, request: Request,
                       user: Usuario = Depends(exigir("noc", "gestor"))):
    try:
        resumo = importar(engine, body.conteudo, user.username, user.provedor_id)
    except ImportacaoInvalida:
        raise HTTPException(422, "O arquivo tem erros. Analise de novo e corrija antes de confirmar.")
    audit("topologia_importada", user.username, f"importação #{resumo['importacao'] or '-'}",
          f"{body.origem}: {resumo['criados']} criados, {resumo['atualizados']} atualizados", ip_de(request))
    return resumo


@app.get("/topology/import/zabbix")
def zabbix_disponivel(user: Usuario = Depends(exigir("noc", "gestor"))):
    # o Zabbix do .env é da plataforma: os outros provedores importam por CSV
    if not user.plataforma:
        return {"configurado": False, "grupo": None, "so_plataforma": True}
    return {"configurado": settings.zabbix_configurado, "grupo": settings.zabbix_group}


@app.post("/topology/import/zabbix/preview")
def previa_do_zabbix(request: Request, user: Usuario = Depends(exigir("noc", "gestor"))):
    """Lê os hosts do Zabbix, monta o CSV e analisa, sem gravar. A gravação usa /topology/import."""
    so_plataforma(request, user)
    if not settings.zabbix_configurado:
        raise HTTPException(503, "Zabbix não configurado: defina ZABBIX_URL e ZABBIX_TOKEN no .env")
    try:
        cliente = zabbix.ClienteZabbix(settings.zabbix_url, settings.zabbix_token.get_secret_value(),
                                       settings.zabbix_ca_file)
        hosts = cliente.hosts(settings.zabbix_group)
        with engine.connect() as conn:
            conteudo, ignorados = zabbix.para_csv(hosts, carregar_existentes(conn, user.provedor_id))
    except (zabbix.ZabbixErro, ValueError, OSError) as e:
        audit("zabbix_falhou", user.username, "zabbix", str(e)[:200], ip_de(request))
        raise HTTPException(502, f"Não foi possível ler o Zabbix: {e}")
    return {"conteudo": conteudo, "ignorados": ignorados, "hosts": len(hosts),
            "previa": previa(engine, conteudo, user.provedor_id)}


class RelatorioErp(BaseModel):
    conteudo: str = Field(min_length=1, max_length=erp.MAX_CARACTERES)
    coluna_cto: str | None = Field(None, max_length=100)
    coluna_situacao: str | None = Field(None, max_length=100)


@app.post("/topology/import/erp/preview")
def previa_do_erp(body: RelatorioErp, user: Usuario = Depends(exigir("noc", "gestor"))):
    """Soma os clientes por CTO do relatório exportado pelo ERP e analisa, sem gravar. Só as
    contagens saem daqui: o relatório (nomes, CPF, endereços) não é gravado em lugar nenhum.
    A gravação usa /topology/import (origem "erp")."""
    try:
        rel = erp.ler_relatorio(body.conteudo, body.coluna_cto, body.coluna_situacao)
    except erp.RelatorioInvalido as e:
        raise HTTPException(422, str(e))
    with engine.connect() as conn:
        existentes = carregar_existentes(conn, user.provedor_id)
    sugestao = erp.sugerir(rel, existentes)
    if not sugestao["casadas"]:
        exemplos = ", ".join(list(rel["contagem"])[:5]) or "nenhuma"
        raise HTTPException(422, f"Nenhuma CTO do relatório existe no sistema (no relatório: {exemplos}). "
                                 "Confira a coluna escolhida ou cadastre as CTOs antes.")
    resumo = {k: v for k, v in rel.items() if k != "contagem"}
    return {**resumo, "ctos_no_relatorio": len(rel["contagem"]), **sugestao,
            "previa": previa(engine, sugestao["conteudo"], user.provedor_id)}


class PedidoLldp(BaseModel):
    raiz: str | None = Field(None, max_length=100)


@app.get("/topology/import/lldp")
def lldp_disponivel(user: Usuario = Depends(exigir("noc", "gestor"))):
    """O que os coletores já leram pelo LLDP neste provedor."""
    _, resumo = lldp.carregar(engine, user.provedor_id)
    return resumo


@app.post("/topology/import/lldp/preview")
def previa_do_lldp(body: PedidoLldp, user: Usuario = Depends(exigir("noc", "gestor"))):
    """Sugere o pai de cada equipamento a partir dos vizinhos LLDP e analisa, sem gravar.
    A gravação usa /topology/import (origem "lldp")."""
    leituras, resumo = lldp.carregar(engine, user.provedor_id)
    if not leituras:
        raise HTTPException(409, "Nenhuma leitura LLDP ainda: os coletores leem os vizinhos a cada 6 horas "
                                 "(ou na hora, com python -m app.agente --lldp; na plataforma, python -m app.cli lldp)")
    with engine.connect() as conn:
        existentes = carregar_existentes(conn, user.provedor_id)
    try:
        sugestao = lldp.sugerir(leituras, existentes, (body.raiz or "").strip() or None)
    except lldp.SugestaoInvalida as e:
        raise HTTPException(422, str(e))
    return {**sugestao, "resumo": resumo, "previa": previa(engine, sugestao["conteudo"], user.provedor_id)}


@app.get("/topology/imports")
def historico_de_importacoes(user: Usuario = Depends(exigir("noc", "gestor"))):
    return listar_importacoes(engine, user.provedor_id)


@app.post("/topology/imports/{importacao}/desfazer")
def desfazer_importacao(importacao: int, request: Request,
                        user: Usuario = Depends(exigir("noc", "gestor"))):
    try:
        r = desfazer(engine, importacao, user.username, user.provedor_id)
    except ImportacaoInexistente:
        raise HTTPException(404, "Importação não encontrada")
    except DesfazerRecusado as e:
        raise HTTPException(409, str(e))
    audit("importacao_desfeita", user.username, f"importação #{importacao}",
          f"{r['removidos']} removidos, {r['restaurados']} restaurados", ip_de(request))
    return r


@app.get("/scheduler")
def estado_do_agendador(user: Usuario = Depends(exigir("noc", "gestor"))):
    if agendador is None:
        return {"ativo": False, "modo": None, "motivo": "coleta automática desligada"}
    estado = agendador.estado()
    if not user.plataforma:
        # o resultado do último ciclo cita equipamentos de todos os provedores
        estado.update(ultimo_resultado=[], ultimo_erro=None)
    return estado


# ---------- notificações ----------
@app.get("/notificacoes")
def listar_notificacoes(user: Usuario = Depends(exigir("noc", "gestor"))):
    """Canais configurados e os avisos mais recentes, com o resultado do envio (NOC e gestor)."""
    return {"envio_automatico": agendador is not None, **notificacoes.resumo(engine, user.provedor_id)}


@app.post("/notificacoes/teste")
def testar_notificacoes(request: Request, user: Usuario = Depends(exigir("gestor"))):
    """Manda uma mensagem de teste agora por todos os canais do provedor (gestor)."""
    prov = provedores.obter(engine, user.provedor_id)
    if not notificacoes.canais_configurados(prov):
        raise HTTPException(409, "Nenhum canal configurado: informe o chat do Telegram ou os e-mails do provedor")
    titulo = "Teste do ProvNOC"
    texto = (f"Mensagem de teste enviada por {user.username}. Se chegou, os avisos de chamados e de "
             "coletores vão chegar por aqui." + notificacoes.link("notificacoes"))
    resultado = notificacoes.enviar_agora(titulo, texto, prov)
    erros = {c: r for c, r in resultado.items() if r != "ok"}
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO notificacoes (provedor_id, tipo, titulo, texto, estado, tentativas, canais, enviada_em, "
            "ultimo_erro) VALUES (:p, 'teste', :ti, :tx, :e, 1, CAST(:c AS jsonb), "
            "CASE WHEN :e = 'enviada' THEN now() END, :u)"),
            {"p": user.provedor_id, "ti": titulo, "tx": texto, "e": "falhou" if erros else "enviada", "c": json.dumps(resultado),
             "u": "; ".join(f"{c}: {r}" for c, r in erros.items()) or None})
        audit("notificacao_teste", user.username, None, json.dumps(resultado, ensure_ascii=False)[:500],
              ip_de(request), conn)
    return {"resultado": resultado}


class DestinoAvisos(BaseModel):
    telegram_chat_id: str | None = Field(None, max_length=64)
    email_para: str | None = Field(None, max_length=400)


@app.put("/notificacoes/destino")
def definir_destino(body: DestinoAvisos, request: Request, user: Usuario = Depends(exigir("gestor"))):
    """Para onde vão os avisos deste provedor (gestor). O bot e o servidor de e-mail são da plataforma."""
    try:
        chat, emails = provedores.validar_destino(body.telegram_chat_id, body.email_para)
    except provedores.ProvedorInvalido as e:
        raise HTTPException(422, str(e))
    with engine.begin() as conn:
        conn.execute(text("UPDATE provedores SET telegram_chat_id = :c, email_para = :e WHERE id = :p"),
                     {"c": chat, "e": emails, "p": user.provedor_id})
        audit("avisos_destino", user.username, None,
              f"telegram: {chat or '-'}; e-mail: {emails or '-'}", ip_de(request), conn)
    return {"telegram_chat_id": chat, "email_para": emails}


# ---------- backup do banco ----------
@app.get("/backups")
def estado_dos_backups(request: Request, user: Usuario = Depends(exigir("noc", "gestor"))):
    """Último backup, quantos estão guardados e a configuração (NOC e gestor da plataforma)."""
    so_plataforma(request, user)
    return {"automatico": bool(settings.backup_enabled and agendador is not None),
            "intervalo_horas": settings.backup_interval_hours, "manter": settings.backup_keep,
            "testa_restauracao": settings.backup_test_restore,
            **backup.resumo(engine, settings.backup_dir)}


@app.post("/backups")
def fazer_backup(request: Request, user: Usuario = Depends(exigir("gestor"))):
    """Backup agora, com o teste de restauração se estiver ligado (gestor da plataforma). Leva alguns segundos."""
    so_plataforma(request, user)
    try:
        info = backup.executar(engine, settings.backup_dir, settings.backup_keep,
                               settings.backup_test_restore, quem=user.username, ip=ip_de(request))
    except Exception as e:
        raise HTTPException(500, f"O backup falhou: {e}")
    if info.get("pulado"):
        raise HTTPException(409, "Já há um backup em andamento. Tente de novo em alguns segundos.")
    return info


# ---------- coletores remotos ----------
class NovoColetor(BaseModel):
    nome: str = Field(max_length=30)


_bearer = HTTPBearer(auto_error=False)


def coletor_atual(request: Request,
                  cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> remoto.Coletor:
    coletor = remoto.autenticar(engine, cred.credentials) if cred else None   # já sabe o provedor
    if coletor is None:
        audit("coletor_negado", None, request.url.path, "token ausente, inválido ou revogado",
              ip_de(request))
        raise HTTPException(401, "Coletor não autenticado", headers={"WWW-Authenticate": "Bearer"})
    return coletor


@app.post("/collectors/register", status_code=201)
def registrar_coletor(body: NovoColetor, request: Request,
                      user: Usuario = Depends(exigir("gestor"))):
    try:
        cid, token = remoto.registrar(engine, body.nome, user.provedor_id)
    except remoto.NomeInvalido as e:
        raise HTTPException(422, str(e))
    except remoto.NomeRepetido as e:
        raise HTTPException(409, str(e))
    audit("coletor_registrado", user.username, body.nome, None, ip_de(request))
    return {"id": cid, "nome": body.nome, "token": token,
            "aviso": "Guarde o token agora: ele não é mostrado de novo."}


@app.get("/collectors")
def listar_coletores(user: Usuario = Depends(exigir("noc", "gestor"))):
    return remoto.listar(engine, user.provedor_id)


@app.post("/collectors/{cid}/revogar")
def revogar_coletor(cid: int, request: Request, user: Usuario = Depends(exigir("gestor"))):
    nome = remoto.revogar(engine, cid, user.provedor_id)
    if nome is None:
        raise HTTPException(404, "Coletor não encontrado")
    audit("coletor_revogado", user.username, nome, None, ip_de(request))
    return {"id": cid, "nome": nome, "situacao": "revogado"}


@app.get("/collectors/config")
def configuracao_do_coletor(coletor: remoto.Coletor = Depends(coletor_atual)):
    return remoto.configuracao(engine, settings.scheduler_interval, coletor.provedor_id)


@app.post("/collectors/lldp")
def receber_lldp(lote: remoto.LoteLldp, coletor: remoto.Coletor = Depends(coletor_atual)):
    """Vizinhos LLDP lidos pelo coletor (substituem a leitura anterior de cada equipamento)."""
    return remoto.receber_lldp(engine, coletor, lote)


@app.post("/collectors/ingest")
def receber_lote(lote: remoto.Lote, request: Request,
                 coletor: remoto.Coletor = Depends(coletor_atual)):
    try:
        return remoto.receber(engine, coletor, lote, ip_de(request))
    except remoto.LoteForaDoTempo as e:
        raise HTTPException(422, str(e))


# ---------- provedores (gestor da plataforma; criar e desativar é pela linha de comando) ----------
@app.get("/provedores")
def listar_provedores(request: Request, user: Usuario = Depends(exigir("gestor"))):
    so_plataforma(request, user)
    return provedores.listar(engine)


# ---------- interface web (arquivos estáticos em backend/web) ----------
WEB = Path(__file__).resolve().parent.parent / "web"
app.mount("/app", StaticFiles(directory=WEB, html=True), name="web")


@app.get("/", include_in_schema=False)
def raiz():
    return RedirectResponse("/app/")