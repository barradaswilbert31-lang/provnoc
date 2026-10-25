import pytest

from app.topology_import import MAX_LINHAS, analisar, ler_csv

EXISTENTES = {
    "Backbone": {"type": "router", "parent": None, "ip": "10.20.0.1", "clients": 0},
    "POP-B": {"type": "pop", "parent": "Backbone", "ip": "10.20.0.3", "clients": 0},
    "OLT-03": {"type": "olt", "parent": "POP-B", "ip": "10.20.0.13", "clients": 0},
    "CTO-09": {"type": "cto", "parent": "OLT-03", "ip": None, "clients": 75},
}
CABECALHO = "nome;tipo;pai;ip;clientes\n"


def rel(texto, existentes=EXISTENTES):
    return analisar(texto, existentes)


def erros_de(relatorio, nome):
    return next(l["erros"] for l in relatorio["linhas"] if l["nome"] == nome)


def test_ponto_e_virgula_e_bom_do_excel():
    r, itens = rel("\ufeff" + CABECALHO + "OLT-04;olt;POP-B;127.0.0.14;\nCTO-13;cto;OLT-04;;80\n")
    assert r["valido"] and r["resumo"] == {"criar": 2, "atualizar": 0, "igual": 0, "erro": 0}
    assert [i["name"] for i in itens] == ["OLT-04", "CTO-13"]


def test_virgula_como_separador():
    r, _ = rel("nome,tipo,pai,ip,clientes\nOLT-04,olt,POP-B,127.0.0.14,\n")
    assert r["valido"] and r["resumo"]["criar"] == 1


def test_arquivo_vazio_e_sem_dados():
    assert rel("")[0]["erros_globais"] == ["O arquivo está vazio."]
    assert "nenhuma linha de dados" in rel("nome;tipo;pai\n")[0]["erros_globais"][0]


def test_colunas_faltando_e_desconhecidas():
    r, _ = rel("nome;tipo;local\nX;olt;Y\n")
    assert not r["valido"]
    assert any("Faltam as colunas: pai" in e for e in r["erros_globais"])
    assert any("desconhecidas: local" in e for e in r["erros_globais"])


def test_nome_malicioso_e_rejeitado():
    r, itens = rel("nome,tipo,pai\n\"OLT-05'; DROP TABLE devices;--\",olt,POP-B\n")
    assert not r["valido"] and itens == []
    assert "Nome inválido" in r["linhas"][0]["erros"][0]


def test_tipo_ip_e_clientes_invalidos():
    r, _ = rel(CABECALHO + "A;roteadorX;POP-B;;\nB;olt;POP-B;999.1.1.1;\nC;olt;POP-B;::1;\n"
               "D;cto;OLT-03;;abc\nE;cto;OLT-03;;-5\nF;olt;POP-B;224.0.0.1;\n")
    assert r["resumo"]["erro"] == 6
    assert "Tipo inválido" in erros_de(r, "A")[0]
    assert all("IP inválido" in erros_de(r, n)[0] for n in "BCF")
    assert all("Clientes inválido" in erros_de(r, n)[0] for n in "DE")


def test_pai_inexistente_e_pai_de_si_mesmo():
    r, _ = rel(CABECALHO + "OLT-04;olt;POP-Z;;\nOLT-05;olt;OLT-05;;\n")
    assert "não existe" in erros_de(r, "OLT-04")[0]
    assert "pai de si mesmo" in erros_de(r, "OLT-05")[0]


def test_ciclo_na_hierarquia():
    r, _ = rel(CABECALHO + "A;olt;B;;\nB;olt;A;;\n")
    assert not r["valido"]
    assert any("Ciclo" in e for l in r["linhas"] for e in l["erros"])


def test_clientes_so_nas_folhas():
    r, _ = rel(CABECALHO + "OLT-04;olt;POP-B;;\nCTO-13;cto;OLT-04;;80\nCTO-14;cto;CTO-13;;5\n")
    assert "sem filhos" in erros_de(r, "CTO-13")[0]
    r2, _ = rel(CABECALHO + "CTO-15;cto;CTO-09;;10\n")        # CTO-09 existente tem clientes
    assert "só ficam nas folhas" in erros_de(r2, "CTO-15")[0]


def test_nomes_e_ips_repetidos():
    r, _ = rel(CABECALHO + "OLT-04;olt;POP-B;127.0.0.14;\nolt-04;olt;POP-B;127.0.0.15;\n"
               "OLT-05;olt;POP-B;10.20.0.13;\n")
    assert "repetido" in erros_de(r, "olt-04")[0]
    assert "IP 10.20.0.13 repetido em: OLT-03" in erros_de(r, "OLT-05")[0]


def test_limite_de_linhas():
    corpo = "".join(f"X{i};cto;OLT-03;;1\n" for i in range(MAX_LINHAS + 1))
    r, _ = rel(CABECALHO + corpo)
    assert not r["valido"] and "mais de 500" in r["erros_globais"][0]


def test_linha_com_numero_errado_de_campos():
    r, _ = rel(CABECALHO + "OLT-04;olt;POP-B\n")
    assert "campos" in r["linhas"][0]["erros"][0] and not r["valido"]


def test_acoes_criar_atualizar_igual():
    r, itens = rel(CABECALHO + "CTO-09;cto;OLT-03;;75\nCTO-09b;cto;OLT-03;;10\n")
    assert [l["acao"] for l in r["linhas"]] == ["igual", "criar"]
    r, itens = rel(CABECALHO + "CTO-09;cto;OLT-03;;80\n")
    assert r["linhas"][0]["acao"] == "atualizar"
    assert r["linhas"][0]["mudancas"] == ["clientes: 75 → 80"]
    assert [i["name"] for i in itens] == ["CTO-09"]


def test_coluna_ausente_nao_mexe_e_coluna_vazia_limpa():
    r, _ = rel("nome;tipo;pai\nOLT-03;olt;POP-B\n")
    assert r["linhas"][0]["acao"] == "igual"                       # ip intacto
    r, _ = rel("nome;tipo;pai;ip\nOLT-03;olt;POP-B;\n")
    assert r["linhas"][0]["mudancas"] == ["ip: 10.20.0.13 → —"]    # ip limpo


def test_mudanca_de_pai_aparece_na_previa():
    r, _ = rel(CABECALHO + "CTO-09;cto;POP-B;;75\n")
    assert r["linhas"][0]["mudancas"] == ["pai: OLT-03 → POP-B"]


def test_aviso_de_cto_com_ip():
    r, _ = rel(CABECALHO + "CTO-13;cto;OLT-03;10.9.9.9;5\n")
    assert r["valido"] and "passivas" in r["linhas"][0]["avisos"][0]


def test_relatorio_nao_aplica_nada_se_ha_erro():
    r, itens = rel(CABECALHO + "OLT-04;olt;POP-B;;\nOLT-05;olt;NADA;;\n")
    assert not r["valido"] and itens == []
    assert r["resumo"] == {"criar": 1, "atualizar": 0, "igual": 0, "erro": 1}