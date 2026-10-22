import argparse
import getpass
import re

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .auth import audit
from .correlation import fail
from .db import engine
from .incidents import codigo, historico, listar, sync_incidents
from .repository import load_rede, restore_all, save_status
from .security import hash_password


def imprimir_lista() -> None:
    linhas = listar(engine)
    if not linhas:
        print("Nenhum incidente registrado.")
        return
    for r in linhas:
        print(f"{codigo(r.id)} | {r.status:<11} | {r.root:<8} | {r.priority:<7} | "
              f"{r.clients} clientes | {r.suppressed_count} suprimidos")


def criar_usuario(args) -> None:
    if not re.fullmatch(r"[a-z0-9._-]{3,30}", args.username):
        raise SystemExit("Usuário inválido: use 3 a 30 caracteres entre a-z, 0-9, ponto, _ e -")
    senha = getpass.getpass("Senha (mínimo 12 caracteres): ")
    if len(senha) < 12:
        raise SystemExit("Senha curta demais.")
    if senha != getpass.getpass("Repita a senha: "):
        raise SystemExit("As senhas não conferem.")
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (username, name, password_hash, role) "
                     "VALUES (:u, :n, :h, :r)"),
                {"u": args.username, "n": args.nome, "h": hash_password(senha), "r": args.perfil})
            audit("usuario_criado", "cli", args.username, args.perfil, conn=conn)
    except IntegrityError:
        raise SystemExit("Esse usuário já existe.")
    print(f"Usuário '{args.username}' criado com perfil {args.perfil}.")


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m app.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("queda", help="simula a queda de um equipamento")
    q.add_argument("equipamento")
    sub.add_parser("restaurar", help="volta todos os equipamentos para 'up'")
    sub.add_parser("incidentes", help="atualiza e lista os incidentes")
    h = sub.add_parser("historico", help="mostra a linha do tempo de um incidente")
    h.add_argument("numero", type=int)
    c = sub.add_parser("criar-usuario", help="cria um usuário (a senha é pedida no terminal)")
    c.add_argument("username")
    c.add_argument("--nome", required=True)
    c.add_argument("--perfil", required=True, choices=["noc", "tecnico", "gestor"])
    args = ap.parse_args()

    if args.cmd == "criar-usuario":
        criar_usuario(args)
        return

    if args.cmd == "historico":
        for e in historico(engine, args.numero):
            print(f"{e.at:%H:%M:%S} [{e.author}] {e.description}")
        return

    if args.cmd == "restaurar":
        restore_all(engine)
    elif args.cmd == "queda":
        rede = load_rede(engine)
        if args.equipamento not in rede:
            raise SystemExit(f"'{args.equipamento}' não existe. Opções: "
                             + ", ".join(sorted(rede)))
        fail(rede, args.equipamento)
        save_status(engine, rede)

    for linha in sync_incidents(engine):
        print("•", linha)
    imprimir_lista()


if __name__ == "__main__":
    main()