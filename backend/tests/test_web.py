from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
WEB = Path(__file__).resolve().parent.parent / "web"


def test_raiz_redireciona_para_a_interface():
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/app/"


def test_interface_servida_com_cabecalhos_de_seguranca():
    r = client.get("/app/")
    assert r.status_code == 200 and "ProvNOC" in r.text
    csp = r.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert r.headers["x-frame-options"] == "DENY"


def test_javascript_com_tipo_correto():
    r = client.get("/app/app.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]


def test_docs_continua_sem_csp_restritivo():
    r = client.get("/docs")
    assert r.status_code == 200 and "content-security-policy" not in r.headers


def test_javascript_nao_injeta_html_nem_executa_texto():
    codigo = (WEB / "app.js").read_text(encoding="utf-8")
    assert "innerHTML" not in codigo and "eval(" not in codigo
    assert "outerHTML" not in codigo and "document.write" not in codigo