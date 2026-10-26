from app import collector, snmp
from app.config import settings


def com_comunidade(monkeypatch):
    monkeypatch.setattr(settings, "snmp_community", "comunidade-de-teste-1")
    monkeypatch.setattr(settings, "snmp_port", 1161)


def test_desligado_sem_comunidade(monkeypatch):
    monkeypatch.setattr(settings, "snmp_community", None)
    monkeypatch.setattr(snmp, "get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("não deveria consultar")))
    assert collector.snmp_padrao("127.0.0.1", 1) is None


def test_amostra_com_uptime_e_interface(monkeypatch):
    com_comunidade(monkeypatch)
    pedido = {}

    def falso(ip, oids, comunidade, porta, timeout):
        pedido.update(ip=ip, oids=oids, porta=porta)
        return {snmp.SYS_UPTIME: 123456, snmp.IF_OPER_STATUS + ".3": 2}, 3.14159
    monkeypatch.setattr(snmp, "get", falso)
    assert collector.snmp_padrao("127.0.0.12", 3) == {"rtt_ms": 3.14, "uptime_s": 1234, "if_status": 2}
    assert pedido["oids"] == [snmp.SYS_UPTIME, snmp.IF_OPER_STATUS + ".3"] and pedido["porta"] == 1161


def test_sem_ifindex_so_pede_o_uptime(monkeypatch):
    com_comunidade(monkeypatch)
    monkeypatch.setattr(snmp, "get", lambda ip, oids, *a, **k: ({snmp.SYS_UPTIME: 500}, 1.0)
                        if oids == [snmp.SYS_UPTIME] else (_ for _ in ()).throw(AssertionError(oids)))
    assert collector.snmp_padrao("127.0.0.1") == {"rtt_ms": 1.0, "uptime_s": 5, "if_status": None}


def test_agente_mudo_ou_com_erro_devolve_none(monkeypatch):
    com_comunidade(monkeypatch)
    for erro in (snmp.SnmpTimeout("x"), snmp.SnmpError("y")):
        monkeypatch.setattr(snmp, "get", lambda *a, _e=erro, **k: (_ for _ in ()).throw(_e))
        assert collector.snmp_padrao("127.0.0.1", 1) is None


def test_objeto_inexistente_ainda_conta_como_agente_vivo(monkeypatch):
    com_comunidade(monkeypatch)
    monkeypatch.setattr(snmp, "get", lambda *a, **k: ({snmp.SYS_UPTIME: None, snmp.IF_OPER_STATUS + ".1": None}, 2.0))
    assert collector.snmp_padrao("127.0.0.1", 1) == {"rtt_ms": 2.0, "uptime_s": None, "if_status": None}