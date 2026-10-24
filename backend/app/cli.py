import argparse
import getpass
import re
import time

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .auth import audit
from .collector import collect_cycle
from .config import settings
from .correlation import fail
from .cycle import DOWN_AFTER, inject_fault, repair_fault, run_cycle
from .db import engine
from .incidents import codigo, historico, listar, metricas, sync_incidents
from .lab import derrubar, desfazer, preparar, religar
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


def comando_lab(args) -> None:
    if not settings.enable_simulation:
        raise SystemExit("O laboratório só funciona com ENABLE_SIMULATION=true no .env")
    try:
        if args.acao == "preparar":
            n = preparar(engine)
        elif args.acao == "desfazer":
            n = desfazer(engine)
        else:
            if not args.equipamento:
                raise SystemExit(f"Informe o equipamento. Exemplo: lab {args.acao} OLT-02")
            n = (derrubar if args.acao == "derrubar" else religar)(engine, args.equipamento)
    except ValueError as e:
        raise SystemExit(str(e))
    print(f"{n} endereço(s) atualizado(s).")


def comando_coletar(args) -> None:
    total = max(1, min(args.n, 1000))
    intervalo = max(1, args.intervalo)
    try:
        for i in range(total):
            print(f"-- coleta {i + 1}")
            for linha in collect_cycle(engine):
                print("•", linha)
            if i < total - 1:
                time.sleep(intervalo)
    except KeyboardInterrupt:
        print("\nColeta interrompida.")
    except RuntimeError as e:
        raise SystemExit(str(e))
    imprimir_lista()


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m app.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("queda", help="queda instantânea, sem histerese")
    q.add_argument("equipamento")
    f = sub.add_parser("falha", help=f"injeta uma falha simulada (detectada após {DOWN_AFTER} ciclos)")
    f.add_argument("equipamento")
    rp = sub.add_parser("reparar", help="o equipamento e os dependentes voltam a responder")
    rp.add_argument("equipamento")
    cc = sub.add_parser("ciclo", help="avança ciclos de coleta simulados")
    cc.add_argument("-n", type=int, default=1, help="quantidade de ciclos (1 a 50)")
    co = sub.add_parser("coletar", help="coleta por ICMP (ping) e avança o ciclo")
    co.add_argument("-n", type=int, default=1, help="quantidade de coletas (1 a 1000)")
    co.add_argument("-i", "--intervalo", type=int, default=30, help="segundos entre coletas")
    lb = sub.add_parser("lab", help="laboratório de ICMP: usa endereços 127.0.0.x e 192.0.2.x")
    lb.add_argument("acao", choices=["preparar", "derrubar", "religar", "desfazer"])
    lb.add_argument("equipamento", nargs="?")
    sub.add_parser("restaurar", help="volta tudo ao normal e apaga falhas, contadores e histórico")
    sub.add_parser("incidentes", help="atualiza e lista os incidentes")
    h = sub.add_parser("historico", help="mostra a linha do tempo de um incidente")
    h.add_argument("numero", type=int)
    sub.add_parser("metricas", help="compara alertas brutos com incidentes")
    c = sub.add_parser("criar-usuario", help="cria um usuário (a senha é pedida no terminal)")
    c.add_argument("username")
    c.add_argument("--nome", required=True)
    c.add_argument("--perfil", required=True, choices=["noc", "tecnico", "gestor"])
    args = ap.parse_args()

    if args.cmd == "criar-usuario":
        criar_usuario(args)
        return

    if args.cmd == "metricas":
        m = metricas(engine)
        print(f"Alertas (mudanças para fora do ar): {m['alertas_brutos']}")
        print(f"  em incidentes: {m['alertas_em_incidentes']} "
              f"({m['alertas_suprimidos']} suprimidos) · sem incidente: {m['alertas_sem_incidente']}")
        print(f"Incidentes: {m['incidentes']} · redução de {m['reducao_percentual']}%")
        for p in m["por_incidente"]:
            print(f"  {p['code']}: {p['alertas']} alertas, {p['suprimidos']} suprimidos")
        return

    if args.cmd == "historico":
        for e in historico(engine, args.numero):
            print(f"{e.at:%H:%M:%S} [{e.author}] {e.description}")
        return

    if args.cmd == "lab":
        comando_lab(args)
        return

    if args.cmd == "coletar":
        comando_coletar(args)
        return

    if args.cmd in ("falha", "reparar"):
        acao = inject_fault if args.cmd == "falha" else repair_fault
        try:
            n = acao(engine, args.equipamento)
        except KeyError:
            raise SystemExit(f"'{args.equipamento}' não existe.")
        verbo = "deixaram de responder" if args.cmd == "falha" else "voltaram a responder"
        print(f"{n} equipamento(s) {verbo}. Avance os ciclos com: python -m app.cli ciclo -n 3")
        return

    if args.cmd == "ciclo":
        for i in range(max(1, min(args.n, 50))):
            print(f"-- ciclo {i + 1}")
            for linha in run_cycle(engine):
                print("•", linha)
        imprimir_lista()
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