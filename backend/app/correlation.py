from dataclasses import dataclass


@dataclass
class Node:
    name: str
    type: str
    parent: str | None = None
    clients: int = 0          # só nas folhas (CTOs)
    status: str = "up"        # up | down


Rede = dict[str, Node]


@dataclass
class Incident:
    root: str                 # causa raiz
    devices: list[str]        # causa raiz + tudo abaixo dela
    suppressed: list[str]     # dependentes fora do ar (alertas suprimidos)
    clients: int              # clientes afetados
    priority: str


def descendants(rede: Rede, name: str) -> list[str]:
    result, fila = [], [name]
    while fila:
        atual = fila.pop(0)
        for n in rede.values():
            if n.parent == atual:
                result.append(n.name)
                fila.append(n.name)
    return result


def fail(rede: Rede, name: str) -> None:
    """Simula a queda: o equipamento e tudo abaixo dele ficam sem resposta."""
    for n in [name] + descendants(rede, name):
        rede[n].status = "down"


def root_causes(rede: Rede) -> list[str]:
    """Causa raiz = fora do ar cujo pai não está fora do ar (ou não tem pai)."""
    roots = []
    for n in rede.values():
        if n.status != "down":
            continue
        pai = rede.get(n.parent) if n.parent else None
        if pai is None or pai.status != "down":
            roots.append(n.name)
    return sorted(roots)


def priority(clients: int) -> str:
    if clients >= 200:
        return "Crítica"
    if clients >= 50:
        return "Alta"
    return "Baixa"


def correlate(rede: Rede) -> list[Incident]:
    """Um incidente por causa raiz, com impacto e alertas suprimidos."""
    incidentes = []
    for root in root_causes(rede):
        subtree = [root] + descendants(rede, root)
        clients = sum(rede[x].clients for x in subtree)
        suppressed = [x for x in subtree[1:] if rede[x].status == "down"]
        incidentes.append(Incident(root, subtree, suppressed, clients, priority(clients)))
    return incidentes