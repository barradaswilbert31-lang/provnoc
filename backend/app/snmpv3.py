"""SNMPv3 (USM, RFC 3414) no nível authNoPriv: autenticação sem criptografia, em Python puro.

A senha nunca trafega: cada mensagem leva uma assinatura HMAC feita com uma chave derivada
da senha e do engineID do equipamento. Quem captura o tráfego não consegue se passar pelo
coletor nem alterar as respostas. O conteúdo (uptime, estado da interface) segue legível;
a criptografia (authPriv, AES) é um passo separado.

Protocolos: "SHA" (usmHMACSHAAuthProtocol, HMAC-SHA-1-96) e "SHA-256"
(usmHMAC192SHA256AuthProtocol, RFC 7860).
"""
import hashlib
import hmac
import os
import threading
import time
from dataclasses import dataclass, field
from functools import lru_cache

from . import snmp
from .snmp import (GET_REQUEST, GET_RESPONSE, INTEGER, NULO, OCTETS, REPORT, SEQUENCIA, SnmpError,
                   codificar_inteiro, codificar_oid, tlv)

PROTOCOLOS = {"SHA": (hashlib.sha1, 12), "SHA-256": (hashlib.sha256, 24)}   # (hash, bytes da assinatura)
FLAG_AUTH, FLAG_PRIV, FLAG_REPORTAVEL = 0x01, 0x02, 0x04
MODELO_USM = 3
MAX_TAMANHO = 65507
JANELA = 150          # segundos de tolerância do relógio do agente (RFC 3414, 3.2)
MAX_INT31 = 2**31 - 1

USM_STATS = "1.3.6.1.6.3.15.1.1."
ERROS_REPORT = {
    USM_STATS + "1.0": "o agente não aceita esse nível de segurança",
    USM_STATS + "2.0": "fora da janela de tempo",
    USM_STATS + "3.0": "usuário desconhecido no agente",
    USM_STATS + "4.0": "engineID desconhecido",
    USM_STATS + "5.0": "senha de autenticação errada (assinatura recusada)",
    USM_STATS + "6.0": "erro de decifragem",
}
FORA_DA_JANELA, ENGINE_DESCONHECIDO = USM_STATS + "2.0", USM_STATS + "4.0"


@dataclass(frozen=True)
class UsuarioV3:
    nome: str
    senha: str = field(repr=False)          # nunca aparece em log nem em mensagem de erro
    protocolo: str = "SHA-256"

    def __post_init__(self):
        if not 1 <= len(self.nome.encode()) <= 32:
            raise ValueError("SNMP_USER precisa ter de 1 a 32 caracteres")
        if self.protocolo not in PROTOCOLOS:
            raise ValueError("SNMP_AUTH_PROTOCOL precisa ser SHA ou SHA-256")
        if len(self.senha) < 12:
            raise ValueError("SNMP_AUTH_PASSWORD precisa ter 12 caracteres ou mais")


