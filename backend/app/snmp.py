"""Cliente SNMP mínimo (GET e GETNEXT, com walk), em Python puro: v2c aqui e v3 em app.snmpv3.

Escrito sem dependências porque o Windows de desenvolvimento bloqueia bibliotecas com
extensões binárias. Tudo o que chega da rede é tratado como não confiável: o decodificador
confere limites e tamanhos e só levanta SnmpError.
"""
import os
import socket
import time
from typing import Callable

# tipos ASN.1/BER e SNMP
INTEGER, OCTETS, NULO, OID = 0x02, 0x04, 0x05, 0x06
SEQUENCIA = 0x30
IPADDR, COUNTER32, GAUGE32, TIMETICKS, OPACO, COUNTER64 = 0x40, 0x41, 0x42, 0x43, 0x44, 0x46
SEM_OBJETO, SEM_INSTANCIA, FIM_DA_MIB = 0x80, 0x81, 0x82
GET_REQUEST, GET_NEXT, GET_RESPONSE, REPORT = 0xA0, 0xA1, 0xA2, 0xA8
MAX_WALK = 2000          # linhas no máximo por walk (uma tabela LLDP tem algumas dezenas)
VERSAO_V2C, VERSAO_V3 = 1, 3
MAX_PROFUNDIDADE = 6

SYS_UPTIME = "1.3.6.1.2.1.1.3.0"
SYS_NAME = "1.3.6.1.2.1.1.5.0"
IF_OPER_STATUS = "1.3.6.1.2.1.2.2.1.8"   # + .<ifIndex>


class SnmpError(Exception):
    """Resposta malformada ou erro devolvido pelo agente."""


class SnmpTimeout(SnmpError):
    """O agente não respondeu a tempo."""


# ---------------- codificação ----------------
def _tamanho(n: int) -> bytes:
    if n < 128:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def tlv(tag: int, valor: bytes) -> bytes:
    return bytes([tag]) + _tamanho(len(valor)) + valor


