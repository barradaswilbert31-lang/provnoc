"""Rede de acesso (FTTH): cadastro de clientes, leitura das ONUs, cor, correlação pelas ONUs,
alerta preventivo, ficha do cliente e atendimento. Tudo num provedor temporário, isolado."""
import socket
import threading
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import acesso, adaptadores, atendimento, clientes, demo_ftth, snmpsim
from app.acesso import Limites, classificar
from app.cycle import run_cycle
from app.db import engine
from app.main import app
from app.security import create_token, hash_password

client = TestClient(app)
SLUG = "teste-ftth"
REDE = [("T-Borda", "router", None), ("T-OLT", "olt", "T-Borda"), ("T-PON1", "pon", "T-OLT"),
        ("T-CTO1a", "cto", "T-PON1"), ("T-CTO1b", "cto", "T-PON1"), ("T-PON2", "pon", "T-OLT"),
        ("T-CTO2a", "cto", "T-PON2")]
POR_CTO = 4


@pytest.fixture
def ftth():
    """Provedor temporário com 3 CTOs de 4 ONUs, lidas pelo simulador de OLT."""
    from app import provedores
    demo_ftth.apagar(engine, SLUG)
    pid = provedores.criar(engine, SLUG, "Teste FTTH")
    with engine.begin() as conn:
        for u, perfil in (("teste_ftth_noc", "noc"), ("teste_ftth_gestor", "gestor"), ("teste_ftth_tec", "tecnico")):
            conn.execute(text("INSERT INTO users (provedor_id, username, name, password_hash, role) "
                              "VALUES (:p, :u, :u, :h, :r)"), {"p": pid, "u": u, "h": hash_password("x" * 12), "r": perfil})
        ids = {}
        for nome, tipo, pai in REDE:
            ids[nome] = conn.execute(text(
                "INSERT INTO devices (id, provedor_id, name, type, parent_id, adaptador) "
                "VALUES (gen_random_uuid(), :p, :n, :t, :pai, :a) "
                "RETURNING id"), {"p": pid, "n": nome, "t": tipo, "pai": ids.get(pai),
                                  "a": "simulado" if tipo == "olt" else None}).scalar_one()
        n = 0
        for nome, tipo, _ in REDE:
            if tipo != "cto":
                continue
            for _ in range(POR_CTO):
                n += 1
                cid = conn.execute(text("INSERT INTO clientes (provedor_id, codigo, criado_por) VALUES (:p, :c, 't') "
                                        "RETURNING id"), {"p": pid, "c": f"C{n:03d}"}).scalar_one()
                conn.execute(text("INSERT INTO onus (provedor_id, numero_serie, cliente_id, device_id) "
                                  "VALUES (:p, :s, :c, :d)"), {"p": pid, "s": f"TEST{n:08X}", "c": cid, "d": ids[nome]})
    yield pid
    demo_ftth.apagar(engine, SLUG)


def h(usuario="teste_ftth_noc"):
    return {"Authorization": f"Bearer {create_token(usuario)}"}


def ciclos(pid, n=1):
    resumo = []
    for _ in range(n):
        resumo += run_cycle(engine, provedor=pid)
    return resumo


def cliente_id(pid, codigo):
    with engine.connect() as conn:
        return conn.execute(text("SELECT id FROM clientes WHERE provedor_id = :p AND codigo = :c"),
                            {"p": pid, "c": codigo}).scalar_one()


def sim(pid, codigos, falha=None, aten=0.0):
    with engine.begin() as conn:
        conn.execute(text("UPDATE onus SET sim_falha = :f, sim_atenuacao = :a FROM clientes c "
                          "WHERE c.id = onus.cliente_id AND c.provedor_id = :p AND c.codigo = ANY(CAST(:c AS text[]))"),
                     {"f": falha, "a": aten, "p": pid, "c": codigos})


def ativos(pid):
    with engine.connect() as conn:
        return conn.execute(text(
            "SELECT i.id, d.name AS raiz, i.causa_provavel, i.suppressed_count FROM incidents i "
            "JOIN devices d ON d.id = i.root_device_id WHERE i.provedor_id = :p "
            "AND i.status IN ('open','in_progress','waiting') ORDER BY i.id"), {"p": pid}).all()


