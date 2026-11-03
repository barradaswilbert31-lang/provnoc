"""Roteadores dos clientes pela gerência TR-069 (ACS): o GenieACS de verdade ou o simulador.

O ProvNOC só usa o que ajuda o atendimento: se o roteador fala com o ACS, há quanto tempo está
ligado, se o Wi-Fi está ligado (por banda) e quantos aparelhos estão conectados. Por LGPD,
nada do nome da rede, de MACs ou do nome dos aparelhos. A única ação é reiniciar.

O GenieACS é consultado pela NBI (API REST, porta 7557): GET /devices com query e projection,
e POST /devices/<id>/tasks?connection_request com {"name": "reboot"}.
"""
import base64
import json
import random
import ssl
import urllib.error
import urllib.parse
import urllib.request
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

MODOS = {"simulado": "Simulador de ACS (laboratório)", "genieacs": "GenieACS (TR-069)"}
LOTE = 100                       # números de série por consulta à NBI
CONTATO_ANTIGO = timedelta(hours=24)


class AcsFalhou(RuntimeError):
    """O ACS não respondeu: os dados anteriores dos roteadores continuam, sem conclusão nova."""


@dataclass
class LeituraCpe:
    serie: str
    acs_id: str | None = None
    fabricante: str | None = None
    modelo: str | None = None
    firmware: str | None = None
    ultimo_contato: datetime | None = None
    uptime_s: int | None = None
    wifi: list[dict] = field(default_factory=list)      # [{"banda": "2,4 GHz", "ativo": True}]
    aparelhos: int | None = None


@dataclass
class CpeEsperado:
    """O que o ProvNOC sabe de cada ONU (o simulador usa o estado simulado)."""
    serie: str
    onu_online: bool = True
    modelo: str | None = None
    uptime_s: int | None = None
    lido_em: datetime | None = None
    sim_sem_contato: bool = False
    sim_wifi_desligado: bool = False


# ---------- leitura do documento do GenieACS ----------
def _valor(doc: dict, caminho: str):
    no = doc
    for parte in caminho.split("."):
        if not isinstance(no, dict) or parte not in no:
            return None
        no = no[parte]
    return no.get("_value") if isinstance(no, dict) else None


def _filhos(doc: dict, caminho: str) -> list[tuple[str, dict]]:
    no = doc
    for parte in caminho.split("."):
        if not isinstance(no, dict) or parte not in no:
            return []
        no = no[parte]
    return sorted(((k, v) for k, v in no.items() if k.isdigit() and isinstance(v, dict)), key=lambda kv: int(kv[0]))


def _banda(texto, padrao: str) -> str:
    """A banda pela frequência ("2.4GHz", "5GHz") ou pelo padrão 802.11 ("b,g,n" é 2,4; "a,n,ac" é 5)."""
    import re
    t = str(texto or "").lower().replace("802.11", "")
    if "2.4" in t or "2,4" in t:
        return "2,4 GHz"
    if re.search(r"\b5\s*g", t) or t.strip() == "5":
        return "5 GHz"
    letras = set(re.split(r"[\s,/;]+", t)) - {""}
    if letras & {"b", "g"}:
        return "2,4 GHz"
    if letras & {"a", "ac"}:
        return "5 GHz"
    return padrao


