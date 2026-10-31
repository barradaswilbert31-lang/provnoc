"""Clientes por CTO a partir do relatório exportado pelo ERP."""
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import erp
from app.db import engine
from app.main import app
from app.topology_import import carregar_existentes

client = TestClient(app)
PLAT = "(SELECT id FROM provedores WHERE plataforma)"
# como um ERP exporta: dados pessoais, a caixa de cada cliente e a situação do contrato
RELATORIO = """ID;Cliente;CPF/CNPJ;Endereço;Caixa FTTH;Situação
1;Maria da Silva;123.456.789-00;Rua A, 10;CTO 05;Ativo
2;João Souza;987.654.321-00;Rua B, 22;cto-05;Ativo
3;Ana Lima;111.222.333-44;Rua C, 3;CTO_05;ATIVO
4;Pedro Alves;555.666.777-88;Rua D, 4;CTO 05;Cancelado
5;Carla Dias;999.888.777-66;Rua E, 5;CTO-6;Ativo
6;Rui Costa;222.333.444-55;Rua F, 6;CTO-06;Ativo - Normal
7;Lia Rocha;333.444.555-66;Rua G, 7;CTO-07;Ativo
8;Teo Nunes;444.555.666-77;Rua H, 8;CTO 99;Ativo
9;Bia Gomes;666.777.888-99;Rua I, 9;;Ativo
"""
DADOS_PESSOAIS = ["Maria da Silva", "123.456.789-00", "Rua A", "Teo Nunes", "444.555.666-77"]


# ---------- leitura ----------
def test_soma_os_ativos_por_cto_e_acha_as_colunas_sozinho():
    r = erp.ler_relatorio(RELATORIO)
    assert r["coluna_cto"] == "Caixa FTTH" and r["coluna_situacao"] == "Situação"
    assert r["contagem"] == {"CTO 05": 3, "CTO 99": 1, "CTO-6": 2, "CTO-07": 1}
    assert (r["linhas"], r["inativos"], r["sem_cto"]) == (9, 1, 1)
    assert r["situacoes"]["ativo"] == 7


def test_virgula_tabulacao_bom_e_sem_coluna_de_situacao():
    r = erp.ler_relatorio("﻿nome,cto\nA,CTO-01\nB,CTO-01\nC,CTO-02\n")
    assert r["contagem"] == {"CTO-01": 2, "CTO-02": 1} and r["coluna_situacao"] is None
    assert erp.ler_relatorio("nome\tcaixa\nA\tCTO-01\n")["contagem"] == {"CTO-01": 1}


def test_coluna_escolhida_e_coluna_que_nao_existe():
    r = erp.ler_relatorio("cliente;ponto;estado\nA;CTO-01;S\nB;CTO-01;N\n", "ponto", "estado")
    assert r["contagem"] == {"CTO-01": 1} and r["inativos"] == 1
    assert erp.ler_relatorio(RELATORIO, coluna_situacao="-")["contagem"]["CTO 05"] == 4   # sem filtro
    with pytest.raises(erp.RelatorioInvalido, match="Colunas: cliente, ponto"):
        erp.ler_relatorio("cliente;ponto\nA;CTO-01\n", "caixa")
    with pytest.raises(erp.RelatorioInvalido, match="Não achei a coluna da CTO"):
        erp.ler_relatorio("cliente;endereco\nA;Rua\n")
    for ruim in ("", "   ", "a\x00b"):
        with pytest.raises(erp.RelatorioInvalido):
            erp.ler_relatorio(ruim)


def test_nomes_de_cto_escritos_de_jeitos_diferentes():
    assert len({erp.chave_cto(n) for n in ["CTO 05", "cto-5", "CTO_05", "Cto.005", "CTO-05"]}) == 1
    assert erp.chave_cto("CTO-05") != erp.chave_cto("CTO-50")


def test_relatorio_grande_e_rapido():
    linhas = "\n".join(f"{i};Cliente {i};CTO-{i % 12 + 1:02d};Ativo" for i in range(50_000))
    inicio = time.perf_counter()
    r = erp.ler_relatorio("id;nome;caixa;status\n" + linhas)
    assert sum(r["contagem"].values()) == 50_000 and time.perf_counter() - inicio < 5


# ---------- casamento com o sistema ----------
def _existentes():
    base = {f"CTO-{i:02d}": {"type": "cto", "parent": "OLT-01", "ip": None, "clients": 60} for i in range(1, 9)}
    return {**base, "OLT-01": {"type": "olt", "parent": None, "ip": "10.0.0.1", "clients": 0}}


