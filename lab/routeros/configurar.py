"""Configura um CHR pelo console serial (TCP): login, senha, identidade, IP, LLDP e SNMP."""
import re
import socket
import sys
import time

PORTA, NOME, IP = int(sys.argv[1]), sys.argv[2], sys.argv[3]
SENHA = "provnoc-chr-lab"
ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]|\x1b[=>]")

s = socket.create_connection(("127.0.0.1", PORTA), 10)
s.settimeout(1)
buf = b""


def ler():
    global buf
    try:
        d = s.recv(65536)
        if d:
            buf += ANSI.sub(b"", d)
    except socket.timeout:
        pass


def esperar(*textos, limite=600, cutucar=None):
    global buf
    fim = time.time() + limite
    ultimo = 0
    while time.time() < fim:
        ler()
        for t in textos:
            if t.encode() in buf:
                antes = buf
                buf = b""
                return t, antes
        if cutucar and time.time() - ultimo > 5:
            s.sendall(cutucar)
            ultimo = time.time()
    raise TimeoutError(f"não apareceu {textos}; fim do console: {buf[-300:]!r}")


def enviar(linha, esperar_prompt=True):
    s.sendall(linha.encode() + b"\r")
    if esperar_prompt:
        esperar("] >", limite=60)


inicio = time.time()
pronto, _ = esperar("Login:", "] >", limite=900, cutucar=b"\r")
print(f"{NOME}: console pronto em {time.time() - inicio:.0f} s")
if pronto == "Login:":
    s.sendall(b"admin\r")
    esperar("Password:", limite=30)
    s.sendall(b"\r")
while pronto == "Login:":
    t, _ = esperar("software license", "new password>", "] >", limite=120)
    if t == "software license":
        s.sendall(b"n\r")
    elif t == "new password>":
        s.sendall(SENHA.encode() + b"\r")
        esperar("repeat new password>", limite=30)
        s.sendall(SENHA.encode() + b"\r")
    else:
        break
comandos = [
    # a WebFig não aceita o admin com senha em branco: senha de laboratório
    f"/user set admin password={SENHA}",
    f"/system identity set name={NOME}",
    f"/ip address add address={IP}/30 interface=ether2",
    "/ip neighbor discovery-settings set discover-interface-list=all protocol=cdp,lldp,mndp",
    "/snmp set enabled=yes",
    "/snmp community set [find default=yes] disabled=yes",
    "/snmp community add name=comunidade-do-chr-123 addresses=0.0.0.0/0",
    "/snmp community add name=provnocv3 addresses=0.0.0.0/0 security=private authentication-protocol=SHA1 "
    "encryption-protocol=AES authentication-password=senha-auth-chr-123 encryption-password=senha-aes-chr-123",
]
for c in comandos:
    enviar(c)
enviar("/system resource print")
s.sendall(b"/snmp community print\r")
_, saida = esperar("] >", limite=30)
print(f"{NOME}: configurado")
print(saida.decode(errors="replace")[-600:])
