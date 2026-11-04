"""Multi-tenant: um segundo provedor ("teste-b") com uma rede pequena, usuários e coletor próprios.
Cada provedor só vê e só mexe no que é dele, mesmo com nomes de equipamentos repetidos."""
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app import notificacoes, provedores, remoto
from app.config import settings
from app.cycle import DOWN_AFTER, run_cycle, run_cycle_todos
from app.db import engine
from app.main import app
from app.repository import load_rede, restore_all
from app.security import create_token, hash_password

client = TestClient(app)
SENHA_TESTE = "senha-de-teste-123"
_HASH = hash_password(SENHA_TESTE)
SLUG = "teste-b"
# OLT-02 existe nos dois provedores, com clientes diferentes
REDE_B = [("Borda-B", "router", None, "10.99.0.1", 0), ("OLT-02", "olt", "Borda-B", "10.99.0.2", 0),
          ("CTO-B1", "cto", "OLT-02", None, 30)]


def _limpar_b() -> None:
    with engine.begin() as conn:
        p = conn.execute(text("SELECT id FROM provedores WHERE slug = :s"), {"s": SLUG}).scalar()
        if p is None:
            return
        de_b = "(SELECT id FROM devices WHERE provedor_id = :p)"
        conn.execute(text(f"DELETE FROM alerts WHERE device_id IN {de_b}"), {"p": p})
        conn.execute(text("DELETE FROM incident_events WHERE incident_id IN (SELECT id FROM incidents WHERE provedor_id = :p)"), {"p": p})
        conn.execute(text("UPDATE incidents SET merged_into_id = NULL WHERE provedor_id = :p"), {"p": p})
        conn.execute(text("DELETE FROM incidents WHERE provedor_id = :p"), {"p": p})
        for t in ("notificacoes", "topology_imports", "collectors", "audit_log", "users"):
            conn.execute(text(f"DELETE FROM {t} WHERE provedor_id = :p"), {"p": p})
        conn.execute(text("UPDATE devices SET parent_id = NULL WHERE provedor_id = :p"), {"p": p})
        conn.execute(text("DELETE FROM devices WHERE provedor_id = :p"), {"p": p})
        conn.execute(text("DELETE FROM provedores WHERE id = :p"), {"p": p})
        conn.execute(text("DELETE FROM audit_log WHERE username LIKE 'teste\\_b\\_%' OR object = :s"), {"s": SLUG})


@pytest.fixture
def b():
    """Provedor B com rede, um usuário de cada perfil e os cabeçalhos de autenticação."""
    _limpar_b()
    pid = provedores.criar(engine, SLUG, "Fibra Teste B")
    ids = {}
    with engine.begin() as conn:
        for nome, tipo, pai, ip, cl in REDE_B:
            ids[nome] = str(uuid.uuid4())
            conn.execute(text(
                "INSERT INTO devices (id, provedor_id, parent_id, name, type, ip, clients) VALUES "
                "(CAST(:id AS uuid), :p, CAST(:pai AS uuid), :n, :t, CAST(:ip AS inet), :c)"),
                {"id": ids[nome], "p": pid, "pai": ids.get(pai), "n": nome, "t": tipo, "ip": ip, "c": cl})
        for perfil in ("gestor", "noc", "tecnico"):
            conn.execute(text(
                "INSERT INTO users (provedor_id, username, name, password_hash, role) VALUES (:p, :u, :n, :h, :r)"),
                {"p": pid, "u": f"teste_b_{perfil}", "n": f"B {perfil}", "h": _HASH, "r": perfil})
    restore_all(engine)
    yield {"id": pid, **{perfil: {"Authorization": f"Bearer {create_token(f'teste_b_{perfil}')}"}
                         for perfil in ("gestor", "noc", "tecnico")}}
    restore_all(engine)
    _limpar_b()
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE incident_events, incidents RESTART IDENTITY CASCADE"))


@pytest.fixture
def simulacao(monkeypatch):
    monkeypatch.setattr(settings, "enable_simulation", True)


def _nomes(resp) -> set[str]:
    return {d["name"] for d in resp.json()}


# ---------- leitura ----------
def test_me_mostra_o_provedor(b, autenticar):
    me = client.get("/me", headers=b["noc"]).json()
    assert me["provedor"] == {"id": b["id"], "nome": "Fibra Teste B", "plataforma": False,
                              "ficticio": False}
    assert client.get("/me", headers=autenticar("noc")).json()["provedor"]["plataforma"] is True


