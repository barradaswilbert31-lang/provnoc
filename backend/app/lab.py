from sqlalchemy import text
from sqlalchemy.engine import Engine

# Laboratório de ICMP: endereços de loopback respondem ao ping; a faixa 192.0.2.0/24
# (TEST-NET-1, reservada para documentação) não é roteada e não responde.
LAB_IPS = {"Backbone": "127.0.0.1", "POP-A": "127.0.0.2", "POP-B": "127.0.0.3",
           "OLT-01": "127.0.0.11", "OLT-02": "127.0.0.12", "OLT-03": "127.0.0.13"}
SEED_IPS = {"Backbone": "10.20.0.1", "POP-A": "10.20.0.2", "POP-B": "10.20.0.3",
            "OLT-01": "10.20.0.11", "OLT-02": "10.20.0.12", "OLT-03": "10.20.0.13"}


def _definir(engine: Engine, ips: dict[str, str]) -> int:
    total = 0
    with engine.begin() as conn:
        for nome, ip in ips.items():
            total += conn.execute(
                text("UPDATE devices SET ip = CAST(:ip AS inet) WHERE name = :n"),
                {"ip": ip, "n": nome}).rowcount
    return total


def _checar(nome: str) -> None:
    if nome not in LAB_IPS:
        raise ValueError(f"'{nome}' não tem endereço no laboratório. "
                         "CTOs são passivas: derrube a OLT. Opções: " + ", ".join(LAB_IPS))


def preparar(engine: Engine) -> int:
    """Aponta os equipamentos ativos para endereços de loopback (todos respondem)."""
    return _definir(engine, LAB_IPS)


def desfazer(engine: Engine) -> int:
    """Volta aos endereços do script seed.py."""
    return _definir(engine, SEED_IPS)


def derrubar(engine: Engine, nome: str) -> int:
    """Troca o endereço por um que não responde, como se o equipamento tivesse caído."""
    _checar(nome)
    return _definir(engine, {nome: "192.0.2." + LAB_IPS[nome].rsplit(".", 1)[1]})


def religar(engine: Engine, nome: str) -> int:
    _checar(nome)
    return _definir(engine, {nome: LAB_IPS[nome]})