from sqlalchemy import text
from sqlalchemy.engine import Engine

from .auth import audit


def limpar(engine: Engine, dias: int) -> int:
    """Apaga medições com mais de `dias` dias e devolve quantas saíram. 0 desliga a limpeza.

    Só a tabela measurements cresce a cada ciclo (uma linha por equipamento). Alertas,
    incidentes e auditoria ficam: eles sustentam as métricas e o histórico dos incidentes.
    """
    if dias < 0:
        raise ValueError("RETENTION_DAYS não pode ser negativo")
    if dias == 0:
        return 0
    with engine.begin() as conn:
        n = conn.execute(text("DELETE FROM measurements WHERE at < now() - make_interval(days => :d)"),
                         {"d": dias}).rowcount
        if n:
            audit("retencao", "sistema", "measurements",
                  f"{n} medições com mais de {dias} dias apagadas", conn=conn)
        # rede de acesso: sinal das ONUs por 90 dias, quedas por 1 ano (prazos fixos do plano)
        sinal = conn.execute(text("DELETE FROM onu_sinal WHERE at < now() - interval '90 days'")).rowcount
        quedas = conn.execute(text("DELETE FROM onu_eventos WHERE at < now() - interval '365 days'")).rowcount
        if sinal or quedas:
            audit("retencao", "sistema", "onus", f"{sinal} leituras de sinal e {quedas} eventos de ONU antigos "
                  "apagados", conn=conn)
    return n