def test_cada_provedor_ve_so_a_propria_topologia(b, autenticar):
    assert _nomes(client.get("/topology", headers=b["noc"])) == {"Borda-B", "OLT-02", "CTO-B1"}
    da_plataforma = _nomes(client.get("/topology", headers=autenticar("noc")))
    assert "OLT-02" in da_plataforma and "Borda-B" not in da_plataforma and len(da_plataforma) == 18


def test_mesmo_nome_em_dois_provedores_e_dois_equipamentos(b, autenticar):
    olt_b = client.get("/devices/OLT-02", headers=b["noc"]).json()
    olt_a = client.get("/devices/OLT-02", headers=autenticar("noc")).json()
    assert olt_b["parent"] == "Borda-B" and olt_b["clients_total"] == 30
    assert olt_a["parent"] == "POP-A" and olt_a["clients_total"] == 240
    assert client.get("/devices/Borda-B", headers=autenticar("noc")).status_code == 404
    assert client.get("/devices/Borda-B/measurements", headers=autenticar("noc")).status_code == 404


# ---------- ciclo e chamados ----------
def test_falha_no_provedor_b_abre_chamado_so_para_ele(b, autenticar, simulacao):
    assert client.post("/simulate/falha/OLT-02", headers=b["noc"]).status_code == 200
    r = client.post(f"/simulate/ciclo?n={DOWN_AFTER}", headers=b["noc"]).json()
    [inc] = r["incidentes"]
    assert inc["root"] == "OLT-02" and inc["clients"] == 30 and inc["priority"] == "Baixa"

    a = autenticar("noc")
    assert client.get("/incidents", headers=a).json() == []
    assert client.get(f"/incidents/{inc['id']}", headers=a).status_code == 404
    assert client.patch(f"/incidents/{inc['id']}", json={"status": "in_progress"}, headers=a).status_code == 404
    assert load_rede(engine)["OLT-02"].status == "up"                    # a OLT-02 da plataforma segue no ar
    assert client.get("/devices/OLT-02", headers=b["noc"]).json()["status"] == "down"
    # o mesmo chamado continua acessível para o dono
    assert client.patch(f"/incidents/{inc['id']}", json={"status": "in_progress"},
                        headers=b["noc"]).json()["status"] == "in_progress"
    assert client.get("/metrics/correlation", headers=a).json()["alertas_brutos"] == 0


def test_ciclo_do_agendador_roda_cada_provedor_separado(b, monkeypatch):
    # "todos" fica restrito à plataforma e ao provedor de teste: o teste não mexe em outros
    # provedores que existam no banco de desenvolvimento
    from app import repository
    monkeypatch.setattr(repository, "ativos", lambda e: [provedores.principal(e), b["id"]])
    with engine.begin() as conn:
        conn.execute(text("UPDATE devices SET sim_fault = true WHERE provedor_id = :p AND name = 'OLT-02'"),
                     {"p": b["id"]})
    for _ in range(DOWN_AFTER):
        run_cycle(engine)                                  # sem provedor: só o da plataforma
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM incidents WHERE status = 'open'")).scalar() == 0
    for _ in range(DOWN_AFTER):
        run_cycle_todos(engine)                            # o agendador: cada provedor
    with engine.connect() as conn:
        donos = conn.execute(text("SELECT provedor_id FROM incidents WHERE status = 'open'")).scalars().all()
    assert donos == [b["id"]]


def test_o_pai_precisa_ser_do_mesmo_provedor(b):
    with pytest.raises(DBAPIError, match="fk_devices_pai_mesmo_provedor"):
        with engine.begin() as conn:
            conn.execute(text(
                "UPDATE devices SET parent_id = (SELECT id FROM devices WHERE name = 'POP-A' AND provedor_id = "
                "(SELECT id FROM provedores WHERE plataforma)) WHERE provedor_id = :p AND name = 'CTO-B1'"),
                {"p": b["id"]})


