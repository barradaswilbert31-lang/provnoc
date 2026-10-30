"""Backup do banco: gerar, conferir, restaurar (num banco temporário) e o agendamento."""
import json
import secrets
import time
import zipfile
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app import backup
from app.config import settings
from app.db import engine
from app.locks import trava
from app.main import app
from app.scheduler import Agendador

client = TestClient(app)
DIFICIL = "tab\tquebra\nbarra\\ aspas\" acentuação ç ã 📡 fim"


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "backup_dir", str(tmp_path))
    return tmp_path


@pytest.fixture
def linha_dificil():
    """Uma linha de auditoria com tudo o que costuma quebrar um backup em texto."""
    with engine.begin() as c:
        i = c.execute(text("INSERT INTO audit_log (username, action, detail) VALUES ('teste_bk', 'teste', :d) "
                           "RETURNING id"), {"d": DIFICIL}).scalar()
    yield i
    with engine.begin() as c:
        c.execute(text("DELETE FROM audit_log WHERE username = 'teste_bk' OR action LIKE 'backup%'"))


def _contagens() -> dict[str, int]:
    with engine.connect() as c:
        return {t: c.execute(text(f'SELECT count(*) FROM "{t}"')).scalar() for t in backup.TABELAS}


def _bancos_de_teste() -> int:
    with engine.connect() as c:
        return c.execute(text("SELECT count(*) FROM pg_database WHERE datname LIKE 'provnoc_teste_restauracao%'")).scalar()


# ---------- gerar e conferir ----------
def test_backup_tem_todas_as_tabelas_e_o_manifesto(pasta, linha_dificil):
    antes = _contagens()
    arq = backup.gerar(engine, pasta)
    assert backup._NOME.fullmatch(arq.name)
    m = backup.verificar(arq)
    with engine.connect() as c:
        assert m["revisao"] == c.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert {t: i["linhas"] for t, i in m["tabelas"].items()} == antes
    assert not list(pasta.glob("*.parcial"))


def test_arquivo_adulterado_e_detectado(pasta, tmp_path):
    arq = backup.gerar(engine, pasta)
    falso = tmp_path / "adulterado.zip"
    with zipfile.ZipFile(arq) as orig, zipfile.ZipFile(falso, "w") as novo:
        for item in orig.infolist():
            dados = orig.read(item)
            if item.filename == "users.copy":
                dados = dados.replace(b"noc", b"xxx", 1) + b"99\tintruso\n"
            novo.writestr(item, dados)
    with pytest.raises(backup.BackupErro, match="não confere"):
        backup.verificar(falso)


def test_arquivo_que_nao_e_backup(tmp_path):
    lixo = tmp_path / "provnoc-20260101-000000.zip"
    lixo.write_bytes(b"isto nao e um zip")
    with pytest.raises(backup.BackupErro):
        backup.verificar(lixo)


def test_arquivo_inexistente(tmp_path):
    with pytest.raises(backup.BackupErro, match="não encontrado"):
        backup.verificar(tmp_path / "nao-existe.zip")


def test_tabela_nova_sem_backup_previsto_e_recusada(pasta, monkeypatch):
    monkeypatch.setattr(backup, "TABELAS", [t for t in backup.TABELAS if t != "collectors"])
    with pytest.raises(backup.BackupErro, match="collectors"):
        backup.gerar(engine, pasta)
    assert not list(pasta.iterdir())


# ---------- restaurar ----------
def test_restauracao_devolve_o_conteudo_identico(pasta, linha_dificil):
    arq = backup.gerar(engine, pasta)
    contagem = backup.testar_restauracao(engine, arq)      # compara o SHA-256 de cada tabela
    assert contagem == {t: i["linhas"] for t, i in backup.verificar(arq)["tabelas"].items()}
    assert _bancos_de_teste() == 0                          # o banco temporário foi apagado


