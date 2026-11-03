"""Backup do banco em Python puro, com teste de restauração.

Não usa o pg_dump (binário, bloqueado no Windows de desenvolvimento): o pg8000 fala o COPY
do PostgreSQL. Um backup é um .zip com uma "foto" consistente de todas as tabelas (uma
transação REPEATABLE READ) e um manifesto com a versão do banco (Alembic), o número de
linhas e o SHA-256 de cada tabela.

Restaurar: num banco vazio, as migrações criam o esquema da mesma versão e o COPY recoloca
os dados. O teste de restauração faz isso num banco temporário, confere tabela por tabela
e apaga o banco.
"""
import hashlib
import json
import os
import re
import secrets
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

FORMATO = "provnoc-backup-1"
PREFIXO = "provnoc-"
# ordem das chaves estrangeiras: quem é referenciado vem antes
TABELAS = ["alembic_version", "provedores", "users", "devices", "collectors", "incidents", "incident_events",
           "alerts", "measurements", "topology_imports", "audit_log", "notificacoes", "lldp_vizinhos", "manutencoes",
           "clientes", "onus", "onu_eventos", "onu_sinal", "atendimentos", "atendimento_eventos", "cpes", "acs_tarefas"]
_NOME = re.compile(r"provnoc-\d{8}-\d{6}(-\d+)?\.zip")


class BackupErro(RuntimeError):
    pass