def test_monta_o_csv_so_com_as_contagens():
    s = erp.sugerir(erp.ler_relatorio(RELATORIO), _existentes())
    assert s["conteudo"].splitlines() == ["nome,tipo,pai,clientes", "CTO-05,cto,OLT-01,3",
                                          "CTO-06,cto,OLT-01,2", "CTO-07,cto,OLT-01,1"]
    assert s["desconhecidas"] == [{"cto": "CTO 99", "clientes": 1}]
    assert s["casadas"] == 3 and s["clientes"] == 6
    assert "CTO-08" in s["ctos_fora_do_relatorio"]
    assert not any(d in s["conteudo"] for d in DADOS_PESSOAIS)


def test_dois_equipamentos_com_o_mesmo_nome_normalizado_nao_sao_adivinhados():
    ex = {**_existentes(), "CTO 5": {"type": "cto", "parent": "OLT-01", "ip": None, "clients": 0}}
    s = erp.sugerir(erp.ler_relatorio(RELATORIO), ex)
    assert s["ambiguas"] == [{"cto": "CTO 05", "clientes": 3, "equipamentos": ["CTO 5", "CTO-05"]}]
    assert "CTO-05" not in s["conteudo"]


# ---------- API ----------
@pytest.fixture
def banco():
    with engine.connect() as conn:
        if len(carregar_existentes(conn)) != 18:
            pytest.skip("rode simulator/seed.py antes")
        antes = carregar_existentes(conn)
        ultimo = conn.execute(text("SELECT coalesce(max(id), 0) FROM topology_imports")).scalar()
    yield
    with engine.begin() as conn:
        for nome, a in antes.items():
            conn.execute(text(f"UPDATE devices SET clients = :c WHERE provedor_id = {PLAT} AND name = :n"),
                         {"c": a["clients"], "n": nome})
        conn.execute(text("DELETE FROM topology_imports WHERE id > :u"), {"u": ultimo})


def test_fluxo_pela_api_sem_guardar_dado_pessoal(banco, autenticar):
    noc = autenticar("noc")
    r = client.post("/topology/import/erp/preview", json={"conteudo": RELATORIO}, headers=noc)
    assert r.status_code == 200
    p = r.json()
    assert p["previa"]["valido"] and p["previa"]["resumo"]["atualizar"] == 3
    mud = {l["nome"]: l["mudancas"] for l in p["previa"]["linhas"]}
    assert mud["CTO-05"] == ["clientes: 60 → 3"] and mud["CTO-06"] == ["clientes: 62 → 2"]
    assert p["desconhecidas"] == [{"cto": "CTO 99", "clientes": 1}] and p["inativos"] == 1
    imp = client.post("/topology/import", json={"conteudo": p["conteudo"], "origem": "erp"}, headers=noc).json()
    assert imp["atualizados"] == 3
    with engine.connect() as conn:
        assert carregar_existentes(conn)["CTO-05"]["clients"] == 3
        gravado = conn.execute(text("SELECT changes::text FROM topology_imports WHERE id = :i"),
                               {"i": imp["importacao"]}).scalar()
        auditoria = " ".join(conn.execute(text("SELECT coalesce(object, '') || ' ' || coalesce(detail, '') "
                                               "FROM audit_log ORDER BY id DESC LIMIT 5")).scalars())
    assert not any(d in gravado or d in auditoria for d in DADOS_PESSOAIS)   # LGPD: só contagens
    assert "erp:" in auditoria
    assert client.post(f"/topology/imports/{imp['importacao']}/desfazer", headers=noc).json()["restaurados"] == 3
    with engine.connect() as conn:
        assert carregar_existentes(conn)["CTO-05"]["clients"] == 60


def test_api_explica_os_erros(banco, autenticar):
    gestor = autenticar("gestor")
    sem_coluna = client.post("/topology/import/erp/preview", json={"conteudo": "nome;rua\nA;B\n"}, headers=gestor)
    assert sem_coluna.status_code == 422 and "Colunas do arquivo: nome, rua" in sem_coluna.json()["detail"]
    nada = client.post("/topology/import/erp/preview", json={"conteudo": "cto\nCAIXA-X\n"}, headers=gestor)
    assert nada.status_code == 422 and "Nenhuma CTO do relatório existe" in nada.json()["detail"]
    assert client.post("/topology/import/erp/preview", json={"conteudo": RELATORIO},
                       headers=autenticar("tecnico")).status_code == 403
