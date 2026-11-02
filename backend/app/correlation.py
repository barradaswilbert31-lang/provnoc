from dataclasses import dataclass


@dataclass
class Node:
    name: str
    type: str
    parent: str | None = None
    clients: int = 0          # só nas folhas (CTOs)
    status: str = "up"        # up | down
    reserva: str | None = None   # pai reserva (segundo uplink, anel): só cai junto se os dois pais caírem


Rede = dict[str, Node]
PASSIVOS = ("cto", "pon")   # sem IP: o estado vem do pai ou das ONUs ligadas a eles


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


def isolados(rede: Rede, falhos: set[str]) -> list[str]:
    """Quem fica sem caminho quando os falhos param: eles e quem tem o pai (e o pai reserva, se
    houver) entre os isolados. Sem pai reserva, é o mesmo que o equipamento e tudo abaixo dele."""
    fora = {n for n in falhos if n in rede}
    mudou = True
    while mudou:
        mudou = False
        for n in rede.values():
            if n.name in fora or n.parent is None or n.parent not in fora:
                continue
            if n.reserva is None or n.reserva not in rede or n.reserva in fora:
                fora.add(n.name)
                mudou = True
    return sorted(fora)


def alcancaveis(rede: Rede, name: str) -> list[str]:
    """Quem depende do equipamento por algum caminho (pelo pai ou pelo pai reserva)."""
    saida, fila = [], [name]
    while fila:
        atual = fila.pop(0)
        for n in rede.values():
            if (n.parent == atual or n.reserva == atual) and n.name not in saida and n.name != name:
                saida.append(n.name)
                fila.append(n.name)
    return saida


def fail(rede: Rede, name: str) -> None:
    """Simula a queda: o equipamento e quem ficar sem caminho (contando o que já está fora) param."""
    fora = {n.name for n in rede.values() if n.status == "down"} | {name}
    for n in isolados(rede, fora):
        rede[n].status = "down"


def _explicado_por_cima(rede: Rede, n: Node) -> bool:
    """A queda de n é efeito de uma queda acima: o pai está fora e o pai reserva também (ou não há)."""
    pai = rede.get(n.parent) if n.parent else None
    if pai is None or pai.status != "down":
        return False
    reserva = rede.get(n.reserva) if n.reserva else None
    return reserva is None or reserva.status == "down"


def root_causes(rede: Rede) -> list[str]:
    """Causa raiz = fora do ar cuja queda não é explicada por cima: sem pai, pai no ar ou, com
    caminho redundante, o pai reserva no ar."""
    return sorted(n.name for n in rede.values() if n.status == "down" and not _explicado_por_cima(rede, n))


def ramo_afetado(rede: Rede, root: str, raizes: set[str] | None = None) -> list[str]:
    """A causa raiz e quem caiu por causa dela: descendo pelos filhos, só os fora do ar que não são
    causa raiz por conta própria (um filho com o pai reserva no ar é causa raiz, não efeito)."""
    raizes = set(root_causes(rede)) if raizes is None else raizes
    filhos: dict[str, list[str]] = {}
    for n in rede.values():
        if n.parent:
            filhos.setdefault(n.parent, []).append(n.name)
    ramo, fila = [root], [root]
    while fila:
        atual = fila.pop(0)
        for f in sorted(filhos.get(atual, [])):
            if rede[f].status == "down" and f not in raizes:
                ramo.append(f)
                fila.append(f)
    return ramo


def priority(clients: int) -> str:
    if clients >= 200:
        return "Crítica"
    if clients >= 50:
        return "Alta"
    return "Baixa"


def correlate(rede: Rede) -> list[Incident]:
    """Um incidente por causa raiz, com impacto (só o que caiu de fato) e alertas suprimidos."""
    incidentes = []
    raizes = root_causes(rede)
    for root in raizes:
        ramo = ramo_afetado(rede, root, set(raizes))
        clients = sum(rede[x].clients for x in ramo)
        incidentes.append(Incident(root, ramo, ramo[1:], clients, priority(clients)))
    return incidentes

def raiz_e_orfaos(pais: dict[str, str | None], tipos: dict[str, str]) -> tuple[str | None, list[str]]:
    """A raiz da rede e os órfãos (sem pai cadastrado, mas que não são a raiz).

    Entre os equipamentos sem pai, a raiz é o que tem mais equipamentos abaixo (o roteador de
    borda desempata); os outros sem pai são órfãos: provavelmente faltou cadastrar o pai, e uma
    queda neles abriria chamado como se fossem a raiz. Uma CTO ou porta PON sem pai é sempre órfã
    (são passivas).
    """
    filhos: dict[str, list[str]] = {}
    for n, p in pais.items():
        if p is not None:
            filhos.setdefault(p, []).append(n)

    def tamanho(n: str) -> int:
        total, fila, vistos = 0, [n], {n}
        while fila:
            for f in filhos.get(fila.pop(), []):
                if f not in vistos:
                    vistos.add(f)
                    total += 1
                    fila.append(f)
        return total

    sem_pai = [n for n, p in pais.items() if p is None and tipos.get(n) not in PASSIVOS]
    raiz = max(sem_pai, key=lambda n: (tamanho(n), tipos.get(n) == "router", n), default=None)
    orfaos = sorted(n for n, p in pais.items() if p is None and n != raiz)
    return raiz, orfaos


def orfaos(rede: Rede) -> list[str]:
    return raiz_e_orfaos({n.name: n.parent for n in rede.values()}, {n.name: n.type for n in rede.values()})[1]
