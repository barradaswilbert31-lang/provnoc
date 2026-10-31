"""Manda comandos ao console serial de um CHR já logado e mostra a saída."""
import re
import socket
import sys
import time

ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]|\x1b[=>]")
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])), 10)
s.settimeout(1)


def ate_prompt(limite=60):
    buf, fim = b"", time.time() + limite
    while time.time() < fim:
        try:
            buf += ANSI.sub(b"", s.recv(65536))
        except socket.timeout:
            pass
        if buf.rstrip().endswith(b"] >"):
            return buf.decode(errors="replace")
    return buf.decode(errors="replace")


s.sendall(b"\r")
ate_prompt(20)
for cmd in sys.argv[2:]:
    s.sendall(cmd.encode() + b"\r")
    print(ate_prompt()[-1500:])
