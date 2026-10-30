"""Verificação em duas etapas por TOTP (RFC 6238, sobre o HOTP da RFC 4226).

O código de 6 dígitos que apps como Google Authenticator, Microsoft Authenticator e Authy
mostram: HMAC-SHA1 de um segredo compartilhado com o número de intervalos de 30 s desde
1970. Só a biblioteca padrão do Python.
"""
import base64
import hashlib
import hmac
import io
import secrets
import struct
import time
from urllib.parse import quote, urlencode

PASSO = 30          # segundos por código
DIGITOS = 6
JANELA = 1          # aceita o código do intervalo anterior e do seguinte (relógio do celular adiantado ou atrasado)
EMISSOR = "ProvNOC"
N_RECUPERACAO = 8


def gerar_segredo() -> str:
    """160 bits aleatórios em base32 (o tamanho recomendado pela RFC 4226), sem o '=' final."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _chave(segredo: str) -> bytes:
    s = segredo.replace(" ", "").upper()
    return base64.b32decode(s + "=" * (-len(s) % 8))


def hotp(chave: bytes, contador: int, digitos: int = DIGITOS, algoritmo=hashlib.sha1) -> str:
    mac = hmac.new(chave, struct.pack(">Q", contador), algoritmo).digest()
    deslocamento = mac[-1] & 0x0F
    numero = struct.unpack(">I", mac[deslocamento:deslocamento + 4])[0] & 0x7FFFFFFF
    return str(numero % 10 ** digitos).zfill(digitos)


def passo_atual(agora: float | None = None) -> int:
    return int((time.time() if agora is None else agora) // PASSO)


def codigo(segredo: str, agora: float | None = None) -> str:
    return hotp(_chave(segredo), passo_atual(agora))


def verificar(segredo: str, recebido: str, ultimo_passo: int | None = None,
              agora: float | None = None) -> int | None:
    """Devolve o passo do código aceito, ou None. Um código já usado (passo <= ultimo_passo)
    é recusado: quem viu o código na tela de alguém não consegue reaproveitá-lo."""
    recebido = recebido.replace(" ", "")
    if len(recebido) != DIGITOS or not recebido.isdigit():
        return None
    chave = _chave(segredo)
    atual = passo_atual(agora)
    for p in range(atual - JANELA, atual + JANELA + 1):
        if ultimo_passo is not None and p <= ultimo_passo:
            continue
        if hmac.compare_digest(hotp(chave, p), recebido):
            return p
    return None


def uri(segredo: str, usuario: str) -> str:
    """Endereço otpauth:// que os apps de autenticação entendem (no celular, abre o app)."""
    rotulo = quote(f"{EMISSOR}:{usuario}")
    return f"otpauth://totp/{rotulo}?" + urlencode(
        {"secret": segredo, "issuer": EMISSOR, "algorithm": "SHA1", "digits": DIGITOS, "period": PASSO})


def qr_svg(endereco: str) -> str | None:
    """QR code do otpauth:// em SVG, como data: URI (a página aceita imagens data:).
    Usa o pacote qrcode (Python puro); sem ele, devolve None e a tela mostra só a chave."""
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return None
    img = qrcode.make(endereco, image_factory=qrcode.image.svg.SvgPathImage, border=2,
                      error_correction=qrcode.constants.ERROR_CORRECT_M)
    buf = io.BytesIO()
    img.save(buf)
    return "data:image/svg+xml;base64," + base64.b64encode(buf.getvalue()).decode()


# ---------- códigos de recuperação (uso único, para quem perdeu o celular) ----------
_ALFABETO = "abcdefghjkmnpqrstuvwxyz23456789"   # sem 0/o, 1/l/i: fáceis de ler e digitar


def normalizar_recuperacao(c: str) -> str:
    return "".join(ch for ch in c.lower() if ch.isalnum())


def hash_recuperacao(c: str) -> str:
    return hashlib.sha256(normalizar_recuperacao(c).encode()).hexdigest()


def gerar_recuperacao() -> list[str]:
    """8 códigos no formato abcd-efgh. O banco guarda só o hash de cada um."""
    def um() -> str:
        s = "".join(secrets.choice(_ALFABETO) for _ in range(8))
        return s[:4] + "-" + s[4:]
    return [um() for _ in range(N_RECUPERACAO)]