def _tabelas_do_banco(conn) -> set[str]:
    return set(conn.execute(text(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'")).scalars())


def gerar(engine: Engine, pasta: str | Path, agora: datetime | None = None) -> Path:
    """Grava um backup em `pasta` e devolve o caminho do .zip."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    agora = agora or datetime.now(timezone.utc)
    destino = pasta / f"{PREFIXO}{agora:%Y%m%d-%H%M%S}.zip"
    n = 1
    while destino.exists():                     # dois backups no mesmo segundo
        n += 1
        destino = pasta / f"{PREFIXO}{agora:%Y%m%d-%H%M%S}-{n}.zip"
    parcial = destino.with_suffix(".parcial")
    raw = engine.raw_connection()
    try:
        cur = raw.cursor()
        # todas as tabelas vêm do mesmo instante, mesmo com a coleta gravando ao lado
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        cur.execute("SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'")
        no_banco = {r[0] for r in cur.fetchall()}
        if no_banco != set(TABELAS):
            raise BackupErro(f"tabelas sem backup previsto: {sorted(no_banco - set(TABELAS))}; "
                             f"faltando no banco: {sorted(set(TABELAS) - no_banco)}")
        cur.execute("SELECT version_num FROM alembic_version")
        revisao = cur.fetchone()[0]
        manifesto = {"formato": FORMATO, "criado_em": agora.isoformat(timespec="seconds"),
                     "revisao": revisao, "tabelas": {}}
        with zipfile.ZipFile(parcial, "w", zipfile.ZIP_DEFLATED) as zf:
            for tabela in TABELAS:
                with tempfile.TemporaryFile() as tmp:
                    cur.execute(f'COPY "{tabela}" TO STDOUT', stream=tmp)
                    tmp.seek(0)
                    h, linhas = hashlib.sha256(), 0
                    with zf.open(f"{tabela}.copy", "w") as saida:
                        for bloco in iter(lambda: tmp.read(1 << 20), b""):
                            h.update(bloco)
                            linhas += bloco.count(b"\n")   # o COPY escapa as quebras dentro dos valores
                            saida.write(bloco)
                manifesto["tabelas"][tabela] = {"linhas": linhas, "sha256": h.hexdigest()}
            zf.writestr("manifesto.json", json.dumps(manifesto, ensure_ascii=False, indent=2))
        raw.rollback()
    except Exception:
        parcial.unlink(missing_ok=True)
        raise
    finally:
        raw.close()
    os.replace(parcial, destino)                # só aparece com o nome final quando está completo
    return destino


def verificar(arquivo: str | Path) -> dict:
    """Confere o .zip (CRC), o SHA-256 e o número de linhas de cada tabela. Devolve o manifesto."""
    try:
        with zipfile.ZipFile(arquivo) as zf:
            if zf.testzip() is not None:
                raise BackupErro("arquivo corrompido (CRC do zip)")
            manifesto = json.loads(zf.read("manifesto.json"))
            if manifesto.get("formato") != FORMATO:
                raise BackupErro("formato de backup desconhecido")
            for tabela, info in manifesto["tabelas"].items():
                h, linhas = hashlib.sha256(), 0
                with zf.open(f"{tabela}.copy") as f:
                    for bloco in iter(lambda: f.read(1 << 20), b""):
                        h.update(bloco)
                        linhas += bloco.count(b"\n")
                if h.hexdigest() != info["sha256"] or linhas != info["linhas"]:
                    raise BackupErro(f"tabela {tabela} não confere com o manifesto")
    except FileNotFoundError as e:
        raise BackupErro(f"arquivo não encontrado: {arquivo}") from e
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError) as e:
        raise BackupErro(f"backup inválido: {e}") from e
    return manifesto


def _migrar(url: str, revisao: str) -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "migrations"))
    cfg.attributes["url"] = url
    cfg.attributes["sem_log"] = True
    command.upgrade(cfg, revisao)


def restaurar(arquivo: str | Path, url: str) -> dict[str, int]:
    """Restaura num banco VAZIO (recusa se já há tabelas). Devolve as linhas por tabela."""
    manifesto = verificar(arquivo)
    destino = create_engine(url)
    try:
        with destino.connect() as conn:
            if _tabelas_do_banco(conn):
                raise BackupErro("o banco de destino não está vazio: restaure num banco novo")
        _migrar(url, manifesto["revisao"])      # esquema da mesma versão do backup
        raw = destino.raw_connection()
        try:
            cur = raw.cursor()
            # um backup de uma versão anterior não tem as tabelas criadas depois dela
            tabelas = [t for t in TABELAS if t in manifesto["tabelas"] and t != "alembic_version"]
            # as migrações também gravam dados (ex.: o provedor da plataforma): o backup manda
            cur.execute("TRUNCATE " + ", ".join(f'"{t}"' for t in tabelas) + " CASCADE")
            with zipfile.ZipFile(arquivo) as zf:
                for tabela in tabelas:
                    with zf.open(f"{tabela}.copy") as f:
                        cur.execute(f'COPY "{tabela}" FROM STDIN', stream=f)
            # os contadores de id continuam de onde o banco original parou
            cur.execute("SELECT table_name, column_name, pg_get_serial_sequence(quote_ident(table_name), column_name) "
                        "FROM information_schema.columns WHERE table_schema = 'public'")
            for tabela, coluna, seq in cur.fetchall():
                if seq:
                    cur.execute(f'SELECT setval(%s, coalesce(max("{coluna}"), 1), max("{coluna}") IS NOT NULL) '
                                f'FROM "{tabela}"', (seq,))
            raw.commit()
        except Exception:
            raw.rollback()
            raise
        finally:
            raw.close()
        # confere o conteúdo, e não só a contagem: relê cada tabela e compara o SHA-256
        contagem = {}
        raw = destino.raw_connection()
        try:
            cur = raw.cursor()
            for tabela in TABELAS:
                with tempfile.TemporaryFile() as tmp:
                    cur.execute(f'COPY "{tabela}" TO STDOUT', stream=tmp)
                    tmp.seek(0)
                    h, linhas = hashlib.sha256(), 0
                    for bloco in iter(lambda: tmp.read(1 << 20), b""):
                        h.update(bloco)
                        linhas += bloco.count(b"\n")
                info = manifesto["tabelas"][tabela]
                if linhas != info["linhas"] or h.hexdigest() != info["sha256"]:
                    raise BackupErro(f"restauração não confere em {tabela}: {linhas} de {info['linhas']} linhas")
                contagem[tabela] = linhas
            raw.rollback()
        finally:
            raw.close()
    finally:
        destino.dispose()
    return contagem


def testar_restauracao(engine: Engine, arquivo: str | Path) -> dict[str, int]:
    """Restaura o backup num banco temporário, confere e apaga o banco."""
    nome = f"provnoc_teste_restauracao_{secrets.token_hex(4)}"
    url = engine.url.set(database=nome).render_as_string(hide_password=False)
    admin = engine.execution_options(isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{nome}"'))
    try:
        return restaurar(arquivo, url)
    finally:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{nome}" WITH (FORCE)'))


def executar(engine: Engine, pasta: str | Path, manter: int, testar: bool = True,
             quem: str | None = None, ip: str | None = None) -> dict:
    """Backup completo: gera, confere, testa a restauração (opcional), apaga os antigos e
    registra na auditoria. Uma trava impede dois backups ao mesmo tempo, entre processos."""
    from .auth import audit
    from .locks import trava

    try:
        with trava(engine, "backup") as consegui:
            if not consegui:
                return {"pulado": True, "motivo": "outro backup em andamento"}
            arquivo = gerar(engine, pasta)
            manifesto = verificar(arquivo)
            info = {"arquivo": arquivo.name, "em": manifesto["criado_em"], "tamanho": arquivo.stat().st_size,
                    "revisao": manifesto["revisao"],
                    "linhas": sum(t["linhas"] for t in manifesto["tabelas"].values()),
                    "restauracao": None}
            if testar:
                testar_restauracao(engine, arquivo)
                info["restauracao"] = "ok"
            info["apagados"] = [p.name for p in rotacionar(pasta, manter)]
    except Exception as e:
        audit("backup_falha", quem or "agendador", None, str(e)[:500], ip)
        from .notificacoes import enfileirar, link
        with engine.begin() as conn:
            enfileirar(conn, None, "backup_falhou", "Backup do banco falhou",
                       f"O backup feito por {quem or 'agendador'} falhou: {str(e)[:300]}" + link("backup"))
        raise
    audit("backup", quem or "agendador", arquivo.name,
          f"{info['linhas']} linhas, {info['tamanho']} bytes"
          + ("; restauração testada" if testar else "; restauração não testada"), ip)
    return info


def resumo(engine: Engine, pasta: str | Path) -> dict:
    """O que a tela mostra: arquivos guardados e o resultado do último backup (pela auditoria)."""
    arquivos = listar(pasta)
    with engine.connect() as conn:
        ultimo = conn.execute(text(
            "SELECT at, username, action, object, detail FROM audit_log "
            "WHERE action IN ('backup', 'backup_falha') ORDER BY id DESC LIMIT 1")).one_or_none()
    return {
        "guardados": len(arquivos),
        "mais_recente": ({"arquivo": arquivos[0].name, "tamanho": arquivos[0].stat().st_size}
                         if arquivos else None),
        "ultimo_registro": ({"em": ultimo.at, "por": ultimo.username, "ok": ultimo.action == "backup",
                             "arquivo": ultimo.object, "detalhe": ultimo.detail} if ultimo else None),
    }


def listar(pasta: str | Path) -> list[Path]:
    """Backups da pasta, do mais novo para o mais antigo."""
    pasta = Path(pasta)
    if not pasta.is_dir():
        return []
    return sorted((p for p in pasta.iterdir() if _NOME.fullmatch(p.name)), key=lambda p: p.name, reverse=True)


def rotacionar(pasta: str | Path, manter: int) -> list[Path]:
    """Apaga os backups além dos `manter` mais recentes. Devolve os apagados."""
    apagados = listar(pasta)[max(manter, 1):]
    for p in apagados:
        p.unlink()
    return apagados


def precisa(pasta: str | Path, horas: int, agora: datetime | None = None) -> bool:
    """Há mais de `horas` desde o último backup (pela data no nome do arquivo)?"""
    existentes = listar(pasta)
    if not existentes:
        return True
    ultimo = datetime.strptime(existentes[0].name[len(PREFIXO):len(PREFIXO) + 15], "%Y%m%d-%H%M%S")
    agora = agora or datetime.now(timezone.utc)
    return (agora.replace(tzinfo=None) - ultimo).total_seconds() >= horas * 3600
