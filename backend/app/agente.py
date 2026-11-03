"""Agente coletor remoto: mede a rede do provedor e envia os lotes à plataforma por HTTPS.

Roda dentro da rede do provedor e só abre conexões de saída. Não usa o banco nem o .env
da plataforma; a configuração vem de variáveis de ambiente (ou de um arquivo --env):

    PROVNOC_URL              endereço da plataforma (https://...)
    PROVNOC_COLLECTOR_TOKEN  token gerado em POST /collectors/register
    PROVNOC_CA_FILE          opcional: certificado da plataforma, se for autoassinado
    SNMP_COMMUNITY, SNMP_PORT, SNMP_TIMEOUT   opcionais: SNMP desligado sem comunidade
    SNMP_VERSION=3, SNMP_USER, SNMP_AUTH_PROTOCOL, SNMP_AUTH_PASSWORD   SNMPv3 (authNoPriv)
    SNMP_PRIV_PASSWORD (e SNMP_PRIV_PROTOCOL=AES)  SNMPv3 cifrado (authPriv); exige cryptography
    PROVNOC_LLDP_HORAS       de quanto em quanto tempo ler os vizinhos LLDP (padrão 6; 0 desliga)
    ACS_URL, ACS_USUARIO, ACS_SENHA   opcionais: NBI do GenieACS do provedor (http://servidor:7557)

Uso: python -m app.agente [--env agente.env] [-n 3]
"""
import argparse
import json
import os
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from .lldp import ler_vizinhos
from .sondas import Pinger, amostra_snmp, credencial_snmp, ping, sondar

LOCAIS = {"localhost", "127.0.0.1", "::1"}
INTERVALO_MIN, INTERVALO_MAX = 10, 3600
MAX_RESPOSTA = 1_000_000   # bytes


class NaoAutorizado(Exception):
    """Token inválido ou revogado: não adianta tentar de novo."""


class ErroDeRede(Exception):
    """Falha passageira (rede, servidor fora, resposta inválida): tenta no próximo ciclo."""


def validar_url(url: str) -> str:
    """Só HTTPS. HTTP é aceito apenas para a própria máquina (laboratório)."""
    p = urlsplit(url.strip())
    if p.username or p.password:
        raise ValueError("PROVNOC_URL não pode conter usuário ou senha")
    if p.scheme == "https" and p.hostname:
        return url.strip().rstrip("/")
    if p.scheme == "http" and p.hostname in LOCAIS:
        return url.strip().rstrip("/")
    raise ValueError("PROVNOC_URL precisa usar https:// (http:// só para localhost, em laboratório)")