def _inteiro(v) -> int | None:
    try:
        return int(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _data(v) -> datetime | None:
    if not v:
        return None
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def interpretar(doc: dict) -> LeituraCpe:
    """Um dispositivo da NBI do GenieACS, nos modelos TR-098 (InternetGatewayDevice) ou TR-181 (Device)."""
    ident = doc.get("_deviceId") or {}
    igd = "InternetGatewayDevice"
    wifi = []
    for k, w in _filhos(doc, f"{igd}.LANDevice.1.WLANConfiguration"):
        banda = _banda(_valor(w, "OperatingFrequencyBand") or _valor(w, "Standard"), f"rede {k}")
        wifi.append({"banda": banda, "ativo": bool(_valor(w, "Enable"))})
    if not wifi:                                                     # TR-181
        radios = {k: _banda(_valor(r, "OperatingFrequencyBand"), f"rádio {k}") for k, r in _filhos(doc, "Device.WiFi.Radio")}
        for k, s in _filhos(doc, "Device.WiFi.SSID"):
            ref = str(_valor(s, "LowerLayers") or "")
            radio = ref.rstrip(".").split(".")[-1] if "Radio" in ref else k
            wifi.append({"banda": radios.get(radio, f"rede {k}"), "ativo": bool(_valor(s, "Enable"))})
    return LeituraCpe(
        serie=str(ident.get("_SerialNumber") or "").upper(), acs_id=doc.get("_id"),
        fabricante=ident.get("_Manufacturer"),
        modelo=ident.get("_ProductClass") or _valor(doc, f"{igd}.DeviceInfo.ModelName") or _valor(doc, "Device.DeviceInfo.ModelName"),
        firmware=_valor(doc, f"{igd}.DeviceInfo.SoftwareVersion") or _valor(doc, "Device.DeviceInfo.SoftwareVersion"),
        ultimo_contato=_data(doc.get("_lastInform")),
        uptime_s=_inteiro(_valor(doc, f"{igd}.DeviceInfo.UpTime") or _valor(doc, "Device.DeviceInfo.UpTime")),
        wifi=wifi,
        aparelhos=_inteiro(_valor(doc, f"{igd}.LANDevice.1.Hosts.HostNumberOfEntries")
                           or _valor(doc, "Device.Hosts.HostNumberOfEntries")))


PROJECAO = ",".join([
    "_deviceId", "_lastInform", "InternetGatewayDevice.DeviceInfo", "InternetGatewayDevice.LANDevice.1.WLANConfiguration",
    "InternetGatewayDevice.LANDevice.1.Hosts.HostNumberOfEntries", "Device.DeviceInfo", "Device.WiFi.Radio",
    "Device.WiFi.SSID", "Device.Hosts.HostNumberOfEntries"])


class GenieAcs:
    """Cliente da NBI do GenieACS. Lê em lotes de números de série e pede o reboot."""
    remoto = True

    def __init__(self, url: str, usuario: str | None = None, senha: str | None = None, timeout: float = 5.0):
        p = urllib.parse.urlsplit(url or "")
        if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
            raise ValueError("Endereço do ACS inválido: use http(s)://servidor:7557, sem usuário na URL")
        self.url = url.rstrip("/")
        self.timeout = timeout
        self._auth = ("Basic " + base64.b64encode(f"{usuario}:{senha or ''}".encode()).decode()) if usuario else None

    def _pedir(self, metodo: str, caminho: str, corpo: dict | None = None) -> tuple[int, object]:
        req = urllib.request.Request(self.url + caminho, method=metodo,
                                     data=json.dumps(corpo).encode() if corpo is not None else None,
                                     headers={"Content-Type": "application/json", "User-Agent": "provnoc/1",
                                              **({"Authorization": self._auth} if self._auth else {})})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=ssl.create_default_context()) as r:
                dados = r.read(20_000_000)
                return r.status, (json.loads(dados) if dados.strip() else None)
        except urllib.error.HTTPError as e:
            raise AcsFalhou(f"o ACS respondeu HTTP {e.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            raise AcsFalhou(f"ACS sem resposta: {getattr(e, 'reason', e)}") from None

    def ler(self, esperados: list[CpeEsperado]) -> list[LeituraCpe]:
        series = sorted({e.serie for e in esperados})
        saida = []
        for i in range(0, len(series), LOTE):
            q = json.dumps({"_deviceId._SerialNumber": {"$in": series[i:i + LOTE]}})
            _, docs = self._pedir("GET", "/devices/?" + urllib.parse.urlencode({"query": q, "projection": PROJECAO}))
            saida += [interpretar(d) for d in (docs or []) if isinstance(d, dict)]
        return saida

    def reiniciar(self, acs_id: str) -> tuple[bool, str]:
        status, _ = self._pedir("POST", "/devices/" + urllib.parse.quote(acs_id, safe="")
                                + "/tasks?connection_request&timeout=3000", {"name": "reboot"})
        if status == 200:
            return True, "O roteador recebeu o pedido e está reiniciando"
        return True, "Pedido aceito pelo ACS: o roteador reinicia na próxima vez que se comunicar"


FABRICANTE = {"HG": "Huawei", "EG": "Huawei", "F6": "ZTE", "AN": "Fiberhome"}


class AcsSimulado:
    """Roteador simulado: fala com o ACS quando a ONU está no ar (e sem a falha simulada de contato)."""
    remoto = False

    def __init__(self, rng: random.Random | None = None):
        self.rng = rng or random.Random()

    def ler(self, esperados: list[CpeEsperado]) -> list[LeituraCpe]:
        agora = datetime.now(timezone.utc)
        saida = []
        for e in esperados:
            if not e.onu_online or e.sim_sem_contato:
                continue                                             # sem Inform: o ACS fica com o último contato
            h = zlib.crc32(e.serie.encode())
            if e.uptime_s is not None and e.lido_em is not None:
                uptime = e.uptime_s + max(0, int((agora - e.lido_em).total_seconds()))
            else:
                uptime = 3600 * (6 + h % 400)
            modelo = e.modelo or "HG8145V5"
            saida.append(LeituraCpe(
                serie=e.serie, acs_id=f"SIM-{modelo}-{e.serie}", fabricante=FABRICANTE.get(modelo[:2], "Genérico"),
                modelo=modelo, firmware=f"V5R{19 + h % 3}C10S{100 + h % 50}", ultimo_contato=agora, uptime_s=uptime,
                wifi=[{"banda": "2,4 GHz", "ativo": not e.sim_wifi_desligado},
                      {"banda": "5 GHz", "ativo": not e.sim_wifi_desligado}],
                aparelhos=0 if e.sim_wifi_desligado else 1 + (h >> 4) % 11))
        return saida


def adaptador(modo: str | None):
    """O ACS de um provedor quando a plataforma lê direto (None: não há como ler daqui)."""
    from .config import settings
    if modo == "simulado":
        return AcsSimulado()
    if modo == "genieacs" and settings.acs_url:
        return GenieAcs(settings.acs_url, settings.acs_usuario,
                        settings.acs_senha.get_secret_value() if settings.acs_senha else None, settings.acs_timeout)
    return None


# ---------- banco ----------
def modo_do_provedor(conn, provedor: int) -> str | None:
    from sqlalchemy import text
    return conn.execute(text("SELECT acs FROM provedores WHERE id = :p"), {"p": provedor}).scalar()


def esperados(conn, provedor: int) -> list[tuple[int, CpeEsperado]]:
    from sqlalchemy import text
    return [(r.id, CpeEsperado(r.numero_serie, r.status == "online", r.modelo, r.uptime_s, r.lido_em,
                               bool(r.sim_sem_contato), bool(r.sim_wifi_desligado)))
            for r in conn.execute(text(
                "SELECT o.id, o.numero_serie, o.status, o.modelo, c.uptime_s, c.lido_em, c.sim_sem_contato, "
                "c.sim_wifi_desligado FROM onus o LEFT JOIN cpes c ON c.onu_id = o.id WHERE o.provedor_id = :p"),
                {"p": provedor})]


def gravar(conn, provedor: int, leituras: list[LeituraCpe]) -> int:
    from sqlalchemy import text
    ids = {r.numero_serie: r.id for r in conn.execute(text(
        "SELECT id, numero_serie FROM onus WHERE provedor_id = :p"), {"p": provedor})}
    n = 0
    for l in leituras:
        onu = ids.get(l.serie)
        if onu is None:
            continue
        conn.execute(text(
            "INSERT INTO cpes (onu_id, acs_id, fabricante, modelo, firmware, ultimo_contato, uptime_s, wifi, aparelhos, lido_em) "
            "VALUES (:o, :a, :f, :m, :fw, :c, :u, CAST(:w AS jsonb), :ap, now()) ON CONFLICT (onu_id) DO UPDATE SET "
            "acs_id = EXCLUDED.acs_id, fabricante = EXCLUDED.fabricante, modelo = EXCLUDED.modelo, "
            "firmware = EXCLUDED.firmware, ultimo_contato = EXCLUDED.ultimo_contato, uptime_s = EXCLUDED.uptime_s, "
            "wifi = EXCLUDED.wifi, aparelhos = EXCLUDED.aparelhos, lido_em = now()"),
            {"o": onu, "a": (l.acs_id or "")[:200] or None, "f": (l.fabricante or "")[:60] or None,
             "m": (l.modelo or "")[:60] or None, "fw": (l.firmware or "")[:60] or None, "c": l.ultimo_contato,
             "u": l.uptime_s, "w": json.dumps(l.wifi[:8]), "ap": l.aparelhos})
        n += 1
    return n


def coletar(conn, provedor: int, remotas: dict | None = None) -> list[str]:
    """Atualiza os roteadores do provedor. remotas: o que o coletor remoto leu do ACS
    ({"ok": bool, "leituras": [LeituraCpe], "erro": ...}), num ciclo que veio dele."""
    modo = modo_do_provedor(conn, provedor)
    if not modo:
        return []
    lista = esperados(conn, provedor)
    if not lista:
        return []
    try:
        if modo == "genieacs" and remotas is not None:
            if not remotas.get("ok"):
                raise AcsFalhou(remotas.get("erro") or "o coletor não conseguiu ler o ACS")
            leituras = remotas.get("leituras", [])
        else:
            a = adaptador(modo)
            if a is None:
                return []                                            # lido pelo coletor remoto
            leituras = a.ler([e for _, e in lista])
    except AcsFalhou as e:
        return [f"Roteadores sem leitura: {e}"]
    gravar(conn, provedor, leituras)
    return []


def resumo_do_cliente(conn, onu_id: int | None, modo: str | None) -> dict:
    from sqlalchemy import text
    out = {"modo": modo, "descricao": MODOS.get(modo or ""), "cpe": None, "tarefas": []}
    if not onu_id or not modo:
        return out
    c = conn.execute(text("SELECT * FROM cpes WHERE onu_id = :o"), {"o": onu_id}).one_or_none()
    if c is not None:
        agora = datetime.now(timezone.utc)
        sem_contato = c.ultimo_contato is None or agora - c.ultimo_contato > CONTATO_ANTIGO
        out["cpe"] = {"fabricante": c.fabricante, "modelo": c.modelo, "firmware": c.firmware,
                      "ultimo_contato": c.ultimo_contato, "uptime_s": c.uptime_s, "wifi": c.wifi or [],
                      "aparelhos": c.aparelhos, "sem_contato": sem_contato,
                      "simulacao": {"sem_contato": c.sim_sem_contato, "wifi_desligado": c.sim_wifi_desligado}}
    out["tarefas"] = [dict(t._mapping) for t in conn.execute(text(
        "SELECT id, tipo, estado, pedida_por, pedida_em, concluida_em, resultado FROM acs_tarefas "
        "WHERE onu_id = :o ORDER BY id DESC LIMIT 5"), {"o": onu_id})]
    return out


def reiniciar(engine, provedor: int, cliente_id: int, usuario: str, ip: str | None = None) -> dict:
    """Pede o reboot do roteador do cliente: na hora, se a plataforma alcança o ACS; senão, fica
    pendente e o coletor remoto executa no próximo ciclo."""
    from sqlalchemy import text
    from .auth import audit
    with engine.begin() as conn:
        modo = modo_do_provedor(conn, provedor)
        if not modo:
            raise LookupError("Este provedor não tem gerência TR-069 (ACS) configurada")
        r = conn.execute(text("SELECT o.id, o.numero_serie, c.acs_id FROM onus o LEFT JOIN cpes c ON c.onu_id = o.id "
                              "WHERE o.cliente_id = :c AND o.provedor_id = :p"), {"c": cliente_id, "p": provedor}).one_or_none()
        if r is None:
            raise LookupError("Cliente sem ONU cadastrada")
        if r.acs_id is None:
            raise LookupError("O ACS ainda não conhece este roteador (ele nunca se comunicou)")
        if conn.execute(text("SELECT 1 FROM acs_tarefas WHERE onu_id = :o AND estado = 'pendente'"), {"o": r.id}).first():
            raise LookupError("Já há um pedido de reinício pendente para este roteador")
        tid = conn.execute(text("INSERT INTO acs_tarefas (provedor_id, onu_id, tipo, pedida_por) "
                                "VALUES (:p, :o, 'reiniciar', :u) RETURNING id"),
                           {"p": provedor, "o": r.id, "u": usuario}).scalar_one()
        audit("roteador_reiniciar", usuario, f"cliente {cliente_id}", f"ONU {r.numero_serie}", ip, conn)
    a = adaptador(modo)
    if a is None:
        return {"id": tid, "estado": "pendente", "resultado": "O coletor remoto envia o pedido no próximo ciclo"}
    if isinstance(a, AcsSimulado):
        with engine.begin() as conn:
            conn.execute(text("UPDATE cpes SET uptime_s = 0, ultimo_contato = now(), lido_em = now() WHERE onu_id = :o"),
                         {"o": r.id})
        ok, msg = True, "Roteador simulado reiniciado"
    else:
        try:
            ok, msg = a.reiniciar(r.acs_id)
        except AcsFalhou as e:
            ok, msg = False, str(e)
    return concluir(engine, tid, ok, msg)


def concluir(engine, tarefa_id: int, ok: bool, resultado: str | None, provedor: int | None = None) -> dict:
    from sqlalchemy import text
    with engine.begin() as conn:
        t = conn.execute(text(
            "UPDATE acs_tarefas SET estado = :e, resultado = :r, concluida_em = now() WHERE id = :i AND estado = 'pendente'"
            + (" AND provedor_id = :p" if provedor else "") + " RETURNING id, estado, resultado"),
            {"e": "feita" if ok else "falhou", "r": (resultado or "")[:300] or None, "i": tarefa_id, "p": provedor}).one_or_none()
    return dict(t._mapping) if t else {"id": tarefa_id, "estado": "ignorada", "resultado": None}


def pendentes(conn, provedor: int) -> list[dict]:
    """Pedidos que o coletor remoto deve executar (com o identificador do aparelho no ACS)."""
    from sqlalchemy import text
    return [{"id": r.id, "tipo": r.tipo, "acs_id": r.acs_id} for r in conn.execute(text(
        "SELECT t.id, t.tipo, c.acs_id FROM acs_tarefas t JOIN cpes c ON c.onu_id = t.onu_id "
        "WHERE t.provedor_id = :p AND t.estado = 'pendente' AND c.acs_id IS NOT NULL "
        "AND t.pedida_em > now() - interval '1 hour' ORDER BY t.id LIMIT 50"), {"p": provedor})]
