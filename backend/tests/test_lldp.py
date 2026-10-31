"""Descoberta de topologia por LLDP: walk SNMP, leitura da LLDP-MIB, sugestão de hierarquia,
lote do coletor e o fluxo pela API (prévia, importação e desfazer)."""
import os
import socket
import threading
import time
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import agente, lldp, remoto, snmp
from app.db import engine
from app.main import app
from app.snmpsim import Agente, mib_lldp, oids_do_equipamento, proximo_em, resolver_do_equipamento, vizinhos_do_lab
from app.snmpv3 import UsuarioV3
from app.topology_import import carregar_existentes

client = TestClient(app)
COMUNIDADE = "comunidade-do-laboratorio"
PLAT = "(SELECT id FROM provedores WHERE plataforma)"
# a rede do seed.py, só os equipamentos com IP (as CTOs são passivas)
REDE = [("Backbone", "10.20.0.1", None), ("POP-A", "10.20.0.2", "Backbone"), ("POP-B", "10.20.0.3", "Backbone"),
        ("OLT-01", "10.20.0.11", "POP-A"), ("OLT-02", "10.20.0.12", "POP-A"), ("OLT-03", "10.20.0.13", "POP-B")]


def _agente(nome, vizinhos, credencial=COMUNIDADE, ip="127.0.0.1"):
    extra = mib_lldp(vizinhos)
    resolver = resolver_do_equipamento(nome, time.time(), extra=extra)
    a = Agente(ip, 0, credencial, resolver, proximo=proximo_em(oids_do_equipamento(extra), resolver))
    a.start()
    return a


# ---------- walk ----------
def test_walk_percorre_a_subarvore_em_ordem_e_para_no_fim():
    a = _agente("POP-A", vizinhos_do_lab(REDE)["POP-A"])
    try:
        linhas = snmp.walk("127.0.0.1", "1.3.6.1.2.1", COMUNIDADE, a.porta, 2.0)
        oids = [o for o, _ in linhas]
        assert oids == [snmp.SYS_UPTIME, snmp.SYS_NAME] + [f"{snmp.IF_OPER_STATUS}.{i}" for i in range(1, 5)]
        assert dict(linhas)[snmp.SYS_NAME] == "POP-A"
        assert snmp.walk("127.0.0.1", lldp.REM_NOME, COMUNIDADE, a.porta, 2.0)[-1][1] == "OLT-02"
        assert snmp.walk("127.0.0.1", "1.3.6.1.4.1", COMUNIDADE, a.porta, 2.0) == []   # fim da MIB
    finally:
        a.parar()


def test_walk_com_snmpv3():
    u = UsuarioV3("lab", "senha-do-laboratorio", "SHA-256")
    a = _agente("OLT-02", vizinhos_do_lab(REDE)["OLT-02"], u)
    try:
        assert [v for _, v in snmp.walk("127.0.0.1", lldp.REM_NOME, u, a.porta, 2.0)] == ["POP-A"]
    finally:
        a.parar()


