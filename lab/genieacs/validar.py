"""Valida o cliente da NBI do ProvNOC (app/acs.py) contra um GenieACS de verdade.

Este script faz o papel de um roteador TR-069 (CPE): manda o Inform ao GenieACS pela porta
CWMP, responde às perguntas dele (GetParameterNames, GetParameterValues...) com um modelo de
dados TR-098 pequeno e atende o pedido de conexão (connection request) para receber o Reboot.
Depois lê o roteador pela NBI, como o ProvNOC faz, e pede o reinício.

    docker compose -f lab/genieacs/docker-compose.yml up -d
    python ../lab/genieacs/validar.py          (a partir de backend/)
"""
import http.cookiejar
import re
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.acs import AcsFalhou, CpeEsperado, GenieAcs  # noqa: E402

CWMP = "http://127.0.0.1:7547/"
NBI = "http://127.0.0.1:7557"
PORTA_CR = 7548                                   # connection request: o GenieACS chama o "roteador" aqui
SERIE = "LABT00000001"
IGD = "InternetGatewayDevice."
MODELO = {                                        # TR-098 mínimo: o que o ProvNOC lê
    IGD + "DeviceInfo.Manufacturer": ("xsd:string", "ProvNOC Lab"),
    IGD + "DeviceInfo.ManufacturerOUI": ("xsd:string", "00AABB"),
    IGD + "DeviceInfo.ProductClass": ("xsd:string", "LabRouter"),
    IGD + "DeviceInfo.SerialNumber": ("xsd:string", SERIE),
    IGD + "DeviceInfo.ModelName": ("xsd:string", "LabRouter 1"),
    IGD + "DeviceInfo.SoftwareVersion": ("xsd:string", "1.0.7"),
    IGD + "DeviceInfo.HardwareVersion": ("xsd:string", "A1"),
    IGD + "DeviceInfo.UpTime": ("xsd:unsignedInt", "93784"),
    IGD + "DeviceInfo.ProvisioningCode": ("xsd:string", ""),
    IGD + "ManagementServer.ConnectionRequestURL": ("xsd:string", f"http://host.docker.internal:{PORTA_CR}/"),
    IGD + "ManagementServer.ParameterKey": ("xsd:string", ""),
    IGD + "LANDevice.1.WLANConfiguration.1.Enable": ("xsd:boolean", "true"),
    IGD + "LANDevice.1.WLANConfiguration.1.Standard": ("xsd:string", "b,g,n"),
    IGD + "LANDevice.1.WLANConfiguration.1.SSID": ("xsd:string", "Casa do Cliente"),
    IGD + "LANDevice.1.WLANConfiguration.2.Enable": ("xsd:boolean", "false"),
    IGD + "LANDevice.1.WLANConfiguration.2.Standard": ("xsd:string", "a,n,ac"),
    IGD + "LANDevice.1.Hosts.HostNumberOfEntries": ("xsd:unsignedInt", "5"),
}
reinicios = []


def envelope(corpo: str, cwmp_id: str = "1") -> bytes:
    return ('<?xml version="1.0" encoding="UTF-8"?><soap-env:Envelope '
            'xmlns:soap-env="http://schemas.xmlsoap.org/soap/envelope/" xmlns:soap-enc="http://schemas.xmlsoap.org/soap/encoding/" '
            'xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            'xmlns:cwmp="urn:dslforum-org:cwmp-1-0"><soap-env:Header><cwmp:ID soap-env:mustUnderstand="1">'
            f'{cwmp_id}</cwmp:ID></soap-env:Header><soap-env:Body>{corpo}</soap-env:Body></soap-env:Envelope>').encode()


def valores(nomes: list[str]) -> str:
    itens = "".join(f"<ParameterValueStruct><Name>{n}</Name><Value xsi:type=\"{MODELO[n][0]}\">{escape(MODELO[n][1])}"
                    "</Value></ParameterValueStruct>" for n in nomes)
    return f'<ParameterList soap-enc:arrayType="cwmp:ParameterValueStruct[{len(nomes)}]">{itens}</ParameterList>'


def inform(evento: str) -> bytes:
    nomes = [n for n in MODELO if "DeviceInfo.HardwareVersion" in n or "SoftwareVersion" in n
             or "ProvisioningCode" in n or "ConnectionRequestURL" in n or "ParameterKey" in n]
    return envelope(
        "<cwmp:Inform><DeviceId><Manufacturer>ProvNOC Lab</Manufacturer><OUI>00AABB</OUI>"
        f"<ProductClass>LabRouter</ProductClass><SerialNumber>{SERIE}</SerialNumber></DeviceId>"
        f'<Event soap-enc:arrayType="cwmp:EventStruct[1]"><EventStruct><EventCode>{evento}</EventCode>'
        "<CommandKey></CommandKey></EventStruct></Event><MaxEnvelopes>1</MaxEnvelopes>"
        f"<CurrentTime>{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}</CurrentTime><RetryCount>0</RetryCount>"
        f"{valores(nomes)}</cwmp:Inform>")


