import pytest

from app.correlation import correlate, fail, priority
from app.rede_simulada import criar_rede


def test_sem_falha_nao_abre_chamado():
    assert correlate(criar_rede()) == []


def test_cto_isolada():
    rede = criar_rede()
    fail(rede, "CTO-05")
    [inc] = correlate(rede)
    assert (inc.root, inc.clients, inc.priority) == ("CTO-05", 60, "Alta")
    assert inc.suppressed == []


def test_olt_02_fora_do_ar():
    rede = criar_rede()
    fail(rede, "OLT-02")
    [inc] = correlate(rede)
    assert (inc.root, inc.clients, inc.priority) == ("OLT-02", 240, "Crítica")
    assert sorted(inc.suppressed) == ["CTO-05", "CTO-06", "CTO-07", "CTO-08"]


def test_pop_a_fora_do_ar():
    rede = criar_rede()
    fail(rede, "POP-A")
    [inc] = correlate(rede)
    assert (inc.root, inc.clients, inc.priority) == ("POP-A", 490, "Crítica")


def test_backbone_fora_do_ar():
    rede = criar_rede()
    fail(rede, "Backbone")
    [inc] = correlate(rede)
    assert (inc.root, inc.clients, len(inc.suppressed)) == ("Backbone", 800, 17)


def test_falhas_independentes_abrem_dois_chamados():
    rede = criar_rede()
    fail(rede, "CTO-04")
    fail(rede, "CTO-09")
    incs = correlate(rede)
    assert [(i.root, i.clients, i.priority) for i in incs] == [
        ("CTO-04", 55, "Alta"),
        ("CTO-09", 75, "Alta"),
    ]


def test_pai_cai_depois_do_filho_une_na_raiz_mais_alta():
    rede = criar_rede()
    fail(rede, "CTO-05")
    fail(rede, "OLT-02")
    [inc] = correlate(rede)
    assert (inc.root, inc.clients) == ("OLT-02", 240)


@pytest.mark.parametrize("clientes,esperado", [
    (49, "Baixa"), (50, "Alta"), (199, "Alta"), (200, "Crítica"),
])
def test_limites_de_prioridade(clientes, esperado):
    assert priority(clientes) == esperado