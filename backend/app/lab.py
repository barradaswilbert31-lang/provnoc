from sqlalchemy import bindparam, text
from sqlalchemy.engine import Engine

from .provedores import principal

# Laboratório: endereços de loopback respondem ao ping; a faixa 192.0.2.0/24
# (TEST-NET-1, reservada para documentação) não é roteada e não responde.
# O laboratório usa a rede simulada do provedor da plataforma.
LAB_IPS = {"Backbone": "127.0.0.1", "POP-A": "127.0.0.2", "POP-B": "127.0.0.3",
           "OLT-01": "127.0.0.11", "OLT-02": "127.0.0.12", "OLT-03": "127.0.0.13"}
SEED_IPS = {"Backbone": "10.20.0.1", "POP-A": "10.20.0.2", "POP-B": "10.20.0.3",
            "OLT-01": "10.20.0.11", "OLT-02": "10.20.0.12", "OLT-03": "10.20.0.13"}


def _definir(engine: Engine, ips: dict[str, str], if_index: int | None) -> int:
    total = 0
    with engine.begin() as conn:
        p = principal(conn)
        for nome, ip in ips.items():
            total += conn.execute(
                text("UPDATE devices SET ip = CAST(:ip AS inet), snmp_if_index = :i "
                     "WHERE provedor_id = :p AND name = :n"),
                {"ip": ip, "i": if_index, "n": nome, "p": p}).rowcount
    return total


def _checar(nome: str) -> None:
    if nome not in LAB_IPS:
        raise ValueError(f"'{nome}' não tem endereço no laboratório. "
                         "CTOs são passivas: derrube a OLT. Opções: " + ", ".join(LAB_IPS))


def preparar(engine: Engine) -> int:
    """Aponta os equipamentos ativos para loopback (todos respondem) e escolhe a interface 1 para o SNMP."""
    return _definir(engine, LAB_IPS, 1)


def desfazer(engine: Engine) -> int:
    """Volta aos endereços do script seed.py e remove a interface monitorada."""
    return _definir(engine, SEED_IPS, None)


def derrubar(engine: Engine, nome: str) -> int:
    """Troca o endereço por um que não responde (nem ao ping nem ao SNMP)."""
    _checar(nome)
    return _definir(engine, {nome: "192.0.2." + LAB_IPS[nome].rsplit(".", 1)[1]}, 1)


def religar(engine: Engine, nome: str) -> int:
    _checar(nome)
    return _definir(engine, {nome: LAB_IPS[nome]}, 1)