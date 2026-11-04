"""Contrato da rede fictícia de Altamira: validação dos arquivos JSON e carga num provedor isolado."""
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import altamira, demo_ftth, provedores
from app.db import engine
from app.main import app
from app.security import create_token

client = TestClient(app)
EXEMPLO = Path(__file__).resolve().parents[2] / "dados" / "altamira" / "exemplo"
SLUG = "teste-altamira"
USUARIOS = [("teste_altamira_noc", "NOC", "noc")]


@pytest.fixture
def pasta(tmp_path):
    """Cópia do exemplo, para os testes estragarem à vontade."""
    destino = tmp_path / "rede"
    shutil.copytree(EXEMPLO, destino)
    return destino


def mexer(pasta: Path, arquivo: str, fn):
    p = pasta / f"{arquivo}.json"
    dados = json.loads(p.read_text(encoding="utf-8"))
    fn(dados)
    p.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def erros_de(pasta) -> list[str]:
    return altamira.validar(altamira.ler(pasta))


@pytest.fixture
def carregado():
    demo_ftth.apagar(engine, SLUG)
    r = altamira.carregar(engine, EXEMPLO, slug=SLUG, nome="Teste Altamira", usuarios=USUARIOS)
    yield r
    demo_ftth.apagar(engine, SLUG)


# ---------- validação (sem banco) ----------

def test_exemplo_segue_o_contrato():
    r = altamira.ler(EXEMPLO)
    assert altamira.validar(r) == []
    assert altamira.resumo(r) == {"nucleo": 1, "pops": 2, "olts": 2, "portas_pon": 4, "ctos": 8,
                                  "clientes": 32, "onus": 32}


def test_arquivo_ausente_ou_quebrado(pasta):
    (pasta / "ctos.json").unlink()
    (pasta / "onus.json").write_text("[{", encoding="utf-8")
    with pytest.raises(altamira.ContratoInvalido) as e:
        altamira.ler(pasta)
    assert any("ctos.json: arquivo ausente" in x for x in e.value.erros)
    assert any("onus.json: JSON inválido" in x for x in e.value.erros)


@pytest.mark.parametrize("arquivo, mexida, trecho", [
    ("ctos", lambda d: d[0].update(nome="CTO-BRA-0099"), "sigla do nome (BRA) precisa ser a do POP (CEN)"),
    ("olts", lambda d: d[0].update(nome="OLT-CENTRO-1"), "padrão OLT-CEN-01"),
    ("olts", lambda d: d[0].update(ip_gerencia="192.168.0.2"), "precisa estar em 172.30.0.0/16"),
    ("pops", lambda d: d[0].update(ip_gerencia="10.0.0.1"), "já usado em nucleo[0]"),
    ("pops", lambda d: d[1].update(sigla="CEN"), "sigla CEN já usada"),
    ("onus", lambda d: d[0].update(porta_cto=9), "fora da capacidade"),
    ("onus", lambda d: d[1].update(porta_cto=1), "já ocupada"),
    ("onus", lambda d: d[1].update(numero_serie=d[0]["numero_serie"]), "numero_serie repetido"),
    ("onus", lambda d: d[1].update(cliente_id=1), "já tem a ONU"),
    ("onus", lambda d: d[0].update(cto_id=999), "cto_id 999 não existe"),
    ("clientes", lambda d: d[0].update(cpf="000.000.000-00", lat=-3.2), "LGPD"),
    ("clientes", lambda d: d[0].update(situacao="inadimplente"), "situacao"),
    ("ctos", lambda d: d[0].update(lat=-1.43, lon=-48.47), "dentro de Altamira"),
    ("nucleo", lambda d: d.append({"id": 2, "nome": "CONC-01", "ip_gerencia": "10.0.0.2", "pai": 3}),
     "pai 3 não existe"),
])
def test_erros_do_contrato(pasta, arquivo, mexida, trecho):
    mexer(pasta, arquivo, mexida)
    assert any(trecho in e for e in erros_de(pasta)), erros_de(pasta)