def test_walk_nao_entra_em_laco_com_agente_que_nao_avanca():
    """Um agente com defeito que devolve sempre o mesmo OID não prende o coletor."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    parar = threading.Event()

    def responder():
        s.settimeout(0.2)
        while not parar.is_set():
            try:
                dados, de = s.recvfrom(65535)
            except OSError:
                continue
            m = snmp.decodificar_mensagem(dados)
            vb = snmp.tlv(snmp.SEQUENCIA, snmp.codificar_oid("1.3.6.1.2.1.1.1.0") + snmp.tlv(snmp.OCTETS, b"x"))
            pdu = snmp.tlv(snmp.GET_RESPONSE, snmp.codificar_inteiro(m["request_id"]) + snmp.codificar_inteiro(0)
                           + snmp.codificar_inteiro(0) + snmp.tlv(snmp.SEQUENCIA, vb))
            s.sendto(snmp.tlv(snmp.SEQUENCIA, snmp.codificar_inteiro(1) + snmp.tlv(snmp.OCTETS, COMUNIDADE.encode())
                              + pdu), de)
    t = threading.Thread(target=responder, daemon=True)
    t.start()
    try:
        assert len(snmp.walk("127.0.0.1", "1.3.6.1.2.1.1", COMUNIDADE, s.getsockname()[1], 1.0)) == 1
    finally:
        parar.set()
        t.join()
        s.close()


def test_dentro_compara_arcos_e_nao_texto():
    assert snmp.dentro("1.3.6.1.2", "1.3.6.1") and not snmp.dentro("1.3.6.10", "1.3.6.1")
    assert not snmp.dentro("1.3.6.1", "1.3.6.1")


# ---------- leitura da LLDP-MIB ----------
def test_le_os_vizinhos_com_portas_e_endereco():
    a = _agente("POP-A", vizinhos_do_lab(REDE)["POP-A"])
    try:
        vizinhos = lldp.ler_vizinhos("127.0.0.1", COMUNIDADE, a.porta, 2.0)
    finally:
        a.parar()
    assert vizinhos == [
        {"porta_local": "ether1", "vizinho": "Backbone", "porta_vizinho": "ether2", "ip_vizinho": "10.20.0.1"},
        {"porta_local": "ether2", "vizinho": "OLT-01", "porta_vizinho": "ether1", "ip_vizinho": "10.20.0.11"},
        {"porta_local": "ether3", "vizinho": "OLT-02", "porta_vizinho": "ether1", "ip_vizinho": "10.20.0.12"}]


# ---------- sugestão ----------
def _leituras():
    return {n: [{"porta_local": f"ether{p}", "vizinho": v, "porta_vizinho": pv, "ip_vizinho": ip}
                for p, v, pv, ip in vs] for n, vs in vizinhos_do_lab(REDE).items()}


def _existentes(pais=None):
    pais = pais or {}
    return {n: {"type": "router" if n == "Backbone" else n.split("-")[0].lower(), "parent": pais.get(n, p),
                "ip": ip, "clients": 0} for n, ip, p in REDE}


def test_sugere_os_pais_pela_raiz_com_confianca_alta():
    s = lldp.sugerir(_leituras(), _existentes())
    assert s["raiz"] == "Backbone"
    assert s["conteudo"].splitlines() == ["nome,tipo,pai,pai_reserva", "Backbone,router,,", "POP-A,pop,Backbone,",
                                          "POP-B,pop,Backbone,", "OLT-01,olt,POP-A,", "OLT-02,olt,POP-A,",
                                          "OLT-03,olt,POP-B,"]
    assert {l["confianca"] for l in s["ligacoes"]} == {"alta"} and len(s["ligacoes"]) == 5
    assert s["desconhecidos"] == [] and s["fora_do_alcance"] == [] and s["alternativas"] == []


def test_um_lado_so_tem_confianca_media_e_vizinho_desconhecido_e_listado():
    leituras = _leituras()
    leituras["OLT-03"] = []                                      # a OLT-03 não contou nada
    leituras["POP-B"].append({"porta_local": "ether9", "vizinho": "SW-NOVO", "porta_vizinho": "1", "ip_vizinho": None})
    s = lldp.sugerir(leituras, _existentes())
    lig = {(l["a"], l["b"]): l["confianca"] for l in s["ligacoes"]}
    assert lig[("OLT-03", "POP-B")] == "média" and lig[("Backbone", "POP-A")] == "alta"
    assert s["desconhecidos"] == [{"visto_por": "POP-B", "vizinho": "SW-NOVO", "porta_local": "ether9", "ip_vizinho": None}]


def test_vizinho_reconhecido_pelo_ip_quando_o_nome_e_outro():
    leituras = _leituras()
    for v in leituras["POP-A"]:
        if v["vizinho"] == "OLT-02":
            v["vizinho"] = "olt02.provedor.local"               # sysName diferente do nome no sistema
    s = lldp.sugerir(leituras, _existentes())
    assert "OLT-02,olt,POP-A" in s["conteudo"] and s["desconhecidos"] == []


def test_anel_vira_alternativa_e_raiz_ambigua_pede_raiz():
    leituras = _leituras()
    # ligação extra OLT-02 <-> POP-B: a OLT-02 tem dois caminhos até a raiz
    leituras["OLT-02"].append({"porta_local": "ether2", "vizinho": "POP-B", "porta_vizinho": "ether9", "ip_vizinho": None})
    leituras["POP-B"].append({"porta_local": "ether9", "vizinho": "OLT-02", "porta_vizinho": "ether2", "ip_vizinho": None})
    s = lldp.sugerir(leituras, _existentes())
    assert s["alternativas"] == [{"equipamento": "OLT-02", "escolhido": "POP-A", "outros": ["POP-B"]}]
    assert "OLT-02,olt,POP-A,POP-B" in s["conteudo"]                 # o outro lado do anel vira o pai reserva
    # dois sem pai, um só roteador: ele é a raiz (como no teste com dois RouterOS de verdade)
    assert lldp.sugerir(_leituras(), _existentes({"POP-B": None}))["raiz"] == "Backbone"
    dois_roteadores = _existentes({"POP-B": None})
    dois_roteadores["POP-B"]["type"] = "router"
    with pytest.raises(lldp.SugestaoInvalida, match="mais de uma"):
        lldp.sugerir(_leituras(), dois_roteadores)
    assert lldp.sugerir(_leituras(), dois_roteadores, "Backbone")["raiz"] == "Backbone"
    with pytest.raises(lldp.SugestaoInvalida, match="não existe"):
        lldp.sugerir(_leituras(), _existentes(), "NAO-EXISTE")


# ---------- com o banco: lote do coletor e API ----------
@pytest.fixture
def banco():
    with engine.connect() as conn:
        if len(carregar_existentes(conn)) != 18:
            pytest.skip("rode simulator/seed.py antes")
        ultimo = conn.execute(text("SELECT coalesce(max(id), 0) FROM topology_imports")).scalar()
        antes = carregar_existentes(conn)
    yield
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM lldp_vizinhos WHERE provedor_id = " + PLAT))
        for nome, a in antes.items():
            conn.execute(text(f"UPDATE devices SET parent_id = (SELECT id FROM devices WHERE provedor_id = {PLAT} "
                              f"AND name = :p) WHERE provedor_id = {PLAT} AND name = :n"), {"p": a["parent"], "n": nome})
        conn.execute(text("DELETE FROM topology_imports WHERE id > :u"), {"u": ultimo})
        conn.execute(text("DELETE FROM collectors WHERE name = 'teste-lldp'"))


def test_fluxo_completo_pela_api(banco, autenticar):
    # os seis equipamentos com IP respondem LLDP, cada um no seu endereço de loopback
    agentes = {n: _agente(n, vs, ip=f"127.0.0.{k + 1}") for k, (n, vs) in enumerate(vizinhos_do_lab(REDE).items())}
    try:
        leituras = {n: lldp.ler_vizinhos(f"127.0.0.{k + 1}", COMUNIDADE, a.porta, 2.0)
                    for k, (n, a) in enumerate(agentes.items())}
    finally:
        for a in agentes.values():
            a.parar()
    assert lldp.gravar(engine, None, leituras, "teste") == (6, [])
    with engine.begin() as conn:      # alguém cadastrou a OLT-02 no POP errado
        conn.execute(text(f"UPDATE devices SET parent_id = (SELECT id FROM devices WHERE provedor_id = {PLAT} AND name = 'POP-B') "
                          f"WHERE provedor_id = {PLAT} AND name = 'OLT-02'"))
    noc = autenticar("noc")
    assert client.get("/topology/import/lldp", headers=noc).json()["equipamentos"] == 6
    r = client.post("/topology/import/lldp/preview", json={}, headers=noc).json()
    linhas = {l["nome"]: l for l in r["previa"]["linhas"]}
    assert r["previa"]["valido"] and r["raiz"] == "Backbone"
    assert linhas["OLT-02"]["acao"] == "atualizar" and linhas["OLT-02"]["mudancas"] == ["pai: POP-B → POP-A"]
    assert r["previa"]["resumo"] == {"criar": 0, "atualizar": 1, "igual": 5, "erro": 0}
    imp = client.post("/topology/import", json={"conteudo": r["conteudo"], "origem": "lldp"}, headers=noc).json()
    assert imp["atualizados"] == 1
    with engine.connect() as conn:
        assert carregar_existentes(conn)["OLT-02"]["parent"] == "POP-A"
        assert carregar_existentes(conn)["CTO-05"]["parent"] == "OLT-02"        # as CTOs ficam como estavam
    assert client.post(f"/topology/imports/{imp['importacao']}/desfazer", headers=noc).json()["restaurados"] == 1
    assert client.post("/topology/import/lldp/preview", json={}, headers=autenticar("tecnico")).status_code == 403
    assert client.post("/topology/import/lldp/preview", json={"raiz": "NAO-EXISTE"}, headers=noc).status_code == 422


def test_sem_leitura_explica_como_ler(banco, autenticar):
    r = client.post("/topology/import/lldp/preview", json={}, headers=autenticar("gestor"))
    assert r.status_code == 409 and "app.agente --lldp" in r.json()["detail"]


def test_lote_lldp_do_coletor(banco):
    cid, token = remoto.registrar(engine, "teste-lldp")
    lote = {"sent_at": datetime.now(timezone.utc).isoformat(), "equipamentos": [
        {"device": "POP-A", "vizinhos": [{"porta_local": "ether1", "vizinho": "Backbone", "ip_vizinho": "10.20.0.1"}]},
        {"device": "CTO-05", "vizinhos": []},                    # sem IP: não é medido, fica de fora
        {"device": "NAO-EXISTE", "vizinhos": []}]}
    r = client.post("/collectors/lldp", json=lote, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200 and r.json() == {"gravados": 1, "ignorados": ["CTO-05", "NAO-EXISTE"]}
    leituras, resumo = lldp.carregar(engine, None)
    assert leituras == {"POP-A": [{"porta_local": "ether1", "vizinho": "Backbone", "porta_vizinho": None,
                                   "ip_vizinho": "10.20.0.1"}]}
    assert resumo["origens"] == ["coletor teste-lldp"]
    ruim = {**lote, "equipamentos": [{"device": "POP-A", "vizinhos": [{"porta_local": "1", "vizinho": "x",
                                                                         "ip_vizinho": "não é ip"}]}]}
    assert client.post("/collectors/lldp", json=ruim, headers={"Authorization": f"Bearer {token}"}).status_code == 422
    assert client.post("/collectors/lldp", json=lote).status_code == 401


# ---------- agente ----------
class FalsoCliente:
    def __init__(self):
        self.enviados = []

    def get(self, caminho):
        return {"intervalo": 10, "alvos": [{"name": "POP-A", "ip": "10.20.0.2", "if_index": None},
                                           {"name": "OLT-09", "ip": "10.20.0.99", "if_index": None}]}

    def post(self, caminho, corpo):
        self.enviados.append((caminho, corpo))
        return {}


def test_agente_le_lldp_no_primeiro_ciclo_e_depois_so_no_intervalo():
    cli = FalsoCliente()

    def leitor(ip):
        if ip == "10.20.0.99":
            raise snmp.SnmpTimeout("sem resposta")
        return [{"porta_local": "ether1", "vizinho": "Backbone", "porta_vizinho": None, "ip_vizinho": None}]
    agente.rodar(cli, pinger=lambda ip: True, n=2, parar=threading.Event(), saida=lambda *_: None,
                 leitor_lldp=leitor, lldp_horas=6)
    lldp_enviados = [c for p, c in cli.enviados if p == "/collectors/lldp"]
    assert len(lldp_enviados) == 1                                   # dois ciclos, uma leitura
    assert [e["device"] for e in lldp_enviados[0]["equipamentos"]] == ["POP-A"]   # quem falhou fica de fora
    cli2 = FalsoCliente()
    agente.rodar(cli2, pinger=lambda ip: True, n=1, parar=threading.Event(), saida=lambda *_: None,
                 leitor_lldp=leitor, lldp_horas=0)
    assert all(p != "/collectors/lldp" for p, _ in cli2.enviados)  # 0 desliga


# ---------- walk contra o snmpd do net-snmp (contêiner; ver README, SNMPv3 cifrado) ----------
SNMPD = os.environ.get("PROVNOC_SNMPD_PRIV", "")


@pytest.mark.skipif(not SNMPD, reason="defina PROVNOC_SNMPD_PRIV (snmpd do net-snmp em contêiner)")
def test_walk_contra_o_snmpd_do_net_snmp():
    from app import snmpv3
    host, _, porta = SNMPD.partition(":")
    ip, porta = socket.gethostbyname(host), int(porta or 161)
    usuarios = [UsuarioV3("provnoc256", "senha-de-teste-256", "SHA-256")]
    if snmpv3.criptografia_disponivel():
        usuarios.append(UsuarioV3("provnocpriv", "senha-de-teste-256", "SHA-256", "senha-do-aes-teste"))
    for u in usuarios:
        snmpv3._motores.clear()
        linhas = snmp.walk(ip, "1.3.6.1.2.1.1", u, porta, 3.0)
        oids = [o for o, _ in linhas]
        assert dict(linhas)[snmp.SYS_NAME] == "OLT-DOCKER" and snmp.SYS_UPTIME in oids
        chaves = [tuple(int(x) for x in o.split(".")) for o in oids]
        assert chaves == sorted(chaves) and all(snmp.dentro(o, "1.3.6.1.2.1.1") for o in oids)


# ---------- comportamentos vistos num RouterOS 7.16 de verdade (MikroTik CHR) ----------
def _agente_routeros(mib: dict):
    """Responde como o RouterOS: no fim de uma tabela, o GETNEXT devolve o OID pedido vazio e mais o
    próximo objeto da MIB (duas variáveis para um pedido)."""
    s_ = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s_.bind(("127.0.0.1", 0))
    parar = threading.Event()
    ordem = sorted(mib, key=lambda o: tuple(int(x) for x in o.split(".")))

    def responder():
        s_.settimeout(0.2)
        while not parar.is_set():
            try:
                dados, de = s_.recvfrom(65535)
            except OSError:
                continue
            m = snmp.decodificar_mensagem(dados)
            pedido = m["varbinds"][0][0]
            alvo = tuple(int(x) for x in pedido.split("."))
            seguinte = next((o for o in ordem if tuple(int(x) for x in o.split(".")) > alvo), None)
            base_tabela = ".".join(pedido.split(".")[:11])
            if seguinte is None or not seguinte.startswith(base_tabela):
                vbs = snmp.tlv(snmp.SEQUENCIA, snmp.codificar_oid(pedido) + snmp.tlv(snmp.NULO, b""))
                vbs += snmp.tlv(snmp.SEQUENCIA, snmp.codificar_oid("1.3.6.1.2.1.1.1.0") + snmp.tlv(snmp.OCTETS, b"RouterOS CHR"))
            else:
                vbs = snmp.tlv(snmp.SEQUENCIA, snmp.codificar_oid(seguinte) + snmp.tlv(snmp.OCTETS, mib[seguinte].encode()))
            pdu = snmp.tlv(snmp.GET_RESPONSE, snmp.codificar_inteiro(m["request_id"]) + snmp.codificar_inteiro(0)
                           + snmp.codificar_inteiro(0) + snmp.tlv(snmp.SEQUENCIA, vbs))
            s_.sendto(snmp.tlv(snmp.SEQUENCIA, snmp.codificar_inteiro(1) + snmp.tlv(snmp.OCTETS, COMUNIDADE.encode()) + pdu), de)
    t = threading.Thread(target=responder, daemon=True)
    t.start()
    return s_, parar, t


def test_lldp_de_um_routeros():
    """Tabelas como as lidas no CHR-POP-A: PortId local é o MAC, o nome está na descrição, e o
    walk recebe duas variáveis no fim de cada tabela."""
    base = "1.0.8802.1.1.2.1"
    mib = {f"{base}.3.7.1.3.3": "52:54:00:aa:00:02", f"{base}.3.7.1.4.3": "ether2",
           f"{base}.4.1.1.7.0.3.1": "ether2", f"{base}.4.1.1.9.0.3.1": "CHR-OLT-B"}
    s_, parar, t = _agente_routeros(mib)
    try:
        assert lldp.ler_vizinhos("127.0.0.1", COMUNIDADE, s_.getsockname()[1], 2.0) == [
            {"porta_local": "ether2", "vizinho": "CHR-OLT-B", "porta_vizinho": "ether2", "ip_vizinho": None}]
    finally:
        parar.set()
        t.join()
        s_.close()