CTO1A = [f"C{i:03d}" for i in range(1, 5)]
PON1 = [f"C{i:03d}" for i in range(1, 9)]


# ---------- cor do cliente ----------
@pytest.mark.parametrize("status,rx,quedas,situacao,cor", [
    ("online", -19.0, 0, "ativo", "verde"),
    ("online", -25.5, 0, "ativo", "amarelo"),
    ("online", -27.5, 0, "ativo", "vermelho"),
    ("online", -7.0, 0, "ativo", "vermelho"),
    ("online", -19.0, 3, "ativo", "amarelo"),
    ("offline", None, 0, "ativo", "vermelho"),
    ("sem_leitura", None, 0, "ativo", "cinza"),
    ("offline", None, 0, "suspenso", "cinza"),
])
def test_classificar(status, rx, quedas, situacao, cor):
    assert classificar(status, rx, quedas, situacao, Limites())[0] == cor


def test_limites_configuraveis_mudam_a_cor():
    classe_c = Limites(bom=-28.0, minimo=-30.0)
    assert classificar("online", -27.5, 0, "ativo", Limites())[0] == "vermelho"
    assert classificar("online", -27.5, 0, "ativo", classe_c)[0] == "verde"


# ---------- cadastro ----------
def test_cadastro_valida_e_impede_duplicados(ftth):
    r = client.post("/clientes", headers=h(), json={"codigo": "NOVO-1", "onu": "hwtc-1a2b3c4d", "ponto": "T-CTO1a"})
    assert r.status_code == 201 and r.json()["onu"] == "HWTC1A2B3C4D"   # nº de série normalizado
    assert client.post("/clientes", headers=h(), json={"codigo": "NOVO-1"}).status_code == 422
    r = client.post("/clientes", headers=h(), json={"codigo": "NOVO-2", "onu": "HWTC1A2B3C4D", "ponto": "T-CTO1b"})
    assert r.status_code == 422 and "outro cliente" in r.json()["detail"]
    r = client.post("/clientes", headers=h(), json={"codigo": "NOVO-3", "onu": "HWTC00000001", "ponto": "T-OLT"})
    assert r.status_code == 422 and "CTO ou porta PON" in r.json()["detail"]
    assert client.post("/clientes", headers=h("teste_ftth_tec"), json={"codigo": "X1"}).status_code == 403


def test_cadastro_nao_tem_dados_pessoais():
    """LGPD: o cadastro só tem código do ERP, plano, situação e ONU."""
    with engine.connect() as conn:
        colunas = set(conn.execute(text("SELECT column_name FROM information_schema.columns "
                                        "WHERE table_name = 'clientes'")).scalars())
    assert not colunas & {"nome", "cpf", "documento", "telefone", "email", "endereco"}


def test_importacao_ignora_colunas_pessoais_e_e_tudo_ou_nada(ftth):
    csv = ("Código;Nome;CPF;Serial ONU;CTO;Plano;Situação\n"
           "900;Maria;123.456.789-00;ABCD00000001;t-cto-1a;500 Mega;Ativo\n"
           "901;João;987.654.321-00;ABCD00000002;T-CTO2a;1 Giga;Suspenso\n")
    r = client.post("/clientes/importar", headers=h(), json={"csv": csv}).json()
    assert r["criar"] == 2 and r["total_erros"] == 0 and set(r["colunas_ignoradas"]) == {"Nome", "CPF"}
    ruim = csv + "902;Ana;111;ABCD00000001;T-CTO1a;;Ativo\n"          # ONU repetida
    r = client.post("/clientes/importar", headers=h(), json={"csv": ruim, "aplicar": True})
    assert r.status_code == 422
    assert client.get("/clientes?q=900", headers=h()).json()["total"] == 0   # nada gravado
    r = client.post("/clientes/importar", headers=h(), json={"csv": csv, "aplicar": True}).json()
    assert r["aplicado"]
    c = client.get("/clientes?q=900", headers=h()).json()["itens"][0]
    assert c["ponto"] == "T-CTO1a" and c["plano"] == "500 Mega"           # "t-cto-1a" casou com a CTO
    with engine.connect() as conn:
        textos = " ".join(conn.execute(text("SELECT coalesce(detail, '') || object FROM audit_log "
                                            "WHERE action = 'clientes_importados' ORDER BY id DESC LIMIT 1")).scalars())
    assert "Maria" not in textos and "123.456" not in textos


