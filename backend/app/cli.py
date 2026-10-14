import argparse

from .correlation import fail
from .db import engine
from .incidents import codigo, historico, listar, sync_incidents
from .repository import load_rede, restore_all, save_status


def imprimir_lista() -> None:
    linhas = listar(engine)
    if not linhas:
        print("Nenhum incidente registrado.")
        return
    for r in linhas:
        print(f"{codigo(r.id)} | {r.status:<11} | {r.root:<8} | {r.priority:<7} | "
              f"{r.clients} clientes | {r.suppressed_count} suprimidos")


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m app.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("queda", help="simula a queda de um equipamento")
    q.add_argument("equipamento")
    sub.add_parser("restaurar", help="volta todos os equipamentos para 'up'")
    sub.add_parser("incidentes", help="atualiza e lista os incidentes")
    h = sub.add_parser("historico", help="mostra a linha do tempo de um incidente")
    h.add_argument("numero", type=int)
    args = ap.parse_args()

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