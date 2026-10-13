import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.correlation import correlate, fail
from app.db import engine
from app.repository import load_rede, restore_all, save_status


@pytest.fixture
def rede_banco():
    try:
        restore_all(engine)
        rede = load_rede(engine)
    except SQLAlchemyError:
        pytest.skip("banco indisponível")
    if len(rede) != 18:
        pytest.skip("rode simulator/seed.py antes")
    yield rede
    restore_all(engine)


def test_queda_da_olt_02_gravada_no_banco(rede_banco):
    fail(rede_banco, "OLT-02")
    save_status(engine, rede_banco)
    [inc] = correlate(load_rede(engine))
    assert (inc.root, inc.clients, inc.priority) == ("OLT-02", 240, "Crítica")
    assert len(inc.suppressed) == 4