def test_recontar_usa_o_cadastro(ftth):
    with engine.begin() as conn:
        conn.execute(text("UPDATE clientes SET situacao = 'cancelado' WHERE provedor_id = :p AND codigo = 'C001'"),
                     {"p": ftth})
    r = client.post("/clientes/recontar", headers=h()).json()
    agora = {a["ponto"]: a["agora"] for a in r["alterados"]}
    assert agora == {"T-CTO1a": 3, "T-CTO1b": 4, "T-CTO2a": 4}


def test_outro_provedor_nao_ve_os_clientes(ftth, autenticar):
    cid = cliente_id(ftth, "C001")
    plataforma = autenticar("noc")
    assert client.get(f"/clientes/{cid}", headers=plataforma).status_code == 404
    assert all(i["codigo"] != "C001" for i in client.get("/clientes", headers=plataforma).json()["itens"])


# ---------- leitura das ONUs ----------
def test_primeiro_ciclo_le_as_onus_e_grava_o_sinal(ftth):
    ciclos(ftth)
    r = client.get("/clientes", headers=h()).json()
    assert r["por_cor"]["verde"] == 12
    c = r["itens"][0]
    assert c["status"] == "online" and -23.5 <= c["rx_dbm"] <= -13.5
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM onu_sinal s JOIN onus o ON o.id = s.onu_id "
                                 "WHERE o.provedor_id = :p"), {"p": ftth}).scalar() == 12
    ciclos(ftth)                       # ruído pequeno: o histórico não cresce a cada ciclo
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM onu_sinal s JOIN onus o ON o.id = s.onu_id "
                                 "WHERE o.provedor_id = :p"), {"p": ftth}).scalar() == 12


def test_queda_isolada_nao_abre_chamado(ftth):
    ciclos(ftth)
    sim(ftth, ["C001"], "los")
    ciclos(ftth, 4)
    assert ativos(ftth) == []
    c = client.get(f"/clientes/{cliente_id(ftth, 'C001')}", headers=h()).json()
    assert c["cor"] == "vermelho" and c["motivo"] == "los" and len(c["quedas"]) == 1
    assert c["sugestao"]["codigo"] == "visita"


def test_cto_com_metade_das_onus_fora_abre_chamado_por_los(ftth):
    ciclos(ftth)
    sim(ftth, CTO1A[:2], "los")                       # 2 de 4: metade
    ciclos(ftth, 3)
    inc = ativos(ftth)
    assert [i.raiz for i in inc] == ["T-CTO1a"]
    assert "2 de 4 ONUs" in inc[0].causa_provavel and "fibra" in inc[0].causa_provavel


def test_cto_inteira_cortada_aponta_a_cto_e_nao_a_porta(ftth):
    """A porta PON1 tem duas CTOs: a CTO1a toda fora é metade das ONUs da porta, mas a causa raiz
    é a CTO (achado do piloto de laboratório)."""
    ciclos(ftth)
    sim(ftth, CTO1A, "los")
    ciclos(ftth, 3)
    assert [i.raiz for i in ativos(ftth)] == ["T-CTO1a"]


def test_falta_de_energia_numa_porta_pon(ftth):
    ciclos(ftth)
    sim(ftth, PON1, "dying_gasp")
    ciclos(ftth, 3)
    inc = ativos(ftth)
    assert [i.raiz for i in inc] == ["T-PON1"] and inc[0].suppressed_count == 2   # as duas CTOs suprimidas
    assert "falta de energia" in inc[0].causa_provavel
    # a ficha de cada cliente da porta mostra a falha coletiva, e a sugestão é vincular
    c = client.get(f"/clientes/{cliente_id(ftth, 'C005')}", headers=h()).json()
    assert c["falha_coletiva"]["raiz"] == "T-PON1" and c["sugestao"]["codigo"] == "vincular"
    # cliente de outra porta não é afetado
    c = client.get(f"/clientes/{cliente_id(ftth, 'C009')}", headers=h()).json()
    assert c["falha_coletiva"] is None and c["cor"] == "verde"


