"""Configura os 3 roteadores pelo console serial, com os mesmos .rsc do guia do GNS3.

Uso (na raiz do repositório, com o contêiner provnoc-altamira ligado):
    python lab/altamira/configurar.py            # os três
    python lab/altamira/configurar.py BORDA-01   # só um

A senha do admin vem de lab/altamira/.env (ALTAMIRA_SENHA). No primeiro boot o RouterOS pede
a senha nova e o script a define; nos boots seguintes ele entra com ela. Um roteador que já
tem o nome certo não é reconfigurado (use --forcar para aplicar de novo).
"""
import re
import socket
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RSC = AQUI.parent / "gns3" / "rsc"
CONSOLES = {"BORDA-01": 5101, "POP-CENTRO": 5102, "POP-BRASILIA": 5103}
ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]|\x1b[=>]")
PROMPT = re.compile(rb"\[admin@[^\]]+\] [^\r\n]*> ?$")
VERBOS = {"add", "set", "remove", "print", "enable", "disable", "export", "import"}
ERROS = ("failure:", "syntax error", "bad command", "expected end of command", "expected command name", "input does not match",
         "no such item", "invalid value")


def senha() -> str:
    env = AQUI / ".env"
    if env.exists():
        for linha in env.read_text(encoding="utf-8").splitlines():
            if linha.startswith("ALTAMIRA_SENHA="):
                v = linha.split("=", 1)[1].strip()
                if v and v != "troque-esta-senha":
                    return v
    raise SystemExit("Crie lab/altamira/.env (copie o .env.example) com ALTAMIRA_SENHA=<uma senha sua>")


def comandos(arquivo: Path) -> list[str]:
    """Linhas do .rsc como comandos completos: 'add ...' depois de '/ip address' vira '/ip address add ...'."""
    menu, saida = "", []
    for linha in arquivo.read_text(encoding="ascii").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        if linha.startswith("/"):
            partes = linha.split()
            if "=" not in linha and "[" not in linha and not VERBOS & set(partes):
                menu = linha
                continue
            saida.append(linha)
        else:
            saida.append(f"{menu} {linha}")
    return saida


class Console:
    def __init__(self, porta: int):
        self.s = socket.create_connection(("127.0.0.1", porta), 10)
        self.s.settimeout(1)
        self.buf = b""
        self.segredos: list[str] = []

    def _ler(self):
        try:
            d = self.s.recv(65536)
            if d:
                self.buf += ANSI.sub(b"", d)
        except socket.timeout:
            pass

    def esperar(self, *textos, limite=60, cutucar=None) -> tuple[str, bytes]:
        fim, ultimo = time.time() + limite, 0.0
        while time.time() < fim:
            self._ler()
            for t in textos:
                achou = PROMPT.search(self.buf.rstrip(b" ") + b" ") if t == "PROMPT" else (t.encode() in self.buf)
                if achou:
                    antes, self.buf = self.buf, b""
                    return t, antes
            if cutucar and time.time() - ultimo > 5:
                self.s.sendall(cutucar)
                ultimo = time.time()
        fim_console = self.buf[-300:].decode(errors="replace")
        for segredo in self.segredos:
            fim_console = fim_console.replace(segredo, "***")
        raise TimeoutError(f"não apareceu {textos}; fim do console: {fim_console!r}")

    def enviar(self, linha: str, limite: float = 60) -> str:
        """Manda a linha e devolve a resposta: espera o console terminar no prompt e ficar quieto
        (o RouterOS redesenha o prompt várias vezes enquanto ecoa o comando)."""
        self.buf = b""
        self.s.sendall(linha.encode() + b"\r")
        fim, quieto_desde, tamanho = time.time() + limite, time.time(), 0
        while time.time() < fim:
            self._ler()
            if len(self.buf) != tamanho:
                tamanho, quieto_desde = len(self.buf), time.time()
            elif time.time() - quieto_desde > 1.0 and b"\n" in self.buf \
                    and PROMPT.search(self.buf.rstrip(b" ") + b" "):
                saida, self.buf = self.buf, b""
                return saida.decode(errors="replace")
        raise TimeoutError(f"sem resposta para {linha!r}")


def entrar(c: Console, nome: str, senha_: str) -> None:
    inicio = time.time()
    estado, _ = c.esperar("Login:", "PROMPT", limite=900, cutucar=b"\r")
    print(f"{nome}: console pronto em {time.time() - inicio:.0f} s")
    if estado == "PROMPT":
        return
    c.s.sendall(b"admin\r")
    c.esperar("Password:", limite=30)
    c.s.sendall(b"\r")                      # primeiro boot: senha em branco
    while True:
        t, _ = c.esperar("software license", "repeat new password>", "new password>", "Login failed", "PROMPT",
                         limite=120)
        if t == "software license":
            c.s.sendall(b"n\r")
        elif t in ("new password>", "repeat new password>"):
            c.s.sendall(senha_.encode() + b"\r")
        elif t == "Login failed":             # já tem senha: entra com a do .env
            c.esperar("Login:", limite=30)
            c.s.sendall(b"admin\r")
            c.esperar("Password:", limite=30)
            c.s.sendall(senha_.encode() + b"\r")
        else:
            return


def configurar(nome: str, senha_: str, forcar: bool) -> bool:
    c = Console(CONSOLES[nome])
    c.segredos.append(senha_)
    entrar(c, nome, senha_)
    c.enviar("")
    if not forcar and f"name: {nome}" in c.enviar("/system identity print"):
        print(f"{nome}: já configurado (use --forcar para aplicar de novo)")
        return True
    ok = True
    for cmd in comandos(RSC / f"{nome}.rsc"):
        saida = c.enviar(cmd)
        erro = next((e for e in ERROS if e in saida.lower()), None)
        if erro and not ("already" in saida.lower() and forcar):
            print(f"{nome}: ERRO em {cmd!r}: {saida.strip().splitlines()[-2:] if saida.strip() else erro}")
            ok = False
    print(f"{nome}: {'configurado' if ok else 'configurado COM ERROS'}")
    return ok


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    forcar = "--forcar" in sys.argv
    nomes = args or list(CONSOLES)
    s = senha()
    return 0 if all([configurar(n, s, forcar) for n in nomes]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