def responder(pedido: str) -> bytes | None:
    """A resposta do roteador para cada RPC que o GenieACS manda."""
    cid = (re.search(r"<cwmp:ID[^>]*>([^<]*)<", pedido) or [None, "1"])[1]
    if "GetParameterNames" in pedido:
        caminho = re.search(r"<ParameterPath>([^<]*)<", pedido)[1]
        proximo = re.search(r"<NextLevel>([^<]*)<", pedido)[1] in ("true", "1")
        nomes = set()
        for n in MODELO:
            if not n.startswith(caminho):
                continue
            if not proximo:
                nomes.add(n)
                partes = n[len(caminho):].split(".")
                for i in range(1, len(partes)):
                    nomes.add(caminho + ".".join(partes[:i]) + ".")
            else:
                resto = n[len(caminho):].split(".")
                nomes.add(caminho + resto[0] + ("." if len(resto) > 1 else ""))
        itens = "".join(f"<ParameterInfoStruct><Name>{n}</Name><Writable>{'false' if n.endswith('.') else 'true'}</Writable>"
                        "</ParameterInfoStruct>" for n in sorted(nomes))
        return envelope(f'<cwmp:GetParameterNamesResponse><ParameterList soap-enc:arrayType="cwmp:ParameterInfoStruct'
                        f'[{len(nomes)}]">{itens}</ParameterList></cwmp:GetParameterNamesResponse>', cid)
    if "GetParameterValues" in pedido:
        pedidos = re.findall(r"<string>([^<]*)</string>", pedido)
        nomes = [n for p in pedidos for n in MODELO if n == p or (p.endswith(".") and n.startswith(p))]
        return envelope(f"<cwmp:GetParameterValuesResponse>{valores(nomes)}</cwmp:GetParameterValuesResponse>", cid)
    if "SetParameterValues" in pedido:
        return envelope("<cwmp:SetParameterValuesResponse><Status>0</Status></cwmp:SetParameterValuesResponse>", cid)
    if "cwmp:Reboot" in pedido:
        reinicios.append(time.time())
        return envelope("<cwmp:RebootResponse></cwmp:RebootResponse>", cid)
    if "AddObject" in pedido or "DeleteObject" in pedido or "Download" in pedido:
        return envelope("<soap-env:Fault><faultcode>Client</faultcode><faultstring>CWMP fault</faultstring><detail>"
                        "<cwmp:Fault><FaultCode>9000</FaultCode><FaultString>Não suportado no laboratório</FaultString>"
                        "</cwmp:Fault></detail></soap-env:Fault>", cid)
    return None


def sessao(evento: str) -> None:
    """Uma sessão CWMP completa: Inform, depois responde a tudo até o GenieACS encerrar (204)."""
    abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def post(dados: bytes | None) -> str:
        req = urllib.request.Request(CWMP, data=dados or b"", method="POST",
                                     headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": ""})
        with abridor.open(req, timeout=20) as r:
            return r.read().decode() if r.status == 200 else ""
    resposta = post(inform(evento))            # InformResponse
    resposta = post(None)                      # o roteador não tem pedidos: corpo vazio
    while resposta:
        resposta = post(responder(resposta) or b"")


class PedidoDeConexao(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        threading.Thread(target=sessao, args=("6 CONNECTION REQUEST",), daemon=True).start()


def instalar_provision() -> None:
    """Instala a provision do ProvNOC (provision-provnoc.js) e o preset que a aplica a todos."""
    import json
    script = (Path(__file__).parent / "provision-provnoc.js").read_bytes()
    preset = {"weight": 0, "channel": "provnoc", "events": {}, "precondition": "",
              "configurations": [{"type": "provision", "name": "provnoc"}]}
    for caminho, corpo in (("/provisions/provnoc", script), ("/presets/provnoc", json.dumps(preset).encode())):
        req = urllib.request.Request(NBI + caminho, data=corpo, method="PUT")
        urllib.request.urlopen(req, timeout=10).read()


def main() -> int:
    srv = HTTPServer(("0.0.0.0", PORTA_CR), PedidoDeConexao)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for _ in range(30):
        try:
            instalar_provision()
            break
        except OSError as e:
            print(f"aguardando a NBI: {e}")
            time.sleep(2)
    for tentativa in range(30):
        try:
            sessao("0 BOOTSTRAP")
            sessao("1 BOOT")
            break
        except OSError as e:
            print(f"aguardando o GenieACS (CWMP): {e}")
            time.sleep(3)
    acs = GenieAcs(NBI, timeout=15)
    lidas = []
    for _ in range(10):
        try:
            lidas = acs.ler([CpeEsperado(SERIE)])
        except AcsFalhou as e:
            print(f"aguardando a NBI: {e}")
        if lidas:
            break
        time.sleep(2)
    if not lidas:
        print("FALHA: a NBI não devolveu o roteador")
        return 1
    l = lidas[0]
    print(f"lido pela NBI: {l.serie} · {l.fabricante} {l.modelo} · firmware {l.firmware} · contato {l.ultimo_contato}")
    print(f"               ligado há {l.uptime_s} s · Wi-Fi {l.wifi} · {l.aparelhos} aparelho(s) · id {l.acs_id}")
    ok = (l.serie == SERIE and l.acs_id and l.ultimo_contato is not None and l.uptime_s == 93784
          and l.wifi == [{"banda": "2,4 GHz", "ativo": True}, {"banda": "5 GHz", "ativo": False}] and l.aparelhos == 5)
    try:
        print("reinício:", acs.reiniciar(l.acs_id))
    except AcsFalhou as e:
        print("FALHA no reinício:", e)
        ok = False
    for _ in range(20):
        if reinicios:
            break
        time.sleep(0.5)
    print("o roteador recebeu o Reboot:", "sim" if reinicios else "não")
    srv.shutdown()
    print("OK" if ok and reinicios else "FALHA")
    return 0 if ok and reinicios else 1


if __name__ == "__main__":
    raise SystemExit(main())