def test_olt_sem_resposta_deixa_as_onus_cinza(ftth):
    ciclos(ftth)
    with engine.begin() as conn:
        conn.execute(text("UPDATE devices SET sim_fault = true WHERE provedor_id = :p AND name <> 'T-Borda'"),
                     {"p": ftth})
    ciclos(ftth, 3)
    assert [i.raiz for i in ativos(ftth)] == ["T-OLT"]
    r = client.get("/clientes", headers=h()).json()
    assert r["por_cor"]["cinza"] == 12               # sem leitura: não tira conclusão
    c = client.get(f"/clientes/{cliente_id(ftth, 'C001')}", headers=h()).json()
    assert c["falha_coletiva"]["raiz"] == "T-OLT"


def test_alerta_preventivo_de_sinal(ftth):
    ciclos(ftth)
    with engine.begin() as conn:
        conn.execute(text("UPDATE onus SET sim_atenuacao = 30 WHERE provedor_id = :p"), {"p": ftth})
        conn.execute(text("UPDATE onus SET sim_atenuacao = 0 WHERE provedor_id = :p AND device_id NOT IN "
                          "(SELECT id FROM devices WHERE name = 'T-CTO2a')"), {"p": ftth})
    ciclos(ftth)
    r = client.get("/acesso/resumo", headers=h()).json()
    assert [a["ponto"] for a in r["preventivos"]] == ["T-PON2"]   # a CTO não repete o aviso da porta
    assert r["totais"]["vermelho"] == 4 and ativos(ftth) == []    # sinal ruim não abre chamado


# ---------- atendimento ----------
def test_atendimento_segue_a_sugestao_ou_exige_justificativa(ftth):
    ciclos(ftth)
    cid = cliente_id(ftth, "C002")
    r = client.post(f"/clientes/{cid}/atendimentos", headers=h(), json={"encaminhamento": "visita"})
    assert r.status_code == 422 and "diferente do sugerido" in r.json()["detail"]
    r = client.post(f"/clientes/{cid}/atendimentos", headers=h(), json={"canal": "whatsapp"}).json()
    assert r["sugestao"] == "remoto" and r["estado"] == "remoto" and r["retrato"]["cor"] == "verde"
    amanha = (date.today() + timedelta(days=1)).isoformat()
    r = client.post(f"/atendimentos/{r['id']}/visita", headers=h(), json={"data_visita": amanha, "turno": "tarde"}).json()
    assert r["estado"] == "visita"
    # o técnico vê a visita, assume e resolve; com a conexão verde não precisa justificar
    assert any(a["id"] == r["id"] for a in client.get("/atendimentos", headers=h("teste_ftth_tec")).json())
    assert client.post(f"/atendimentos/{r['id']}/cancelar", headers=h("teste_ftth_tec"),
                       json={"nota": "x"}).status_code == 403
    r = client.post(f"/atendimentos/{r['id']}/resolver", headers=h("teste_ftth_tec"),
                    json={"diagnostico": "roteador_wifi", "solucao": "canal do Wi-Fi trocado"}).json()
    assert r["estado"] == "resolvido" and r["tecnico"] == "teste_ftth_tec" and r["acertou"] is True
    m = client.get("/atendimentos/metricas", headers=h()).json()
    assert m["avaliados"] == 1 and m["acerto_sugestao"] == 100.0 and m["visitas_evitaveis"] == 1