# ---------- usuários e auditoria ----------
def test_gestor_so_administra_usuarios_do_proprio_provedor(b, autenticar):
    a_gestor = autenticar("gestor")
    usuarios_b = {u["username"] for u in client.get("/users", headers=b["gestor"]).json()}
    assert usuarios_b == {"teste_b_gestor", "teste_b_noc", "teste_b_tecnico"}
    alvo = next(u["id"] for u in client.get("/users", headers=a_gestor).json() if u["username"] == "teste_gestor")
    assert client.patch(f"/users/{alvo}", json={"active": False}, headers=b["gestor"]).status_code == 404
    assert client.post(f"/users/{alvo}/senha", json={"senha_nova": "outra-senha-forte-1"},
                       headers=b["gestor"]).status_code == 404
    assert client.post(f"/users/{alvo}/2fa/desativar", headers=b["gestor"]).status_code == 404

    novo = client.post("/users", json={"username": "teste_b_novo", "name": "Novo B", "password": "senha-forte-do-b-1",
                                       "role": "noc"}, headers=b["gestor"])
    assert novo.status_code == 201
    assert client.get("/me", headers={"Authorization": f"Bearer {create_token('teste_b_novo')}"}).json()["provedor"]["id"] == b["id"]
    assert "teste_b_novo" not in {u["username"] for u in client.get("/users", headers=a_gestor).json()}


def test_auditoria_separada(b, autenticar):
    client.get("/backups", headers=b["gestor"])                      # negado: vira auditoria do B
    a_gestor = autenticar("gestor")
    client.get("/audit", headers=a_gestor)
    linhas_b = client.get("/audit", headers=b["gestor"]).json()
    assert linhas_b and all(l["username"].startswith("teste_b_") for l in linhas_b)
    assert not any((l["username"] or "").startswith("teste_b_") for l in client.get("/audit?limit=500", headers=a_gestor).json())


# ---------- coletores ----------
def test_coletor_so_mede_e_so_atualiza_o_proprio_provedor(b, autenticar):
    r = client.post("/collectors/register", json={"nome": "teste-pop"}, headers=b["gestor"])
    assert r.status_code == 201
    token, cid = r.json()["token"], r.json()["id"]
    # o mesmo nome pode existir em outro provedor
    r_a = client.post("/collectors/register", json={"nome": "teste-pop"}, headers=autenticar("gestor"))
    assert r_a.status_code == 201
    try:
        assert [c["nome"] for c in client.get("/collectors", headers=b["noc"]).json()] == ["teste-pop"]
        assert cid not in [c["id"] for c in client.get("/collectors", headers=autenticar("noc")).json()]
        assert client.post(f"/collectors/{cid}/revogar", headers=autenticar("gestor")).status_code == 404

        coletor = {"Authorization": f"Bearer {token}"}
        alvos = {a["name"] for a in client.get("/collectors/config", headers=coletor).json()["alvos"]}
        assert alvos == {"Borda-B", "OLT-02"}
        agora = datetime.now(timezone.utc).isoformat()
        lote = {"sent_at": agora, "items": [{"device": "OLT-02", "icmp": {"ok": False}},
                                            {"device": "Borda-B", "icmp": {"ok": True}},
                                            {"device": "POP-A", "icmp": {"ok": False}}]}
        for _ in range(DOWN_AFTER):
            resp = client.post("/collectors/ingest", json=lote, headers=coletor).json()
        assert resp["ignorados"] == ["POP-A"]                            # equipamento de outro provedor
        assert client.get("/devices/OLT-02", headers=b["noc"]).json()["status"] == "down"
        assert load_rede(engine)["OLT-02"].status == "up" and load_rede(engine)["POP-A"].status == "up"
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM collectors WHERE id = :i"), {"i": r_a.json()["id"]})


# ---------- importação ----------
def test_importacao_vale_dentro_do_provedor(b, autenticar):
    # IP 10.20.0.11 é da OLT-01 da plataforma: em outro provedor não é repetido
    csv = "nome,tipo,pai,ip\nOLT-01,olt,Borda-B,10.20.0.11\n"
    previa = client.post("/topology/import/preview", json={"conteudo": csv}, headers=b["noc"]).json()
    assert previa["valido"] and previa["resumo"]["criar"] == 1
    r = client.post("/topology/import", json={"conteudo": csv}, headers=b["noc"]).json()
    assert r["criados"] == 1
    a = autenticar("noc")
    assert [i["id"] for i in client.get("/topology/imports", headers=a).json()].count(r["importacao"]) == 0
    assert client.post(f"/topology/imports/{r['importacao']}/desfazer", headers=a).status_code == 404
    assert load_rede(engine)["OLT-01"].parent == "POP-A"                 # a da plataforma não mudou
    assert client.post(f"/topology/imports/{r['importacao']}/desfazer", headers=b["noc"]).json()["removidos"] == 1


