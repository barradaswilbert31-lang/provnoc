"""Importação de topologia a partir do Zabbix (API JSON-RPC, somente leitura).

O Zabbix não guarda a hierarquia da rede, então a topologia vem de tags em cada host:

    provnoc:tipo      router, pop, olt, cto, switch ou radio (obrigatória)
    provnoc:pai       nome técnico (host) do equipamento pai; vazio = raiz
    provnoc:clientes  número de clientes (só nas folhas)

O IP vem da interface principal do host (SNMP de preferência). O resultado vira um CSV
e segue o mesmo caminho da importação por arquivo: prévia, tudo ou nada, auditoria e
desfazer. Tag ausente não apaga dado: para um equipamento que já existe, vale o valor atual.
"""
import csv
import io
import json
import ssl
import urllib.error
import urllib.request

from .agente import validar_url
from .topology_import import MAX_LINHAS

TAG_TIPO, TAG_PAI, TAG_CLIENTES = "provnoc:tipo", "provnoc:pai", "provnoc:clientes"
PRIORIDADE_INTERFACE = {2: 0, 1: 1, 4: 2, 3: 3}   # SNMP, agente, JMX, IPMI
MAX_RESPOSTA = 10_000_000


class ZabbixErro(Exception):
    """Falha ao falar com o Zabbix (rede, certificado, token, resposta inválida)."""


class ClienteZabbix:
    def __init__(self, url: str, token: str, cafile: str | None = None, timeout: float = 15):
        base = validar_url(url)
        self.endpoint = base if base.endswith(".php") else base + "/api_jsonrpc.php"
        if not token:
            raise ValueError("ZABBIX_TOKEN não configurado")
        self._token = token
        self.timeout = timeout
        self._ctx = ssl.create_default_context(cafile=cafile) if self.endpoint.startswith("https") else None

    def chamar(self, metodo: str, params: dict):
        corpo = json.dumps({"jsonrpc": "2.0", "method": metodo, "params": params, "id": 1}).encode()
        req = urllib.request.Request(self.endpoint, data=corpo, method="POST", headers={
            "Content-Type": "application/json-rpc", "Authorization": f"Bearer {self._token}",
            "User-Agent": "provnoc/1"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self._ctx) as r:
                dados = json.loads(r.read(MAX_RESPOSTA))
        except urllib.error.HTTPError as e:
            raise ZabbixErro(f"o Zabbix respondeu HTTP {e.code}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ZabbixErro(f"sem conexão com o Zabbix: {getattr(e, 'reason', e)}")
        except ValueError:
            raise ZabbixErro("o Zabbix devolveu uma resposta que não é JSON")
        if not isinstance(dados, dict):
            raise ZabbixErro("resposta inválida do Zabbix")
        if "error" in dados:
            e = dados["error"] if isinstance(dados["error"], dict) else {}
            detalhe = str(e.get("data") or e.get("message") or "erro")
            if any(p in detalhe.lower() for p in ("session terminated", "not authori", "re-login")):
                raise ZabbixErro("o Zabbix recusou o token: confira o ZABBIX_TOKEN")
            raise ZabbixErro(f"o Zabbix recusou o pedido: {detalhe[:200]}")
        return dados.get("result")

    def hosts(self, grupo: str | None = None) -> list[dict]:
        params = {"output": ["hostid", "host", "name", "status"],
                  "selectInterfaces": ["ip", "dns", "type", "main", "useip"],
                  "selectTags": ["tag", "value"], "sortfield": "host"}
        if grupo:
            grupos = self.chamar("hostgroup.get", {"output": ["groupid"], "filter": {"name": [grupo]}})
            if not grupos:
                raise ZabbixErro(f"o grupo '{grupo}' não existe no Zabbix")
            params["groupids"] = [g["groupid"] for g in grupos]
        resultado = self.chamar("host.get", params)
        if not isinstance(resultado, list):
            raise ZabbixErro("resposta inválida do Zabbix para host.get")
        return resultado


def _ip(host: dict) -> str | None:
    interfaces = [i for i in host.get("interfaces") or [] if isinstance(i, dict)]
    principais = [i for i in interfaces if str(i.get("main")) == "1"] or interfaces
    principais.sort(key=lambda i: PRIORIDADE_INTERFACE.get(int(i.get("type") or 0), 9))
    for i in principais:
        if str(i.get("useip")) == "1" and i.get("ip"):   # IP inválido é recusado depois, pela análise
            return i["ip"]
    return None


def para_csv(hosts: list[dict], existentes: dict) -> tuple[str, list[dict]]:
    """Converte os hosts do Zabbix no CSV da importação. Devolve (csv, ignorados)."""
    linhas, ignorados = [], []
    for h in hosts:
        nome = str(h.get("host") or "").strip()
        tags = {}
        for t in h.get("tags") or []:
            if isinstance(t, dict) and str(t.get("tag", "")).startswith("provnoc:"):
                tags[t["tag"]] = str(t.get("value") or "").strip()
        atual = existentes.get(nome)
        if str(h.get("status")) == "1":
            ignorados.append({"host": nome, "motivo": "host desativado no Zabbix"})
            continue
        if not tags.get(TAG_TIPO):
            ignorados.append({"host": nome, "motivo": f"sem a tag {TAG_TIPO}"})
            continue
        if TAG_PAI in tags:
            pai = tags[TAG_PAI]
        elif atual is not None:
            pai = atual["parent"] or ""
        else:
            ignorados.append({"host": nome, "motivo": f"equipamento novo sem a tag {TAG_PAI}"})
            continue
        ip = _ip(h) or (atual["ip"] if atual else None) or ""
        if TAG_CLIENTES in tags:
            clientes = tags[TAG_CLIENTES]
        else:
            clientes = str(atual["clients"]) if atual else ""
        linhas.append([nome, tags[TAG_TIPO], pai, ip, clientes])
    if len(linhas) > MAX_LINHAS:
        raise ZabbixErro(f"o Zabbix trouxe {len(linhas)} hosts; o limite é {MAX_LINHAS}. "
                         "Use ZABBIX_GROUP para importar um grupo por vez.")
    saida = io.StringIO()
    w = csv.writer(saida, delimiter=";", lineterminator="\n")
    w.writerow(["nome", "tipo", "pai", "ip", "clientes"])
    w.writerows(linhas)
    return saida.getvalue(), ignorados