def test_fechar_exige_justificativa_se_a_conexao_nao_esta_verde(ftth):
    ciclos(ftth)
    sim(ftth, ["C003"], "los")
    ciclos(ftth)
    cid = cliente_id(ftth, "C003")
    a = client.post(f"/clientes/{cid}/atendimentos", headers=h(), json={}).json()
    assert a["sugestao"] == "visita"
    r = client.post(f"/atendimentos/{a['id']}/resolver", headers=h(), json={"diagnostico": "drop_conector"})
    assert r.status_code == 422 and "não está verde" in r.json()["detail"]
    sim(ftth, ["C003"], None)
    ciclos(ftth)
    r = client.post(f"/atendimentos/{a['id']}/resolver", headers=h(), json={"diagnostico": "drop_conector"})
    assert r.status_code == 200 and r.json()["cor_ao_fechar"] == "verde"


def test_vinculados_fecham_em_lote_quando_a_rede_volta(ftth):
    ciclos(ftth)
    sim(ftth, PON1, "los")
    ciclos(ftth, 3)
    inc = ativos(ftth)[0]
    ids = []
    for cod in ("C001", "C006"):
        a = client.post(f"/clientes/{cliente_id(ftth, cod)}/atendimentos", headers=h(), json={}).json()
        assert a["estado"] == "vinculado" and a["incident_id"] == inc.id
        ids.append(a["id"])
    assert client.post(f"/incidents/{inc.id}/atendimentos/fechar-verdes", headers=h()).status_code == 422
    sim(ftth, PON1, None)
    sim(ftth, ["C006"], "los")                         # este cliente tinha outro defeito
    ciclos(ftth, 3)
    assert ativos(ftth) == []
    r = client.post(f"/incidents/{inc.id}/atendimentos/fechar-verdes", headers=h()).json()
    assert r["fechados"] == [atendimento.codigo(ids[0])]
    assert [p["code"] for p in r["pendentes"]] == [atendimento.codigo(ids[1])]


def test_escalar_sem_falha_avisa_o_noc(ftth):
    ciclos(ftth)
    sim(ftth, ["C004"], "los")
    ciclos(ftth)
    a = client.post(f"/clientes/{cliente_id(ftth, 'C004')}/atendimentos", headers=h(), json={}).json()
    r = client.post(f"/atendimentos/{a['id']}/escalar", headers=h("teste_ftth_tec"), json={})
    assert r.status_code == 422                        # precisa dizer o que encontrou
    r = client.post(f"/atendimentos/{a['id']}/escalar", headers=h("teste_ftth_tec"),
                    json={"nota": "CTO sem sinal na porta 3"}).json()
    assert r["estado"] == "escalado"
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM notificacoes WHERE provedor_id = :p "
                                 "AND tipo = 'atendimento_escalado'"), {"p": ftth}).scalar() == 1


def test_sugestoes():
    base = {"onu": "X", "situacao": "ativo", "status": "online", "motivo": None, "cor": "verde",
            "porque": "", "sinal_fora": False}
    assert atendimento.sugerir(base, None)["codigo"] == "remoto"
    assert atendimento.sugerir({**base, "status": "offline", "motivo": "dying_gasp"}, None)["codigo"] == "orientar"
    assert atendimento.sugerir({**base, "status": "offline", "motivo": "los"}, None)["codigo"] == "visita"
    assert atendimento.sugerir({**base, "status": "sem_leitura"}, None)["codigo"] == "verificar_olt"
    assert atendimento.sugerir({**base, "cor": "amarelo", "sinal_fora": True}, None)["codigo"] == "visita"
    assert atendimento.sugerir(base, {"raiz": "PON", "code": "INC-0001"})["codigo"] == "vincular"


def test_simulacao_pela_api(ftth, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "enable_simulation", True)
    ciclos(ftth)
    cid = cliente_id(ftth, "C001")
    assert client.post(f"/simulate/onu/{cid}/energia", headers=h("teste_ftth_gestor")).status_code == 403
    assert client.post(f"/simulate/onu/{cid}/energia", headers=h()).status_code == 200
    r = client.post("/simulate/ponto/T-PON2/atenuar", headers=h()).json()
    assert r["onus"] == 4
    ciclos(ftth)
    c = client.get(f"/clientes/{cid}", headers=h()).json()
    assert c["motivo"] == "dying_gasp" and c["sugestao"]["codigo"] == "orientar"