# ---------------- chaves (RFC 3414, A.2) ----------------
@lru_cache(maxsize=32)
def chave_mestra(senha: str, protocolo: str) -> bytes:
    """Ku: o hash de 1 MiB formado pela senha repetida."""
    s = senha.encode()
    if not s:
        raise ValueError("senha vazia")
    return PROTOCOLOS[protocolo][0]((s * (1048576 // len(s) + 1))[:1048576]).digest()


def localizar(ku: bytes, engine_id: bytes, protocolo: str) -> bytes:
    """Kul: a chave vale só para aquele engineID; vazar a de um equipamento não abre os outros."""
    return PROTOCOLOS[protocolo][0](ku + engine_id + ku).digest()


def chave_local(usuario: UsuarioV3, engine_id: bytes) -> bytes:
    return localizar(chave_mestra(usuario.senha, usuario.protocolo), engine_id, usuario.protocolo)


def _assinar(chave: bytes, mensagem: bytes, protocolo: str) -> bytes:
    hashf, n = PROTOCOLOS[protocolo]
    return hmac.new(chave, mensagem, hashf).digest()[:n]


# ---------------- codificação ----------------
def montar_pdu(tipo: int, request_id: int, varbinds: bytes) -> bytes:
    return tlv(tipo, codificar_inteiro(request_id) + codificar_inteiro(0) + codificar_inteiro(0)
               + tlv(SEQUENCIA, varbinds))


def pdu_get(request_id: int, oids: list[str]) -> bytes:
    return montar_pdu(GET_REQUEST, request_id,
                      b"".join(tlv(SEQUENCIA, codificar_oid(o) + tlv(NULO, b"")) for o in oids))


def montar_v3(msg_id: int, flags: int, engine_id: bytes, boots: int, tempo: int, usuario: str | bytes,
              pdu: bytes, chave: bytes | None = None, protocolo: str = "SHA",
              contexto: bytes | None = None) -> bytes:
    """Mensagem SNMPv3 completa. Com FLAG_AUTH, assina com a chave localizada."""
    nome = usuario if isinstance(usuario, bytes) else usuario.encode()

    def montar(auth: bytes) -> bytes:
        cabecalho = tlv(SEQUENCIA, codificar_inteiro(msg_id) + codificar_inteiro(MAX_TAMANHO)
                        + tlv(OCTETS, bytes([flags])) + codificar_inteiro(MODELO_USM))
        usm = tlv(SEQUENCIA, tlv(OCTETS, engine_id) + codificar_inteiro(boots) + codificar_inteiro(tempo)
                  + tlv(OCTETS, nome) + tlv(OCTETS, auth) + tlv(OCTETS, b""))
        escopo = tlv(SEQUENCIA, tlv(OCTETS, engine_id if contexto is None else contexto)
                     + tlv(OCTETS, b"") + pdu)
        return tlv(SEQUENCIA, codificar_inteiro(snmp.VERSAO_V3) + cabecalho + tlv(OCTETS, usm) + escopo)

    if not flags & FLAG_AUTH:
        return montar(b"")
    n = PROTOCOLOS[protocolo][1]
    # a assinatura cobre a mensagem inteira com o campo de autenticação zerado
    return montar(_assinar(chave, montar(b"\x00" * n), protocolo))


# ---------------- decodificação ----------------
def _tlv(d: bytes, pos: int, limite: int) -> tuple[int, int, int]:
    """Como snmp.ler_tlv, mas devolve posições absolutas e respeita o limite do elemento pai."""
    if pos + 2 > limite:
        raise SnmpError("mensagem truncada")
    tag, tam = d[pos], d[pos + 1]
    pos += 2
    if tam & 0x80:
        n = tam & 0x7F
        if n == 0 or n > 4 or pos + n > limite:
            raise SnmpError("tamanho BER inválido")
        tam = int.from_bytes(d[pos:pos + n], "big")
        pos += n
    if pos + tam > limite:
        raise SnmpError("tamanho maior que a mensagem")
    return tag, pos, pos + tam


def _int(d: bytes, pos: int, limite: int, minimo: int = 0, maximo: int = MAX_INT31) -> tuple[int, int]:
    t, a, b = _tlv(d, pos, limite)
    if t != INTEGER:
        raise SnmpError("inteiro esperado")
    v = snmp._inteiro(d[a:b])
    if not minimo <= v <= maximo:
        raise SnmpError("inteiro fora da faixa")
    return v, b


def _octetos(d: bytes, pos: int, limite: int, maximo: int = 1024) -> tuple[bytes, int, int, int]:
    t, a, b = _tlv(d, pos, limite)
    if t != OCTETS or b - a > maximo:
        raise SnmpError("OCTET STRING esperado")
    return d[a:b], a, b, b


def decodificar_v3(d: bytes) -> dict:
    """Decodifica uma mensagem SNMPv3 sem criptografia. Guarda onde está a assinatura
    (auth_pos) para conferi-la sobre os bytes recebidos, e não sobre uma recodificação."""
    t, ini, fim = _tlv(d, 0, len(d))
    if t != SEQUENCIA or fim != len(d):
        raise SnmpError("mensagem inválida")
    versao, p = _int(d, ini, fim)
    if versao != snmp.VERSAO_V3:
        raise SnmpError("não é SNMPv3")
    t, a, b = _tlv(d, p, fim)
    if t != SEQUENCIA:
        raise SnmpError("cabeçalho inválido")
    msg_id, q = _int(d, a, b)
    _, q = _int(d, q, b, 484)                       # msgMaxSize
    flags_b, _, _, q = _octetos(d, q, b, 1)
    modelo, q = _int(d, q, b)
    if len(flags_b) != 1 or q != b or modelo != MODELO_USM:
        raise SnmpError("cabeçalho inválido")
    flags, p = flags_b[0], b
    t, a, b = _tlv(d, p, fim)                       # msgSecurityParameters (OCTET STRING com a USM)
    if t != OCTETS:
        raise SnmpError("parâmetros de segurança ausentes")
    t, ua, ub = _tlv(d, a, b)
    if t != SEQUENCIA or ub != b:
        raise SnmpError("parâmetros de segurança inválidos")
    engine_id, _, _, q = _octetos(d, ua, ub, 32)
    boots, q = _int(d, q, ub)
    tempo, q = _int(d, q, ub)
    usuario, _, _, q = _octetos(d, q, ub, 32)
    auth, auth_ini, auth_fim, q = _octetos(d, q, ub, 64)
    _, _, _, q = _octetos(d, q, ub, 64)             # msgPrivacyParameters
    if q != ub:
        raise SnmpError("parâmetros de segurança com bytes sobrando")
    p = b
    if flags & FLAG_PRIV:
        raise SnmpError("mensagem criptografada (authPriv) não suportada")
    t, a, b = _tlv(d, p, fim)                       # ScopedPDU
    if t != SEQUENCIA or b != fim:
        raise SnmpError("ScopedPDU inválido")
    contexto, _, _, q = _octetos(d, a, b, 32)
    _, _, _, q = _octetos(d, q, b, 32)              # contextName
    tipo, pa, pb = _tlv(d, q, b)
    if pb != b or tipo not in (GET_REQUEST, GET_RESPONSE, REPORT):
        raise SnmpError("PDU não suportado")
    return {"msg_id": msg_id, "flags": flags, "engine_id": engine_id, "boots": boots, "tempo": tempo,
            "usuario": usuario, "auth": auth, "auth_pos": (auth_ini, auth_fim), "contexto": contexto,
            "tipo_pdu": tipo, **snmp.ler_pdu(d[pa:pb])}


def assinatura_confere(d: bytes, msg: dict, chave: bytes, protocolo: str) -> bool:
    a, b = msg["auth_pos"]
    n = PROTOCOLOS[protocolo][1]
    if b - a != n:
        return False
    zerada = d[:a] + b"\x00" * n + d[b:]
    return hmac.compare_digest(_assinar(chave, zerada, protocolo), msg["auth"])


# ---------------- cliente ----------------
@dataclass
class Motor:
    """O que se sabe do motor SNMP (engine) de um equipamento: id, reinícios e relógio."""
    engine_id: bytes
    boots: int
    tempo: int
    visto: float     # time.monotonic() de quando `tempo` foi lido

    def tempo_agora(self) -> int:
        return min(MAX_INT31, self.tempo + int(time.monotonic() - self.visto))


_motores: dict[tuple[str, int], Motor] = {}
_trava = threading.Lock()


class _Redescobrir(SnmpError):
    def __init__(self, motor: Motor | None = None):
        super().__init__("motor do agente mudou")
        self.motor = motor


def _novo_id() -> int:
    return int.from_bytes(os.urandom(4), "big") & 0x7FFFFFFF


def _motivo(msg: dict) -> str:
    oid = msg["varbinds"][0][0] if msg["varbinds"] else ""
    return ERROS_REPORT.get(oid, f"report {oid or 'vazio'}")


def descobrir(ip: str, porta: int, timeout: float, tentativas: int = 1) -> Motor:
    """Pergunta ao agente o engineID e o relógio (RFC 3414, 4): pedido sem usuário e sem assinatura."""
    msg_id = _novo_id()
    pedido = montar_v3(msg_id, FLAG_REPORTAVEL, b"", 0, 0, "", pdu_get(_novo_id(), []))

    def aceitar(dados: bytes):
        try:
            m = decodificar_v3(dados)
        except SnmpError:
            return None
        if m["msg_id"] != msg_id or m["tipo_pdu"] != REPORT or not 5 <= len(m["engine_id"]) <= 32:
            return None
        return Motor(m["engine_id"], m["boots"], m["tempo"], time.monotonic())

    motor, _ = snmp.trocar(ip, porta, pedido, timeout, aceitar, tentativas)
    return motor


def _get_assinado(ip, porta, oids, usuario: UsuarioV3, motor: Motor, chave: bytes, timeout, tentativas):
    msg_id, req_id = _novo_id(), _novo_id()
    pedido = montar_v3(msg_id, FLAG_AUTH | FLAG_REPORTAVEL, motor.engine_id, motor.boots,
                       motor.tempo_agora(), usuario.nome, pdu_get(req_id, oids), chave, usuario.protocolo)
    nome = usuario.nome.encode()

    def aceitar(dados: bytes):
        try:
            m = decodificar_v3(dados)
        except SnmpError:
            return None
        if m["msg_id"] != msg_id:
            return None
        assinada = bool(m["flags"] & FLAG_AUTH) and m["engine_id"] == motor.engine_id \
            and assinatura_confere(dados, m, chave, usuario.protocolo)
        if m["tipo_pdu"] == REPORT:
            oid = m["varbinds"][0][0] if m["varbinds"] else ""
            if oid == FORA_DA_JANELA and assinada:
                # o agente reiniciou ou o relógio andou: ele mandou os valores atuais, assinados
                raise _Redescobrir(Motor(m["engine_id"], m["boots"], m["tempo"], time.monotonic()))
            if oid == ENGINE_DESCONHECIDO:
                raise _Redescobrir()
            raise SnmpError(f"SNMPv3 recusado por {ip}: {_motivo(m)}")
        if m["tipo_pdu"] != GET_RESPONSE or m["request_id"] != req_id:
            return None
        if not assinada or m["usuario"] != nome:
            return None                              # resposta sem assinatura válida: descartada
        # repetição de uma resposta antiga (RFC 3414, 3.2, passo 7b)
        if m["boots"] < motor.boots or (m["boots"] == motor.boots and m["tempo"] < motor.tempo_agora() - JANELA):
            return None
        with _trava:
            _motores[(ip, porta)] = Motor(m["engine_id"], m["boots"], m["tempo"], time.monotonic())
        if m["erro"] != 0:
            raise SnmpError(f"o agente devolveu erro {m['erro']}")
        return dict(m["varbinds"])

    return snmp.trocar(ip, porta, pedido, timeout, aceitar, tentativas)


def get(ip: str, oids: list[str], usuario: UsuarioV3, porta: int = 161,
        timeout: float = 1.0, tentativas: int = 1) -> tuple[dict, float]:
    """GET autenticado. Devolve ({oid: valor ou None}, tempo de resposta em ms do GET assinado)."""
    if not isinstance(usuario, UsuarioV3):
        raise SnmpError("credencial SNMPv3 inválida")
    with _trava:
        motor = _motores.get((ip, porta))
    for _ in range(2):
        if motor is None:
            motor = descobrir(ip, porta, timeout, tentativas)
            with _trava:
                _motores[(ip, porta)] = motor
        try:
            return _get_assinado(ip, porta, oids, usuario, motor, chave_local(usuario, motor.engine_id),
                                 timeout, tentativas)
        except _Redescobrir as e:
            motor = e.motor
            with _trava:
                if motor is None:
                    _motores.pop((ip, porta), None)
                else:
                    _motores[(ip, porta)] = motor
    raise SnmpError(f"SNMPv3: {ip} continua recusando a janela de tempo ou o engineID")