# ---------- recursos da plataforma ----------
def test_backup_zabbix_e_provedores_so_para_a_plataforma(b, autenticar):
    assert client.get("/backups", headers=b["gestor"]).status_code == 403
    assert client.post("/backups", headers=b["gestor"]).status_code == 403
    assert client.get("/provedores", headers=b["gestor"]).status_code == 403
    assert client.get("/topology/import/zabbix", headers=b["noc"]).json()["configurado"] is False
    assert client.post("/topology/import/zabbix/preview", headers=b["noc"]).status_code == 403
    lista = client.get("/provedores", headers=autenticar("gestor")).json()
    linha_b = next(p for p in lista if p["slug"] == SLUG)
    assert linha_b["equipamentos"] == 3 and linha_b["usuarios"] == 3 and not linha_b["plataforma"]


# ---------- avisos ----------
def test_avisos_vao_para_o_destino_de_cada_provedor(b, autenticar, simulacao, monkeypatch):
    enviados = []
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr("123:abc"))
    monkeypatch.setattr(settings, "telegram_chat_id", "-100plataforma")
    monkeypatch.setattr(settings, "smtp_host", None)
    monkeypatch.setitem(notificacoes.ENVIAR, "telegram", lambda titulo, texto, chat: enviados.append((chat, titulo)))
    with engine.begin() as conn:
        conn.execute(text("UPDATE notificacoes SET estado = 'sem_canal' WHERE estado = 'pendente'"))

    # sem destino próprio, o B fica sem canal (o chat do .env é só da plataforma)
    assert client.get("/notificacoes", headers=b["noc"]).json()["canais"]["telegram"] is False
    assert client.put("/notificacoes/destino", json={"telegram_chat_id": "nao-e-chat"},
                      headers=b["gestor"]).status_code == 422
    assert client.put("/notificacoes/destino", json={"telegram_chat_id": "-100777"}, headers=b["noc"]).status_code == 403
    r = client.put("/notificacoes/destino", json={"telegram_chat_id": " -100777 ", "email_para": "noc@b.net; x@b.net"},
                   headers=b["gestor"])
    assert r.json() == {"telegram_chat_id": "-100777", "email_para": "noc@b.net, x@b.net"}

    client.post("/simulate/falha/OLT-02", headers=b["noc"])
    client.post(f"/simulate/ciclo?n={DOWN_AFTER}", headers=b["noc"])
    notificacoes.despachar(engine)
    assert [c for c, t in enviados if "OLT-02 fora do ar" in t] == ["-100777"]
    tela_b = client.get("/notificacoes", headers=b["noc"]).json()
    assert tela_b["canais"]["telegram"] and tela_b["destino"]["telegram_chat_id"] == "-100777"
    assert [n["tipo"] for n in tela_b["recentes"]] == ["chamado_aberto"]
    da_plataforma = {n["id"] for n in client.get("/notificacoes", headers=autenticar("noc")).json()["recentes"]}
    assert tela_b["recentes"][0]["id"] not in da_plataforma


# ---------- provedor desativado ----------
def test_provedor_desativado_nao_entra_nem_coleta(b):
    token = client.post("/collectors/register", json={"nome": "teste-off"}, headers=b["gestor"]).json()["token"]
    with pytest.raises(provedores.ProvedorInvalido):
        provedores.definir_ativo(engine, provedores.principal(engine), False)
    provedores.definir_ativo(engine, b["id"], False)
    assert client.get("/me", headers=b["noc"]).status_code == 401
    assert client.post("/auth/login", data={"username": "teste_b_noc", "password": SENHA_TESTE}).status_code == 401
    assert client.get("/collectors/config", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert remoto.autenticar(engine, token) is None
    provedores.definir_ativo(engine, b["id"], True)
    assert client.post("/auth/login", data={"username": "teste_b_noc", "password": SENHA_TESTE}).status_code == 200


def test_validacao_do_cadastro():
    for slug in ("A", "com espaço", "x" * 31, "-comeca"):
        with pytest.raises(provedores.ProvedorInvalido):
            provedores.criar(engine, slug, "Nome")
    with pytest.raises(provedores.ProvedorInvalido):
        provedores.criar(engine, "principal", "Repetido")
    assert provedores.validar_destino("@canal_do_noc", "") == ("@canal_do_noc", None)
    with pytest.raises(provedores.ProvedorInvalido):
        provedores.renomear(engine, provedores.principal(engine), " ")
    with pytest.raises(provedores.ProvedorInvalido):
        provedores.validar_destino(None, "sem-arroba")
