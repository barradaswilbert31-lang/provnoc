"""Manda um comando ao console de um roteador do laboratório e mostra a resposta.

Uso (na raiz do repositório):
    python lab/altamira/comando.py BORDA-01 "interface disable ether2"
    python lab/altamira/comando.py BORDA-01 "interface enable ether2"
    python lab/altamira/comando.py POP-CENTRO "routing ospf neighbor print"
"""
import sys

from configurar import CONSOLES, Console, entrar, senha


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in CONSOLES:
        print(__doc__)
        return 1
    nome, cmd = sys.argv[1], sys.argv[2].strip()
    # o Git Bash troca um argumento que começa com "/" por um caminho do Windows: escreva o
    # comando sem a barra inicial, e ela é posta aqui
    if not cmd.startswith("/"):
        cmd = "/" + cmd
    s = senha()
    c = Console(CONSOLES[nome])
    c.segredos.append(s)
    entrar(c, nome, s)
    c.s.sendall(b"\x03")        # Ctrl+C: descarta o que tiver ficado digitado pela metade
    c.enviar("")
    saida = c.enviar(cmd)
    linhas = [ln for ln in saida.replace("\r", "").splitlines() if ln.strip() and "] >" not in ln]
    print("\n".join(linhas) or "(ok)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