def test_porta_pon_com_mais_de_8_ctos(pasta):
    def nove(d):
        for i in range(9):
            d.append({"id": 100 + i, "porta_pon_id": 1, "nome": f"CTO-CEN-{100 + i:04d}", "capacidade": 8,
                      "bairro": "Centro"})
    mexer(pasta, "ctos", nove)
    assert any("máximo 8" in e for e in erros_de(pasta))


def test_ciclo_no_nucleo_nao_trava(pasta):
    mexer(pasta, "nucleo", lambda d: d.extend([
        {"id": 2, "nome": "CONC-01", "ip_gerencia": "10.0.0.2", "pai": 3},
        {"id": 3, "nome": "CONC-02", "ip_gerencia": "10.0.0.3", "pai": 2}]))
    assert any("sem caminho até a raiz: CONC-01, CONC-02" in e for e in erros_de(pasta))


# ---------- carga no banco ----------

def test_contrato_invalido_nao_grava_nada(pasta):
    mexer(pasta, "onus", lambda d: d[0].update(porta_cto=9))
    demo_ftth.apagar(engine, SLUG)
    with pytest.raises(altamira.ContratoInvalido):
        altamira.carregar(engine, pasta, slug=SLUG, usuarios=USUARIOS)
    assert provedores.por_slug(engine, SLUG) is None


def test_adaptador_desconhecido():
    with pytest.raises(ValueError, match="adaptador"):
        altamira.carregar(engine, EXEMPLO, slug=SLUG, adaptador="huawei", usuarios=USUARIOS)


def test_carga_vira_a_topologia_do_provnoc(carregado):
    p = {"p": carregado["provedor"]}
    with engine.connect() as conn:
        tipos = dict(conn.execute(text("SELECT type, count(*) FROM devices WHERE provedor_id = :p GROUP BY type"), p).all())
        ficticio = conn.execute(text("SELECT ficticio FROM provedores WHERE id = :p"), p).scalar()
        cto = conn.execute(text(
            "SELECT c.capacidade, c.bairro, c.regiao, c.clients, pon.name, olt.adaptador, host(olt.ip) "
            "FROM devices c JOIN devices pon ON pon.id = c.parent_id JOIN devices olt ON olt.id = pon.parent_id "
            "WHERE c.provedor_id = :p AND c.name = 'CTO-CEN-0001'"), p).one()
        onus = conn.execute(text("SELECT count(*) FILTER (WHERE status = 'online'), count(porta_cto) FROM onus "
                                 "WHERE provedor_id = :p"), p).one()
        clientes_nas_ctos = conn.execute(text("SELECT sum(clients) FROM devices WHERE provedor_id = :p AND type = 'cto'"),
                                         p).scalar()
    assert tipos == {"router": 1, "pop": 2, "olt": 2, "pon": 4, "cto": 8}
    assert ficticio is True
    assert tuple(cto) == (8, "Centro", "Centro", 4, "OLT-CEN-01-P1-01", "simulado", "172.30.1.2")
    assert tuple(onus) == (32, 32)
    assert clientes_nas_ctos == 31            # um dos 32 clientes do exemplo está suspenso


def test_nao_carrega_duas_vezes(carregado):
    with pytest.raises(ValueError, match="já existe"):
        altamira.carregar(engine, EXEMPLO, slug=SLUG, usuarios=USUARIOS)


def test_faixa_de_rede_ficticia_e_isolamento(carregado, autenticar):
    proprio = {"Authorization": f"Bearer {create_token('teste_altamira_noc')}"}
    me = client.get("/me", headers=proprio).json()
    assert me["provedor"]["ficticio"] is True
    plataforma = autenticar("noc")
    assert client.get("/me", headers=plataforma).json()["provedor"]["ficticio"] is False
    nomes = json.dumps(client.get("/topology", headers=plataforma).json())
    assert "POP-CENTRO" not in nomes and "OLT-CEN-01" not in nomes
    assert "POP-CENTRO" in json.dumps(client.get("/topology", headers=proprio).json())
