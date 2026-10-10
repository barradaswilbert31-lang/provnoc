from .correlation import Node, Rede

CTO_CLIENTES = [65, 70, 60, 55, 60, 62, 58, 60, 75, 80, 70, 85]


def criar_rede() -> Rede:
    nos = [
        Node("Backbone", "router"),
        Node("POP-A", "pop", "Backbone"),
        Node("POP-B", "pop", "Backbone"),
        Node("OLT-01", "olt", "POP-A"),
        Node("OLT-02", "olt", "POP-A"),
        Node("OLT-03", "olt", "POP-B"),
    ]
    pais = ["OLT-01"] * 4 + ["OLT-02"] * 4 + ["OLT-03"] * 4
    for i, (pai, cl) in enumerate(zip(pais, CTO_CLIENTES), start=1):
        nos.append(Node(f"CTO-{i:02d}", "cto", pai, cl))
    return {n.name: n for n in nos}