def test_desfazer_importacao_nao_apaga_ponto_com_onu():
    """Uma CTO criada por importação e que já tem ONU não some ao desfazer (ver topology_import)."""
    import inspect
    from app import topology_import
    assert "FROM onus o WHERE o.device_id = d.id" in inspect.getsource(topology_import.desfazer)


# ---------- adaptador SNMP ----------
def test_adaptador_snmp_le_a_tabela_de_onus():
    base = adaptadores.LAB
    mib = {f"{base}.2.1.1": ("str", "ABCD00000001"), f"{base}.3.1.1": ("int", 1), f"{base}.4.1.1": ("int", -1932),
           f"{base}.5.1.1": ("int", 0),
           f"{base}.2.1.2": ("str", "ABCD00000002"), f"{base}.3.1.2": ("int", 2),
           f"{base}.4.1.2": ("int", 2147483647), f"{base}.5.1.2": ("int", 2)}
    proximo = snmpsim.proximo_em(list(mib), mib.get)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    s.settimeout(0.2)
    parar = threading.Event()

    def servir():
        while not parar.is_set():
            try:
                dados, de = s.recvfrom(4096)
            except OSError:
                continue
            r = snmpsim.responder(dados, "comunidade-teste", mib.get, proximo)
            if r:
                s.sendto(r, de)
    t = threading.Thread(target=servir, daemon=True)
    t.start()
    try:
        a = adaptadores.Snmp(adaptadores.PERFIL_LAB, "teste", porta=s.getsockname()[1],
                             credencial="comunidade-teste", timeout=1.0)
        lidas = {l.serie: l for l in a.ler(adaptadores.Olt("OLT", "127.0.0.1"))}
    finally:
        parar.set()
        t.join(1)
        s.close()
    assert lidas["ABCD00000001"].status == "online" and lidas["ABCD00000001"].rx_dbm == -19.3
    assert lidas["ABCD00000002"].status == "offline" and lidas["ABCD00000002"].motivo == "dying_gasp"


def test_adaptador_sem_snmp_falha_sem_conclusao():
    a = adaptadores.Snmp(adaptadores.PERFIL_LAB, "teste", credencial="")
    with pytest.raises(adaptadores.LeituraFalhou):
        a.ler(adaptadores.Olt("OLT", "127.0.0.1"))


def test_retencao_apaga_sinal_antigo(ftth):
    from app.retention import limpar
    ciclos(ftth)
    with engine.begin() as conn:
        conn.execute(text("UPDATE onu_sinal SET at = now() - interval '91 days' FROM onus o "
                          "WHERE o.id = onu_sinal.onu_id AND o.provedor_id = :p"), {"p": ftth})
    limpar(engine, 30)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM onu_sinal s JOIN onus o ON o.id = s.onu_id "
                                 "WHERE o.provedor_id = :p"), {"p": ftth}).scalar() == 0


def test_demo_ftth_cria_a_rede_do_plano(monkeypatch):
    monkeypatch.setattr(demo_ftth, "SLUG", "teste-demo-ftth")
    monkeypatch.setattr(demo_ftth, "USUARIOS", [("teste_demo_gestor", "G", "gestor")])
    demo_ftth.apagar(engine, "teste-demo-ftth")
    try:
        r = demo_ftth.criar(engine, onus_por_cto=3)
        assert r["clientes"] == 48 and list(r["senhas"]) == ["teste_demo_gestor"]
        with engine.connect() as conn:
            tipos = dict(conn.execute(text("SELECT type, count(*) FROM devices WHERE provedor_id = :p GROUP BY type"),
                                      {"p": r["provedor"]}).all())
            online = conn.execute(text("SELECT count(*) FROM onus WHERE provedor_id = :p AND status = 'online'"),
                                  {"p": r["provedor"]}).scalar()
        assert tipos == {"router": 1, "pop": 1, "olt": 2, "pon": 8, "cto": 16} and online == 48
    finally:
        demo_ftth.apagar(engine, "teste-demo-ftth")
