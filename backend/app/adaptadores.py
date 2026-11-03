"""Adaptadores de OLT: como ler o estado das ONUs de cada fabricante.

Os dados das ONUs (status, motivo da queda, sinal RX) ficam em MIBs proprietárias, com OIDs
diferentes em cada fabricante (Huawei, ZTE, Fiberhome, Parks, Intelbras...). O resto do
ProvNOC só conhece a interface daqui: ler(olt) -> lista de LeituraOnu.

- "simulado": o simulador de OLT do laboratório (sem rede; usa o estado simulado do banco).
- "snmp-lab": SNMP de verdade (GETNEXT), com o perfil de OIDs do laboratório. Um fabricante
  real é um novo Perfil com os OIDs dele, validado contra o equipamento.
"""
import random
import zlib
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class LeituraOnu:
    serie: str
    status: str                  # online | offline
    motivo: str | None = None    # na queda: los | dying_gasp | desconhecido
    rx_dbm: float | None = None


@dataclass
class OnuEsperada:
    """O que o ProvNOC sabe de uma ONU cadastrada nesta OLT (o simulador usa o estado simulado)."""
    serie: str
    sim_falha: str | None = None
    sim_atenuacao: float = 0.0
    ramo_em_falha: bool = False   # alguma CTO/porta PON entre a ONU e a OLT com falha simulada


@dataclass
class Olt:
    nome: str
    ip: str | None
    onus: list[OnuEsperada] = field(default_factory=list)


class LeituraFalhou(RuntimeError):
    """A OLT não respondeu: as ONUs dela ficam sem leitura (cinza), sem conclusão."""


class Adaptador(Protocol):
    descricao: str
    remoto: bool          # True: pode ser lido pelo coletor remoto, dentro da rede do provedor

    def ler(self, olt: Olt) -> list[LeituraOnu]: ...


def sinal_base(serie: str) -> float:
    """Sinal típico de uma ONU saudável, fixo por nº de série: de -14 a -23 dBm."""
    return -14.0 - (zlib.crc32(serie.encode()) % 900) / 100


class Simulado:
    """Simulador de OLT: sinal estável com pequena oscilação; queda por LOS quando a ONU ou o ramo
    dela (CTO/porta PON) tem falha simulada; dying gasp quando a falha simulada é de energia."""
    descricao = "Simulador de OLT (laboratório)"
    remoto = False        # usa o estado simulado do banco: só roda na plataforma

    def __init__(self, ruido: float = 0.15, rng: random.Random | None = None):
        self.ruido = ruido
        self.rng = rng or random.Random()

    def ler(self, olt: Olt) -> list[LeituraOnu]:
        saida = []
        for o in olt.onus:
            if o.sim_falha == "dying_gasp":
                saida.append(LeituraOnu(o.serie, "offline", "dying_gasp"))
            elif o.sim_falha == "los" or o.ramo_em_falha:
                saida.append(LeituraOnu(o.serie, "offline", "los"))
            else:
                rx = sinal_base(o.serie) - o.sim_atenuacao + self.rng.uniform(-self.ruido, self.ruido)
                saida.append(LeituraOnu(o.serie, "online", None, round(rx, 1)))
        return saida


@dataclass(frozen=True)
class Perfil:
    """OIDs de um fabricante: colunas da tabela de ONUs, indexadas pelo mesmo sufixo (porta.onu)."""
    nome: str
    serie: str
    status: str
    rx: str
    motivo: str | None
    online: frozenset = frozenset({1})
    motivos: dict = field(default_factory=dict)   # valor do OID -> los | dying_gasp
    rx_escala: float = 0.01                       # o valor vem em centésimos de dBm
    rx_invalido: frozenset = frozenset({2147483647, -2147483648})


# MIB do laboratório (arco 99999, o mesmo do agente simulado). Exemplo do formato, não de um fabricante.
LAB = "1.3.6.1.4.1.99999.10.1"
PERFIL_LAB = Perfil("laboratório", serie=LAB + ".2", status=LAB + ".3", rx=LAB + ".4", motivo=LAB + ".5",
                    motivos={1: "los", 2: "dying_gasp"})


class Snmp:
    """Lê a tabela de ONUs da OLT por SNMP (walk de cada coluna), com a credencial do .env (na
    plataforma) ou a do coletor remoto (veja para_coletor)."""
    remoto = True

    def __init__(self, perfil: Perfil, descricao: str, porta: int | None = None, credencial=None,
                 timeout: float | None = None):
        self.perfil, self.descricao = perfil, descricao
        self._porta, self._credencial, self._timeout = porta, credencial, timeout

    def _config(self):
        from .config import settings
        return (self._credencial if self._credencial is not None else settings.credencial_snmp,
                self._porta or settings.snmp_port, self._timeout or settings.snmp_timeout)

    def ler(self, olt: Olt) -> list[LeituraOnu]:
        from . import snmp
        if not olt.ip:
            raise LeituraFalhou(f"{olt.nome} sem endereço IP")
        cred, porta, timeout = self._config()
        if not cred:
            raise LeituraFalhou("SNMP desligado (sem comunidade ou usuário no .env)")
        p = self.perfil

        def coluna(base: str) -> dict[str, object]:
            return {oid[len(base) + 1:]: v for oid, v in snmp.walk(olt.ip, base, cred, porta, timeout, limite=20000)}
        try:
            series, status, rx = coluna(p.serie), coluna(p.status), coluna(p.rx)
            motivos = coluna(p.motivo) if p.motivo else {}
        except snmp.SnmpError as e:
            raise LeituraFalhou(f"{olt.nome}: {e}") from None
        saida = []
        for idx, serie in series.items():
            if not isinstance(serie, str) or not serie.strip():
                continue
            on = status.get(idx) in p.online
            valor = rx.get(idx)
            dbm = round(valor * p.rx_escala, 1) if isinstance(valor, int) and valor not in p.rx_invalido else None
            motivo = None if on else p.motivos.get(motivos.get(idx), "desconhecido")
            saida.append(LeituraOnu(serie.strip().upper(), "online" if on else "offline", motivo, dbm if on else None))
        return saida


def para_coletor(nome: str, credencial, porta: int, timeout: float) -> "Snmp | None":
    """O mesmo adaptador, com a credencial SNMP do coletor remoto. None: não é lido pelo coletor."""
    a = ADAPTADORES.get(nome)
    if not isinstance(a, Snmp):
        return None
    return Snmp(a.perfil, a.descricao, porta=porta, credencial=credencial, timeout=timeout)


ADAPTADORES: dict[str, Adaptador] = {
    "simulado": Simulado(),
    "snmp-lab": Snmp(PERFIL_LAB, "SNMP, perfil do laboratório (exemplo do formato)"),
}
