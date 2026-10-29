import logging
import threading
import time
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy.engine import Engine

from .collector import collect_cycle
from .cycle import run_cycle
from .locks import trava
from .retention import limpar

log = logging.getLogger("provnoc")

MODOS = ("coleta", "simulacao")
INTERVALO_MIN, INTERVALO_MAX = 10, 3600   # menos de 10 s sobrecarrega a rede monitorada
LIMPEZA_A_CADA = 6 * 3600                 # segundos entre duas limpezas de medições antigas

Ciclo = Callable[[Engine], list[str]]


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Agendador:
    """Roda um ciclo a cada `intervalo` segundos numa thread própria, contados do início de um
    ciclo ao início do próximo. Um ciclo que falha é registrado e o seguinte roda normalmente."""

    def __init__(self, engine: Engine, ciclo: Ciclo, modo: str, intervalo: int, retencao_dias: int):
        self.engine = engine
        self.ciclo = ciclo
        self.modo = modo
        self.intervalo = intervalo
        self.retencao_dias = retencao_dias
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self._mutex = threading.Lock()
        self._ultima_limpeza_mono: float | None = None
        self._estado = {"ciclos": 0, "pulados": 0, "falhas": 0, "ultimo_ciclo": None,
                        "ultimo_resultado": [], "ultimo_erro": None, "ultima_limpeza": None,
                        "medicoes_apagadas": 0}

    # ---------- ciclo ----------
    def rodar_uma_vez(self) -> None:
        """Um ciclo completo. Se outro processo está no meio de um ciclo, este é pulado."""
        try:
            with trava(self.engine, "ciclo") as consegui:
                if not consegui:
                    self._registrar(pulados=1)
                    log.warning("ciclo pulado: outro processo está coletando")
                    return
                resultado = self.ciclo(self.engine)
            self._registrar(ciclos=1, ultimo_ciclo=_agora(), ultimo_resultado=resultado,
                            ultimo_erro=None)
            for linha in resultado:
                log.info("ciclo: %s", linha)
        except Exception as e:  # a thread não pode morrer por causa de um ciclo ruim
            self._registrar(falhas=1, ultimo_ciclo=_agora(), ultimo_erro=str(e))
            log.exception("ciclo falhou")
        self._limpar_se_preciso()

    def _limpar_se_preciso(self) -> None:
        if self.retencao_dias <= 0:
            return
        agora = time.monotonic()
        if self._ultima_limpeza_mono is not None and agora - self._ultima_limpeza_mono < LIMPEZA_A_CADA:
            return
        self._ultima_limpeza_mono = agora
        try:
            with trava(self.engine, "limpeza") as consegui:
                if not consegui:
                    return
                n = limpar(self.engine, self.retencao_dias)
            self._registrar(medicoes_apagadas=n, ultima_limpeza=_agora())
            if n:
                log.info("retenção: %s medições com mais de %s dias apagadas", n, self.retencao_dias)
        except Exception:
            log.exception("limpeza de medições falhou")

    def _registrar(self, **campos) -> None:
        with self._mutex:
            for k, v in campos.items():
                if k in ("ciclos", "pulados", "falhas", "medicoes_apagadas"):
                    self._estado[k] += v
                else:
                    self._estado[k] = v

    # ---------- thread ----------
    def _laco(self) -> None:
        while not self._parar.is_set():
            inicio = time.monotonic()
            self.rodar_uma_vez()
            self._parar.wait(max(0.0, self.intervalo - (time.monotonic() - inicio)))

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._parar.clear()
        self._thread = threading.Thread(target=self._laco, name="provnoc-agendador", daemon=True)
        self._thread.start()

    def parar(self, timeout: float = 30) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(timeout)

    @property
    def ativo(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def estado(self) -> dict:
        with self._mutex:
            e = dict(self._estado, ultimo_resultado=list(self._estado["ultimo_resultado"]))
        return {"ativo": self.ativo, "modo": self.modo, "intervalo": self.intervalo,
                "retencao_dias": self.retencao_dias, **e}


def criar_agendador(engine: Engine, modo: str, intervalo: int, retencao_dias: int,
                    simulacao_habilitada: bool = False) -> Agendador:
    """Valida a configuração e monta o agendador. Configuração inválida gera ValueError na partida."""
    if modo not in MODOS:
        raise ValueError(f"SCHEDULER_MODE inválido: '{modo}'. Use 'coleta' ou 'simulacao'.")
    if modo == "simulacao" and not simulacao_habilitada:
        raise ValueError("SCHEDULER_MODE=simulacao exige ENABLE_SIMULATION=true no .env")
    if not INTERVALO_MIN <= intervalo <= INTERVALO_MAX:
        raise ValueError(f"SCHEDULER_INTERVAL precisa estar entre {INTERVALO_MIN} e {INTERVALO_MAX} segundos")
    if retencao_dias < 0:
        raise ValueError("RETENTION_DAYS não pode ser negativo (0 desliga a limpeza)")
    ciclo: Ciclo = collect_cycle if modo == "coleta" else run_cycle
    return Agendador(engine, ciclo, modo, intervalo, retencao_dias)