def codificar_inteiro(n: int) -> bytes:
    tam = max(1, (n.bit_length() + 8) // 8)          # espaço para o bit de sinal
    return tlv(INTEGER, n.to_bytes(tam, "big", signed=True))


def codificar_sem_sinal(tag: int, n: int) -> bytes:
    tam = max(1, (n.bit_length() + 8) // 8)          # um zero à esquerda se o bit alto estiver ligado
    return tlv(tag, n.to_bytes(tam, "big"))


def codificar_oid(oid: str) -> bytes:
    try:
        arcos = [int(x) for x in oid.strip(".").split(".")]
    except ValueError:
        raise SnmpError(f"OID inválido: {oid!r}")
    if len(arcos) < 2 or arcos[0] > 2 or (arcos[0] < 2 and arcos[1] > 39) or min(arcos) < 0:
        raise SnmpError(f"OID inválido: {oid!r}")
    corpo = bytearray()
    for a in [40 * arcos[0] + arcos[1]] + arcos[2:]:     # o primeiro subidentificador junta os 2 primeiros arcos
        grupo = [a & 0x7F]
        a >>= 7
        while a:
            grupo.append(0x80 | (a & 0x7F))
            a >>= 7
        corpo += bytes(reversed(grupo))
    return tlv(OID, bytes(corpo))


def montar_get(request_id: int, comunidade: str, oids: list[str], tipo: int = GET_REQUEST) -> bytes:
    varbinds = b"".join(tlv(SEQUENCIA, codificar_oid(o) + tlv(NULO, b"")) for o in oids)
    pdu = tlv(tipo, codificar_inteiro(request_id) + codificar_inteiro(0)
              + codificar_inteiro(0) + tlv(SEQUENCIA, varbinds))
    return tlv(SEQUENCIA, codificar_inteiro(VERSAO_V2C) + tlv(OCTETS, comunidade.encode()) + pdu)


# ---------------- decodificação ----------------
def ler_tlv(dados: bytes, pos: int) -> tuple[int, bytes, int]:
    """Lê um elemento BER em dados[pos:]. Devolve (tag, conteúdo, próxima posição)."""
    if pos + 2 > len(dados):
        raise SnmpError("resposta truncada")
    tag, tam = dados[pos], dados[pos + 1]
    pos += 2
    if tam & 0x80:
        n = tam & 0x7F
        if n == 0 or n > 4:
            raise SnmpError("tamanho BER não suportado")
        if pos + n > len(dados):
            raise SnmpError("resposta truncada")
        tam = int.from_bytes(dados[pos:pos + n], "big")
        pos += n
    if pos + tam > len(dados):
        raise SnmpError("tamanho maior que a resposta")
    return tag, dados[pos:pos + tam], pos + tam


def _inteiro(b: bytes) -> int:
    if not b or len(b) > 9:
        raise SnmpError("inteiro inválido")
    return int.from_bytes(b, "big", signed=True)


def _sem_sinal(b: bytes) -> int:
    if not b or len(b) > 9:
        raise SnmpError("inteiro inválido")
    return int.from_bytes(b, "big")


def decodificar_oid(b: bytes) -> str:
    if not b:
        raise SnmpError("OID vazio")
    arcos, atual = [], 0
    for i, byte in enumerate(b):
        atual = (atual << 7) | (byte & 0x7F)
        if atual > 2**64:
            raise SnmpError("OID inválido")
        if not byte & 0x80:
            arcos.append(atual)
            atual = 0
        elif i == len(b) - 1:
            raise SnmpError("OID truncado")
    primeiro = arcos[0]
    inicio = [primeiro // 40, primeiro % 40] if primeiro < 80 else [2, primeiro - 80]
    return ".".join(str(x) for x in inicio + arcos[1:])


def decodificar_valor(tag: int, b: bytes):
    """Converte o valor de um varbind. Devolve None para 'não existe'."""
    if tag == INTEGER:
        return _inteiro(b)
    if tag in (COUNTER32, GAUGE32, TIMETICKS, COUNTER64):
        return _sem_sinal(b)
    if tag == OCTETS:
        return b.decode("utf-8", errors="replace")
    if tag == OID:
        return decodificar_oid(b)
    if tag == IPADDR:
        if len(b) != 4:
            raise SnmpError("IpAddress inválido")
        return ".".join(str(x) for x in b)
    if tag in (NULO, SEM_OBJETO, SEM_INSTANCIA, FIM_DA_MIB):
        return None
    if tag == OPACO:
        return b.hex()
    raise SnmpError(f"tipo desconhecido: 0x{tag:02x}")


def ler_pdu(pdu: bytes) -> dict:
    """Conteúdo de um PDU (o mesmo no v2c e no v3): request-id, erro, índice do erro e varbinds."""
    campos, p = [], 0
    for _ in range(3):
        t, b, p = ler_tlv(pdu, p)
        if t != INTEGER:
            raise SnmpError("cabeçalho do PDU inválido")
        campos.append(_inteiro(b))
    t, lista, p = ler_tlv(pdu, p)
    if t != SEQUENCIA or p != len(pdu):
        raise SnmpError("lista de variáveis inválida")
    varbinds, q = [], 0
    while q < len(lista):
        t, vb, q = ler_tlv(lista, q)
        if t != SEQUENCIA:
            raise SnmpError("variável inválida")
        t1, b1, r = ler_tlv(vb, 0)
        if t1 != OID:
            raise SnmpError("OID ausente")
        t2, b2, r = ler_tlv(vb, r)
        if r != len(vb):
            raise SnmpError("variável com bytes sobrando")
        varbinds.append((decodificar_oid(b1), decodificar_valor(t2, b2)))
    return {"request_id": campos[0], "erro": campos[1], "indice_erro": campos[2], "varbinds": varbinds}


def decodificar_mensagem(dados: bytes) -> dict:
    """Decodifica uma mensagem SNMPv2c. Devolve {versao, comunidade, tipo_pdu, request_id,
    erro, indice_erro, varbinds: [(oid, valor)]}."""
    tag, corpo, fim = ler_tlv(dados, 0)
    if tag != SEQUENCIA or fim != len(dados):
        raise SnmpError("mensagem inválida")
    t, b, pos = ler_tlv(corpo, 0)
    if t != INTEGER:
        raise SnmpError("versão ausente")
    versao = _inteiro(b)
    t, b, pos = ler_tlv(corpo, pos)
    if t != OCTETS:
        raise SnmpError("comunidade ausente")
    comunidade = b.decode("utf-8", errors="replace")
    tipo, pdu, pos = ler_tlv(corpo, pos)
    if tipo not in (GET_REQUEST, GET_NEXT, GET_RESPONSE) or pos != len(corpo):
        raise SnmpError("PDU não suportado")
    pdu_lido = ler_pdu(pdu)
    return {"versao": versao, "comunidade": comunidade, "tipo_pdu": tipo, **pdu_lido}


# ---------------- cliente ----------------
def trocar(ip: str, porta: int, pedido: bytes, timeout: float, aceitar: Callable[[bytes], object],
           tentativas: int = 1) -> tuple[object, float]:
    """Envia o pedido e espera a resposta. Devolve (o que aceitar() devolveu, tempo em ms).

    Só considera datagramas do próprio endereço consultado. aceitar() devolve None para
    "não é a minha resposta" (continua esperando) e pode levantar SnmpError para encerrar.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        for _ in range(max(1, tentativas)):
            inicio = time.perf_counter()
            limite = inicio + timeout
            s.sendto(pedido, (ip, porta))
            while True:
                restante = limite - time.perf_counter()
                if restante <= 0:
                    break
                s.settimeout(restante)
                try:
                    dados, origem = s.recvfrom(65535)
                except socket.timeout:
                    break
                except OSError as e:                      # ex.: ICMP "porta inalcançável" no Windows
                    raise SnmpTimeout(f"sem resposta de {ip}: {e}")
                if origem[0] != ip or origem[1] != porta:
                    continue                              # ignora respostas de outro endereço
                resultado = aceitar(dados)
                if resultado is not None:
                    return resultado, (time.perf_counter() - inicio) * 1000
    raise SnmpTimeout(f"sem resposta de {ip}")


def get(ip: str, oids: list[str], credencial, porta: int = 161,
        timeout: float = 1.0, tentativas: int = 1, tipo: int = GET_REQUEST) -> tuple[dict, float]:
    """GET (ou GETNEXT) de vários OIDs. Devolve ({oid: valor ou None}, tempo de resposta em ms).

    credencial: a comunidade (texto, SNMPv2c) ou um app.snmpv3.UsuarioV3 (SNMPv3).
    Só aceita resposta que venha do próprio endereço consultado e que repita o request-id.
    No GETNEXT, as chaves são os OIDs seguintes, que o agente devolve.
    """
    if not oids or len(oids) > 20:
        raise SnmpError("peça de 1 a 20 OIDs")
    if tipo not in (GET_REQUEST, GET_NEXT):
        raise SnmpError("tipo de pedido não suportado")
    if not isinstance(credencial, str):
        from . import snmpv3
        return snmpv3.get(ip, oids, credencial, porta, timeout, tentativas, tipo)
    request_id = int.from_bytes(os.urandom(4), "big") & 0x7FFFFFFF
    pedido = montar_get(request_id, credencial, oids, tipo)

    def aceitar(dados: bytes):
        try:
            msg = decodificar_mensagem(dados)
        except SnmpError:
            return None                                   # lixo na porta: ignora e espera a resposta certa
        if msg["tipo_pdu"] != GET_RESPONSE or msg["request_id"] != request_id:
            return None
        if msg["erro"] != 0:
            raise SnmpError(f"o agente devolveu erro {msg['erro']}")
        return dict(msg["varbinds"])

    return trocar(ip, porta, pedido, timeout, aceitar, tentativas)


def _arcos(oid: str) -> tuple[int, ...]:
    return tuple(int(x) for x in oid.strip(".").split("."))


def dentro(oid: str, base: str) -> bool:
    """oid fica abaixo de base (comparando arcos, e não texto: 1.3.6.10 não está em 1.3.6.1)."""
    a, b = _arcos(oid), _arcos(base)
    return len(a) > len(b) and a[:len(b)] == b


def walk(ip: str, base: str, credencial, porta: int = 161, timeout: float = 1.0,
         tentativas: int = 1, limite: int = MAX_WALK) -> list[tuple[str, object]]:
    """Percorre a subárvore base com GETNEXT. Devolve [(oid, valor)] em ordem.

    Para quando sai da subárvore, no fim da MIB, se o agente não avançar (OID igual ou menor:
    agente com defeito, evita laço infinito) ou ao atingir o limite de linhas.
    """
    codificar_oid(base)                       # valida o OID antes de ir à rede
    linhas: list[tuple[str, object]] = []
    atual = base
    while len(linhas) < limite:
        valores, _ = get(ip, [atual], credencial, porta, timeout, tentativas, GET_NEXT)
        # pedimos uma variável; o RouterOS (7.16), no fim de uma tabela, devolve o próprio OID vazio
        # e mais o próximo objeto da MIB: vale a primeira que avança
        seguinte = next(((o, v) for o, v in valores.items() if _arcos(o) > _arcos(atual)), None)
        if seguinte is None:
            break
        proximo, valor = seguinte
        if not dentro(proximo, base):
            break
        linhas.append((proximo, valor))
        atual = proximo
    return linhas