def test_restaurado_continua_os_ids_e_guarda_o_texto_dificil(pasta, linha_dificil):
    arq = backup.gerar(engine, pasta)
    nome = f"provnoc_teste_restauracao_{secrets.token_hex(4)}"
    url = engine.url.set(database=nome).render_as_string(hide_password=False)
    admin = engine.execution_options(isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{nome}"'))
    destino = create_engine(url)
    try:
        backup.restaurar(arq, url)
        with destino.begin() as c:
            assert c.execute(text("SELECT detail FROM audit_log WHERE id = :i"), {"i": linha_dificil}).scalar() == DIFICIL
            novo = c.execute(text("INSERT INTO audit_log (action) VALUES ('depois') RETURNING id")).scalar()
            assert novo > c.execute(text("SELECT max(id) FROM audit_log WHERE action <> 'depois'")).scalar()
    finally:
        destino.dispose()
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{nome}" WITH (FORCE)'))


def test_nao_restaura_por_cima_de_um_banco_com_dados(pasta):
    arq = backup.gerar(engine, pasta)
    antes = _contagens()
    with pytest.raises(backup.BackupErro, match="não está vazio"):
        backup.restaurar(arq, settings.database_url)
    assert _contagens() == antes


# ---------- guardar e agendar ----------
def test_rotacao_guarda_os_mais_recentes(tmp_path):
    for dia in range(1, 6):
        (tmp_path / f"provnoc-202610{dia:02d}-030000.zip").write_bytes(b"x")
    (tmp_path / "outro-arquivo.zip").write_bytes(b"x")
    apagados = backup.rotacionar(tmp_path, 3)
    assert [p.name for p in apagados] == ["provnoc-20261002-030000.zip", "provnoc-20261001-030000.zip"]
    assert [p.name for p in backup.listar(tmp_path)][0] == "provnoc-20261005-030000.zip"
    assert (tmp_path / "outro-arquivo.zip").exists()        # só mexe nos backups


def test_precisa_de_backup_conforme_o_intervalo(tmp_path):
    agora = datetime(2026, 10, 30, 12, 0, tzinfo=timezone.utc)
    assert backup.precisa(tmp_path, 24, agora)
    (tmp_path / f"provnoc-{agora - timedelta(hours=2):%Y%m%d-%H%M%S}.zip").write_bytes(b"x")
    assert not backup.precisa(tmp_path, 24, agora)
    assert backup.precisa(tmp_path, 1, agora)


def test_executar_registra_na_auditoria_e_respeita_a_trava(pasta, linha_dificil):
    info = backup.executar(engine, pasta, manter=2, testar=False, quem="teste_bk")
    assert info["arquivo"] and info["restauracao"] is None
    with engine.connect() as c:
        assert c.execute(text("SELECT detail FROM audit_log WHERE action = 'backup' AND object = :o"),
                         {"o": info["arquivo"]}).scalar().endswith("restauração não testada")
    with trava(engine, "backup") as consegui:
        assert consegui
        assert backup.executar(engine, pasta, manter=2, testar=False)["pulado"]


def test_agendador_faz_um_backup_por_intervalo(pasta, linha_dificil):
    ag = Agendador(engine, lambda e: [], "simulacao", 60, 0,
                   backup={"pasta": str(pasta), "manter": 3, "horas": 24, "testar": False})
    ag._backup_se_preciso()
    ag._backup_se_preciso()                                  # o segundo não é necessário ainda
    assert len(backup.listar(pasta)) == 1
    assert ag.estado()["backup_automatico"] is True


def test_agendador_espera_antes_de_tentar_de_novo(pasta, monkeypatch):
    chamadas = []

    def falha(*a, **k):
        chamadas.append(1)
        raise RuntimeError("disco cheio")
    monkeypatch.setattr(backup, "executar", falha)
    ag = Agendador(engine, lambda e: [], "simulacao", 60, 0,
                   backup={"pasta": str(pasta), "manter": 3, "horas": 24, "testar": False})
    ag._backup_se_preciso()
    ag._backup_se_preciso()
    assert len(chamadas) == 1                                # não insiste a cada ciclo


# ---------- API ----------
def test_noc_ve_e_so_o_gestor_faz_backup(autenticar, pasta, linha_dificil):
    noc = autenticar("noc")
    gestor = autenticar("gestor")
    assert client.get("/backups", headers=noc).status_code == 200
    assert client.post("/backups", headers=noc).status_code == 403
    assert client.get("/backups", headers=autenticar("tecnico")).status_code == 403
    r = client.post("/backups", headers=gestor)
    assert r.status_code == 200 and r.json()["restauracao"] == ("ok" if settings.backup_test_restore else None)
    estado = client.get("/backups", headers=gestor).json()
    assert estado["guardados"] == 1 and estado["ultimo_registro"]["ok"] is True
    assert estado["ultimo_registro"]["por"] == "teste_gestor"