class Cliente:
    """Fala com a plataforma. Verifica o certificado sempre; aceita um certificado próprio via cafile."""

    def __init__(self, url: str, token: str, cafile: str | None = None, timeout: float = 10):
        self.url = validar_url(url)
        if not token.startswith("pnc_"):
            raise ValueError("PROVNOC_COLLECTOR_TOKEN ausente ou em formato inválido")
        self._token = token
        self.timeout = timeout
        self._ctx = ssl.create_default_context(cafile=cafile) if self.url.startswith("https") else None

    def _pedir(self, metodo: str, caminho: str, corpo: dict | None = None) -> dict:
        dados = json.dumps(corpo, default=str).encode() if corpo is not None else None
        req = urllib.request.Request(self.url + caminho, data=dados, method=metodo, headers={
            "Authorization": f"Bearer {self._token}", "Content-Type": "application/json",
            "User-Agent": "provnoc-agente/1"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self._ctx) as r:
                return json.loads(r.read(MAX_RESPOSTA))
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise NaoAutorizado("a plataforma recusou o token (inválido ou revogado)")
            detalhe = e.read(2000).decode(errors="replace")
            raise ErroDeRede(f"HTTP {e.code}: {detalhe}")
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            raise ErroDeRede(str(getattr(e, "reason", e)))

    def get(self, caminho: str) -> dict:
        return self._pedir("GET", caminho)

    def post(self, caminho: str, corpo: dict) -> dict:
        return self._pedir("POST", caminho, corpo)


def montar_lote(alvos: list[dict], resultados: list[tuple[bool, dict | None]], onus: list[dict] | None = None) -> dict:
    itens = []
    for a, (icmp, amostra) in zip(alvos, resultados):
        snmp = {"ok": True, **amostra} if amostra else {"ok": False}
        itens.append({"device": a["name"], "icmp": {"ok": icmp}, "snmp": snmp})
    return {"sent_at": datetime.now(timezone.utc).isoformat(), "items": itens, "onus": onus or []}


def ler_onus(olts: list[dict], fabrica: Callable[[str], object] | None) -> list[dict]:
    """Lê as ONUs de cada OLT pedida pela plataforma, dentro da rede do provedor.

    fabrica(adaptador) devolve o adaptador com a credencial SNMP do coletor (ou None, se este
    coletor não sabe ler aquele tipo). Só vão para o lote as ONUs cadastradas na plataforma.
    """
    from .adaptadores import LeituraFalhou, Olt, OnuEsperada
    saida = []
    for o in olts:
        adaptador = fabrica(o.get("adaptador", "")) if fabrica else None
        if adaptador is None:
            saida.append({"olt": o["nome"], "ok": False,
                          "erro": "este coletor não lê esse tipo de OLT (SNMP desligado?)"})
            continue
        esperadas = set(o.get("onus", []))
        try:
            lidas = adaptador.ler(Olt(o["nome"], o.get("ip"), [OnuEsperada(s) for s in sorted(esperadas)]))
        except LeituraFalhou as e:
            saida.append({"olt": o["nome"], "ok": False, "erro": str(e)[:300]})
            continue
        saida.append({"olt": o["nome"], "ok": True, "leituras": [
            {"serie": x.serie, "status": x.status, "motivo": x.motivo, "rx_dbm": x.rx_dbm}
            for x in lidas if x.serie in esperadas]})
    return saida


def enviar_lldp(cliente, alvos: list[dict], leitor: Callable[[str], list], saida=print) -> dict:
    """Lê os vizinhos LLDP de cada equipamento com IP e envia à plataforma. Quem não responde
    ao SNMP fica de fora (a leitura anterior dele continua valendo)."""
    equipamentos, falhas = [], 0
    for a in alvos:
        try:
            equipamentos.append({"device": a["name"], "vizinhos": leitor(a["ip"])})
        except Exception:                           # sem SNMP ou sem LLDP-MIB neste equipamento
            falhas += 1
    resp = cliente.post("/collectors/lldp", {"sent_at": datetime.now(timezone.utc).isoformat(),
                                             "equipamentos": equipamentos})
    saida(f"LLDP enviado: {len(equipamentos)} equipamento(s) lido(s), {falhas} sem resposta")
    return resp


def ler_acs(cfg: dict, acs_cliente) -> tuple[dict | None, list[dict]]:
    """Lê os roteadores no GenieACS e executa os reinícios pedidos pela plataforma."""
    if "acs" not in cfg and not cfg.get("tarefas_acs"):
        return None, []
    from .acs import AcsFalhou, CpeEsperado
    if acs_cliente is None:
        erro = "este coletor não tem o endereço do ACS (ACS_URL)"
        return ({"ok": False, "erro": erro} if "acs" in cfg else None,
                [{"id": t["id"], "ok": False, "resultado": erro} for t in cfg.get("tarefas_acs", [])])
    lido = None
    if "acs" in cfg:
        try:
            leituras = acs_cliente.ler([CpeEsperado(s) for s in cfg["acs"].get("series", [])])
            lido = {"ok": True, "leituras": [
                {"serie": x.serie, "acs_id": x.acs_id, "fabricante": x.fabricante, "modelo": x.modelo,
                 "firmware": x.firmware, "ultimo_contato": x.ultimo_contato.isoformat() if x.ultimo_contato else None,
                 "uptime_s": x.uptime_s, "wifi": x.wifi[:8], "aparelhos": x.aparelhos}
                for x in leituras if x.serie in set(cfg["acs"].get("series", []))]}
        except AcsFalhou as e:
            lido = {"ok": False, "erro": str(e)[:300]}
    feitas = []
    for t in cfg.get("tarefas_acs", []):
        try:
            ok, msg = acs_cliente.reiniciar(t["acs_id"])
        except AcsFalhou as e:
            ok, msg = False, str(e)
        feitas.append({"id": t["id"], "ok": ok, "resultado": msg[:300]})
    return lido, feitas


def rodar(cliente, pinger: Pinger = ping, getter: Callable | None = None, n: int | None = None,
          parar: threading.Event | None = None, saida=print, leitor_lldp: Callable | None = None,
          lldp_horas: float = 6.0, fabrica_olt: Callable | None = None, acs_cliente=None) -> int:
    """Laço do agente. Devolve 0 ao terminar os n ciclos, 2 se o token foi recusado.
    Com leitor_lldp, também lê os vizinhos LLDP no primeiro ciclo e a cada lldp_horas."""
    parar = parar or threading.Event()
    feitos = 0
    ultimo_lldp: float | None = None
    while not parar.is_set() and (n is None or feitos < n):
        inicio = time.monotonic()
        intervalo = 60
        try:
            cfg = cliente.get("/collectors/config")
            intervalo = max(INTERVALO_MIN, min(int(cfg.get("intervalo", 60)), INTERVALO_MAX))
            alvos = [a for a in cfg.get("alvos", []) if a.get("ip")]
            resultados = sondar(alvos, pinger, getter)
            onus = ler_onus(cfg.get("olts", []), fabrica_olt)
            lote = montar_lote(alvos, resultados, onus)
            lote["acs"], lote["tarefas_acs"] = ler_acs(cfg, acs_cliente)
            resp = cliente.post("/collectors/ingest", lote)
            responderam = sum(1 for icmp, am in resultados if icmp or am)
            saida(f"lote enviado: {responderam}/{len(alvos)} responderam"
                  + (f"; ONUs de {sum(1 for o in onus if o['ok'])}/{len(onus)} OLT(s) lidas" if onus else ""))
            for linha in resp.get("mudancas", []):
                saida(f"  • {linha}")
            if resp.get("ignorados"):
                saida(f"  ignorados pela plataforma: {', '.join(resp['ignorados'])}")
            if leitor_lldp and lldp_horas > 0 and (ultimo_lldp is None
                                                   or time.monotonic() - ultimo_lldp >= lldp_horas * 3600):
                enviar_lldp(cliente, alvos, leitor_lldp, saida)
                ultimo_lldp = time.monotonic()
        except NaoAutorizado as e:
            saida(f"parando: {e}")
            return 2
        except ErroDeRede as e:
            saida(f"falha ao falar com a plataforma: {e} (nova tentativa no próximo ciclo)")
        feitos += 1
        if n is None or feitos < n:
            parar.wait(max(0.0, intervalo - (time.monotonic() - inicio)))
    return 0


def _ler_env(caminho: str) -> None:
    """Lê KEY=VALUE de um arquivo sem sobrescrever o que já está no ambiente."""
    for linha in Path(caminho).read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if linha and not linha.startswith("#") and "=" in linha:
            k, v = linha.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.agente", description=__doc__.split("\n")[0])
    ap.add_argument("--env", help="arquivo com as variáveis do agente")
    ap.add_argument("-n", type=int, help="quantidade de ciclos (sem -n, roda até Ctrl+C)")
    ap.add_argument("--lldp", action="store_true", help="só lê os vizinhos LLDP agora, envia e termina")
    args = ap.parse_args(argv)
    for fluxo in (sys.stdout, sys.stderr):
        # rodando como serviço, a saída vai para arquivo na codificação do Windows; um "•" não
        # pode derrubar o agente
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(errors="replace")
    if args.env:
        _ler_env(args.env)
    try:
        cliente = Cliente(os.environ.get("PROVNOC_URL", ""), os.environ.get("PROVNOC_COLLECTOR_TOKEN", ""),
                          os.environ.get("PROVNOC_CA_FILE") or None)
        credencial = credencial_snmp(os.environ.get("SNMP_VERSION"), os.environ.get("SNMP_COMMUNITY"),
                                     os.environ.get("SNMP_USER"), os.environ.get("SNMP_AUTH_PROTOCOL"),
                                     os.environ.get("SNMP_AUTH_PASSWORD"), os.environ.get("SNMP_PRIV_PASSWORD"),
                                     os.environ.get("SNMP_PRIV_PROTOCOL"))
        porta = int(os.environ.get("SNMP_PORT", "161"))
        timeout = float(os.environ.get("SNMP_TIMEOUT", "1.0"))
        lldp_horas = float(os.environ.get("PROVNOC_LLDP_HORAS", "6") or 0)
    except (ValueError, OSError, ssl.SSLError) as e:
        print(f"configuração inválida: {e}", file=sys.stderr)
        return 1
    getter = (lambda ip, idx: amostra_snmp(ip, idx, credencial, porta, timeout)) if credencial else None
    modo = "desligado" if not credencial else ("v2c" if isinstance(credencial, str) else
                                               "v3 com autenticação e criptografia AES" if credencial.cifra
                                               else "v3 com autenticação")
    leitor = (lambda ip: ler_vizinhos(ip, credencial, porta, timeout)) if credencial else None
    from .adaptadores import para_coletor
    fabrica = (lambda nome: para_coletor(nome, credencial, porta, timeout)) if credencial else None
    acs_cliente = None
    if os.environ.get("ACS_URL"):
        from .acs import GenieAcs
        try:
            acs_cliente = GenieAcs(os.environ["ACS_URL"], os.environ.get("ACS_USUARIO") or None,
                                   os.environ.get("ACS_SENHA") or None)
        except ValueError as e:
            print(f"configuração inválida: {e}", file=sys.stderr)
            return 1
    if args.lldp:
        if not leitor:
            print("A leitura LLDP usa SNMP: configure SNMP_COMMUNITY ou SNMP_VERSION=3.", file=sys.stderr)
            return 1
        try:
            alvos = [a for a in cliente.get("/collectors/config").get("alvos", []) if a.get("ip")]
            resp = enviar_lldp(cliente, alvos, leitor)
        except (NaoAutorizado, ErroDeRede) as e:
            print(f"falhou: {e}", file=sys.stderr)
            return 2
        if resp.get("ignorados"):
            print(f"  ignorados pela plataforma: {', '.join(resp['ignorados'])}")
        return 0
    print(f"agente ligado: {cliente.url} (SNMP {modo}; LLDP " +
          (f"a cada {lldp_horas:g} h)" if leitor and lldp_horas > 0 else "desligado)"))
    try:
        return rodar(cliente, getter=getter, n=args.n, leitor_lldp=leitor, lldp_horas=lldp_horas, fabrica_olt=fabrica,
                     acs_cliente=acs_cliente)
    except KeyboardInterrupt:
        print("\nagente parado.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
