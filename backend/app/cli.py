import argparse

from .correlation import correlate, fail
from .db import engine
from .repository import load_rede, restore_all, save_status


def mostrar(rede) -> None:
    incidentes = correlate(rede)
    if not incidentes:
        print("Nenhum incidente aberto.")
        return
    for i in incidentes:
        print(f"Incidente: causa raiz {i.root} | prioridade {i.priority} | "
              f"{i.clients} clientes | {len(i.suppressed)} suprimidos")
        if i.suppressed:
            print("  suprimidos:", ", ".join(sorted(i.suppressed)))


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m app.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("queda", help="simula a queda de um equipamento")
    q.add_argument("equipamento")
    sub.add_parser("estado", help="mostra os incidentes atuais")
    sub.add_parser("restaurar", help="volta todos os equipamentos para 'up'")
    args = ap.parse_args()

    if args.cmd == "restaurar":
        restore_all(engine)
        print("Todos os equipamentos voltaram a 'up'.")
        return

    rede = load_rede(engine)
    if args.cmd == "queda":
        if args.equipamento not in rede:
            raise SystemExit(f"'{args.equipamento}' não existe. Opções: "
                             + ", ".join(sorted(rede)))
        fail(rede, args.equipamento)
        save_status(engine, rede)
    mostrar(rede)


if __name__ == "__main__":
    main()