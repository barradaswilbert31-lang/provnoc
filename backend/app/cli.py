import argparse
import getpass
import re
import time
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .auth import audit
from .collector import collect_cycle, snmp_padrao
from .config import settings
from .correlation import fail
from .cycle import DOWN_AFTER, inject_fault, repair_fault, run_cycle
from .db import engine
from .incidents import codigo, historico, listar, metricas, sync_incidents
from .lab import derrubar, desfazer, preparar, religar
from . import provedores
from .repository import load_rede, restore_all, save_status
from .security import hash_password
from .snmpsim import definir_interface

IF_STATUS = {1: "up", 2: "down", 3: "testing", 4: "unknown", 5: "dormant",
             6: "notPresent", 7: "lowerLayerDown"}
ACOES_LAB = ["preparar", "derrubar", "religar", "desfazer", "interface-cair", "interface-subir"]


def imprimir_lista() -> None:
    linhas = listar(engine)
    if not linhas:
        print("Nenhum incidente registrado.")
        return
    for r in linhas:
        print(f"{codigo(r.id)} | {r.status:<11} | {r.root:<8} | {r.priority:<7} | "
              f"{r.clients} clientes | {r.suppressed_count} suprimidos")


def comando_backup(args) -> None:
    from . import backup
    try:
        if args.cmd == "backup":
            info = backup.executar(engine, settings.backup_dir, settings.backup_keep,
                                   testar=not args.sem_teste, quem="cli")
            if info.get("pulado"):
                raise SystemExit("Outro backup está em andamento.")
            print(f"Backup gravado: {Path(settings.backup_dir) / info['arquivo']}")
            print(f"  {info['linhas']} linhas, {info['tamanho']} bytes, versão do banco {info['revisao']}")
            print("  restauração testada num banco temporário: ok" if info["restauracao"] else
                  "  restauração não testada (--sem-teste)")
            for nome in info["apagados"]:
                print(f"  apagado (além dos {settings.backup_keep} mais recentes): {nome}")
        elif args.cmd == "backup-verificar":
            m = backup.verificar(args.arquivo)
            print(f"Íntegro: criado em {m['criado_em']}, versão do banco {m['revisao']}")
            for t, i in m["tabelas"].items():
                print(f"  {t}: {i['linhas']} linhas")
        elif args.cmd == "backup-testar":
            c = backup.testar_restauracao(engine, args.arquivo)
            print(f"Restauração conferida (conteúdo idêntico, por SHA-256): {sum(c.values())} linhas em {len(c)} tabelas")
        elif args.cmd == "backup-restaurar":
            c = backup.restaurar(args.arquivo, args.destino)
            print(f"Restaurado e conferido: {sum(c.values())} linhas em {len(c)} tabelas.")
            print("Para usar este banco, aponte o DATABASE_URL do .env para ele e reinicie a API.")
    except backup.BackupErro as e:
        raise SystemExit(f"Erro: {e}")


def criar_usuario(args) -> None:
    if not re.fullmatch(r"[a-z0-9._-]{3,30}", args.username):
        raise SystemExit("Usuário inválido: use 3 a 30 caracteres entre a-z, 0-9, ponto, _ e -")
    senha = getpass.getpass("Senha (mínimo 12 caracteres): ")
    if len(senha) < 12:
        raise SystemExit("Senha curta demais.")
    if senha != getpass.getpass("Repita a senha: "):
        raise SystemExit("As senhas não conferem.")
    prov = _provedor(args.provedor)
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (provedor_id, username, name, password_hash, role) "
                     "VALUES (:p, :u, :n, :h, :r)"),
                {"p": prov.id, "u": args.username, "n": args.nome, "h": hash_password(senha), "r": args.perfil})
            audit("usuario_criado", "cli", args.username, args.perfil, conn=conn, provedor=prov.id)
    except IntegrityError:
        raise SystemExit("Esse usuário já existe.")
    print(f"Usuário '{args.username}' criado com perfil {args.perfil} no provedor {prov.nome}.")


def _provedor(slug: str | None):
    """O provedor pelo identificador; sem identificador, o da plataforma."""
    p = provedores.por_slug(engine, slug) if slug else provedores.obter(engine, provedores.principal(engine))
    if p is None:
        raise SystemExit(f"Provedor '{slug}' não existe. Veja a lista com: python -m app.cli provedores")
    return p


def comando_provedores(args) -> None:
    try:
        if args.cmd == "provedor-criar":
            pid = provedores.criar(engine, args.slug, args.nome)
            audit("provedor_criado", "cli", args.slug, args.nome, provedor=pid)
            print(f"Provedor '{args.nome}' criado ({args.slug}). Crie o primeiro gestor com:")
            print(f"  python -m app.cli criar-usuario <usuario> --nome \"<nome>\" --perfil gestor --provedor {args.slug}")
            return
        if args.cmd == "provedor-renomear":
            p = _provedor(args.slug)
            provedores.renomear(engine, p.id, args.nome)
            audit("provedor_renomeado", "cli", p.slug, f"{p.nome} -> {args.nome}", provedor=p.id)
            print(f"Provedor {p.slug} agora se chama {args.nome.strip()}.")
            return
        if args.cmd in ("provedor-desativar", "provedor-ativar"):
            p = _provedor(args.slug)
            ativo = args.cmd == "provedor-ativar"
            provedores.definir_ativo(engine, p.id, ativo)
            audit("provedor_ativado" if ativo else "provedor_desativado", "cli", p.slug, None, provedor=p.id)
            print(f"Provedor {p.nome} " + ("ativado." if ativo else
                  "desativado: os usuários e coletores dele deixam de entrar, e a coleta dele para."))
            return
    except provedores.ProvedorInvalido as e:
        raise SystemExit(str(e))
    for p in provedores.listar(engine):
        marca = " (plataforma)" if p["plataforma"] else ""
        estado = "" if p["ativo"] else " [desativado]"
        print(f"{p['slug']:<20} {p['nome']}{marca}{estado} · {p['equipamentos']} equipamentos, "
              f"{p['usuarios']} usuários, {p['coletores']} coletores")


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
            if args.acao in ("interface-cair", "interface-subir"):
                definir_interface(args.equipamento, 2 if args.acao == "interface-cair" else None)
                print(f"Interface de {args.equipamento}: "
                      + ("caída (ifOperStatus = 2)" if args.acao == "interface-cair" else "normal (1)")
                      + ". O agente simulado lê isso a cada consulta.")
                return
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


def comando_lldp(args) -> None:
    """Lê os vizinhos LLDP dos equipamentos do provedor da plataforma pelo SNMP do .env e guarda."""
    from . import lldp
    from .collector import alvos as alvos_do_provedor
    from .snmp import SnmpError
    from .topology_import import carregar_existentes
    if not settings.credencial_snmp:
        raise SystemExit("A leitura LLDP usa SNMP: defina SNMP_COMMUNITY ou SNMP_VERSION=3 no .env.")
    leituras, falhas = {}, []
    for a in alvos_do_provedor(engine):
        if not a["ip"]:
            continue
        try:
            leituras[a["name"]] = lldp.ler_vizinhos(a["ip"], settings.credencial_snmp, settings.snmp_port,
                                                    settings.snmp_timeout)
            print(f"{a['name']}: " + (", ".join(f"{v['porta_local']} -> {v['vizinho']}" for v in leituras[a["name"]])
                                      or "nenhum vizinho"))
        except SnmpError as e:
            falhas.append(f"{a['name']} ({e})")
    gravados, _ = lldp.gravar(engine, None, leituras, "local")
    print(f"\n{gravados} equipamento(s) lido(s)" + (f"; sem resposta: {', '.join(falhas)}" if falhas else ""))
    with engine.connect() as conn:
        existentes = carregar_existentes(conn)
    try:
        s = lldp.sugerir(lldp.carregar(engine, None)[0], existentes, args.raiz)
    except lldp.SugestaoInvalida as e:
        raise SystemExit(str(e))
    print(f"Sugestão a partir de {s['raiz']} (confira e importe pela tela Importar topologia, botão LLDP):")
    print(s["conteudo"])


def comando_snmp(args) -> None:
    if not settings.credencial_snmp:
        raise SystemExit("Defina SNMP_COMMUNITY (v2c) ou SNMP_VERSION=3 com SNMP_USER e "
                         "SNMP_AUTH_PASSWORD no .env.")
    with engine.connect() as conn:
        r = conn.execute(text("SELECT host(ip) AS ip, snmp_if_index AS idx FROM devices "
                              "WHERE provedor_id = :p AND name = :n"),
                         {"n": args.equipamento, "p": provedores.principal(conn)}).one_or_none()
    if r is None:
        raise SystemExit(f"'{args.equipamento}' não existe.")
    if not r.ip:
        raise SystemExit(f"'{args.equipamento}' não tem IP (equipamento passivo).")
    a = snmp_padrao(r.ip, r.idx)
    if a is None:
        raise SystemExit(f"Sem resposta SNMP de {r.ip}:{settings.snmp_port}. "
                         "Confira a comunidade, a porta e se o agente está ligado (python -m app.snmpsim).")
    print(f"{args.equipamento} ({r.ip}:{settings.snmp_port})")
    print(f"  tempo de resposta SNMP: {a['rtt_ms']} ms")
    if a["uptime_s"] is not None:
        d, resto = divmod(a["uptime_s"], 86400)
        h, resto = divmod(resto, 3600)
        print(f"  uptime: {d} d {h} h {resto // 60} min")
    if r.idx:
        print(f"  interface {r.idx}: {IF_STATUS.get(a['if_status'], a['if_status'])}")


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
    co = sub.add_parser("coletar", help="coleta por ICMP e SNMP e avança o ciclo")
    co.add_argument("-n", type=int, default=1, help="quantidade de coletas (1 a 1000)")
    co.add_argument("-i", "--intervalo", type=int, default=30, help="segundos entre coletas")
    ld = sub.add_parser("lldp", help="lê os vizinhos LLDP por SNMP e mostra a topologia sugerida")
    ld.add_argument("--raiz", help="equipamento raiz (o roteador de borda), se houver mais de uma candidata")
    sn = sub.add_parser("snmp", help="consulta SNMP de um equipamento (diagnóstico)")
    sn.add_argument("equipamento")
    lb = sub.add_parser("lab", help="laboratório: endereços 127.0.0.x e 192.0.2.x, interfaces simuladas")
    lb.add_argument("acao", choices=ACOES_LAB)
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
    c.add_argument("--provedor", help="identificador do provedor (padrão: o da plataforma)")
    sub.add_parser("provedores", help="lista os provedores atendidos")
    pc = sub.add_parser("provedor-criar", help="cadastra um provedor (multi-tenant)")
    pc.add_argument("slug", help="identificador: a-z, 0-9 e hífen (ex.: fibra-norte)")
    pc.add_argument("--nome", required=True)
    pr = sub.add_parser("provedor-renomear", help="troca o nome mostrado de um provedor")
    pr.add_argument("slug")
    pr.add_argument("--nome", required=True)
    pd = sub.add_parser("provedor-desativar", help="bloqueia o acesso e a coleta de um provedor")
    pd.add_argument("slug")
    pa = sub.add_parser("provedor-ativar", help="reativa um provedor")
    pa.add_argument("slug")
    bk = sub.add_parser("backup", help="faz um backup do banco agora (e testa a restauração)")
    bk.add_argument("--sem-teste", action="store_true", help="não testa a restauração")
    bv = sub.add_parser("backup-verificar", help="confere a integridade de um arquivo de backup")
    bv.add_argument("arquivo")
    bt = sub.add_parser("backup-testar", help="restaura um backup num banco temporário, confere e apaga")
    bt.add_argument("arquivo")
    br = sub.add_parser("backup-restaurar", help="restaura um backup num banco NOVO e vazio")
    br.add_argument("arquivo")
    br.add_argument("--destino", required=True, help="endereço do banco vazio (postgresql+pg8000://...)")
    sub.add_parser("avisos", help="confere coletores sem sinal e envia agora os avisos pendentes")
    sub.add_parser("avisos-teste", help="manda uma mensagem de teste pelos canais do provedor da plataforma")
    fd = sub.add_parser("ftth-demo", help="cria o provedor de demonstração FTTH (2 OLTs, 8 PONs, 240 clientes)")
    fd.add_argument("--recriar", action="store_true", help="apaga o provedor de demonstração e cria de novo")
    fd.add_argument("--apagar", action="store_true", help="só apaga o provedor de demonstração")
    fd.add_argument("--posicoes", action="store_true", help="põe (ou repõe) a rede de demonstração no mapa, sem recriar")
    av = sub.add_parser("altamira-validar", help="confere os arquivos JSON da rede de Altamira contra o contrato (não grava nada)")
    av.add_argument("pasta", help="pasta com nucleo.json, pops.json, olts.json, portas_pon.json, ctos.json, clientes.json e onus.json")
    sa = sub.add_parser("seed-altamira", help="cria o provedor fictício altamira-lab a partir dos arquivos do contrato")
    sa.add_argument("--dados", help="pasta dos arquivos JSON (ex.: ../dados/altamira/exemplo)")
    sa.add_argument("--adaptador", default="simulado", help="como ler as OLTs: simulado (padrão) ou snmp-lab")
    sa.add_argument("--recriar", action="store_true", help="apaga o provedor altamira-lab e carrega de novo")
    sa.add_argument("--apagar", action="store_true", help="só apaga o provedor altamira-lab")
    pl = sub.add_parser("piloto-lab", help="piloto de laboratório: rede FTTH simulada, ocorrências sorteadas e relatório P1-P6")
    pl.add_argument("--ciclos", type=int, default=600, help="ciclos de coleta (20 a 5000; padrão 600 = 10 h simuladas)")
    pl.add_argument("--semente", type=int, default=7, help="semente do sorteio (a mesma semente repete o piloto)")
    pl.add_argument("--saida", help="grava o relatório em Markdown neste arquivo")
    pr_ = sub.add_parser("piloto-relatorio", help="relatório do piloto (P1 a P6) de um provedor")
    pr_.add_argument("--provedor", help="identificador do provedor (padrão: o da plataforma)")
    pr_.add_argument("--dias", type=int, help="últimos N dias (padrão: tudo)")
    pr_.add_argument("--saida", help="grava o relatório em Markdown neste arquivo")
    args = ap.parse_args()

    if args.cmd.startswith("provedor"):
        comando_provedores(args)
        return

    if args.cmd in ("avisos", "avisos-teste"):
        from . import notificacoes
        plataforma = _provedor(None)
        canais = notificacoes.canais_configurados(plataforma)
        print("Canais configurados: " + (", ".join(canais) if canais else "nenhum (avisos ficam só no histórico)"))
        if args.cmd == "avisos-teste":
            if not canais:
                raise SystemExit("Preencha TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID, ou SMTP_HOST, SMTP_FROM e NOTIFY_EMAIL_TO no .env.")
            for canal, r in notificacoes.enviar_agora("Teste do ProvNOC", "Mensagem de teste pela linha de comando.",
                                                      plataforma).items():
                print(f"  {canal}: {r}")
            return
        for linha in notificacoes.verificar_coletores(engine):
            print(f"  coletor: {linha}")
        r = notificacoes.despachar(engine, limite=500)
        print(f"Enviados: {r['enviadas']} · com falha: {r['falhas']} · sem canal: {r['sem_canal']}")
        return

    if args.cmd in ("piloto-lab", "piloto-relatorio"):
        from pathlib import Path
        from . import piloto, piloto_lab
        if args.cmd == "piloto-lab":
            if not 20 <= args.ciclos <= 5000:
                raise SystemExit("--ciclos precisa estar entre 20 e 5000")
            rel = piloto_lab.rodar(engine, args.ciclos, args.semente,
                                   progresso=lambda c, t: print(f"  ciclo {c} de {t}...", flush=True))
            texto = piloto_lab.markdown(rel)
            print("Usuários do provedor 'piloto-lab' (para ver os chamados na tela; senhas mostradas uma vez):")
            for u, s_ in rel["laboratorio"]["senhas"].items():
                print(f"  {u:<14} {s_}")
        else:
            p = _provedor(args.provedor)
            texto = piloto.markdown(piloto.relatorio(engine, p.id, *piloto.periodo(args.dias)),
                                    f"Relatório do piloto do ProvNOC: {p.nome}")
        if args.saida:
            Path(args.saida).write_text(texto, encoding="utf-8")
            print(f"Relatório gravado em {args.saida}")
        else:
            print(texto)
        return

    if args.cmd == "altamira-validar":
        from . import altamira
        try:
            r = altamira.ler(args.pasta)
        except altamira.ContratoInvalido as e:
            raise SystemExit("\n".join(e.erros))
        erros = altamira.validar(r)
        for e in erros:
            print(e)
        print(", ".join(f"{k}: {v}" for k, v in altamira.resumo(r).items()))
        raise SystemExit(f"{len(erros)} erro(s): corrija antes de carregar." if erros else 0)

    if args.cmd == "seed-altamira":
        from . import altamira, demo_ftth
        if args.apagar or args.recriar:
            print(f"Provedor {altamira.SLUG} apagado." if demo_ftth.apagar(engine, altamira.SLUG)
                  else f"Não havia provedor {altamira.SLUG}.")
            if args.apagar:
                return
        if not args.dados:
            raise SystemExit("Informe a pasta dos arquivos: --dados ../dados/altamira/exemplo")
        try:
            r = altamira.carregar(engine, args.dados, adaptador=args.adaptador)
        except altamira.ContratoInvalido as e:
            raise SystemExit("Nada foi gravado. Erros no contrato:\n" + "\n".join(e.erros))
        except ValueError as e:
            raise SystemExit(str(e))
        print(f"Provedor '{altamira.NOME}' ({altamira.SLUG}) criado: "
              + ", ".join(f"{k} {v}" for k, v in r.items() if k not in ("provedor", "senhas")) + ".")
        print("Usuários (anote as senhas: elas não são mostradas de novo):")
        for u, s_ in r["senhas"].items():
            print(f"  {u:<17} {s_}")
        print("Ele não tem destino de avisos: nada é enviado ao Telegram ou ao e-mail.")
        return

    if args.cmd == "ftth-demo":
        from . import demo_ftth
        if args.posicoes:
            print(f"{demo_ftth.posicionar(engine, forcar=True)} equipamento(s) colocados no mapa.")
            return
        if args.apagar or args.recriar:
            print("Provedor de demonstração apagado." if demo_ftth.apagar(engine) else "Não havia provedor de demonstração.")
            if args.apagar:
                return
        try:
            r = demo_ftth.criar(engine)
        except ValueError as e:
            raise SystemExit(str(e))
        print(f"Provedor '{demo_ftth.NOME}' ({demo_ftth.SLUG}) criado com {r['clientes']} clientes.")
        print("Usuários (anote as senhas: elas não são mostradas de novo):")
        for u, s in r["senhas"].items():
            print(f"  {u:<14} {s}")
        print("Ele não tem destino de avisos: nada é enviado ao Telegram ou ao e-mail.")
        return

    if args.cmd == "criar-usuario":
        criar_usuario(args)
        return

    if args.cmd.startswith("backup"):
        comando_backup(args)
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

    if args.cmd == "snmp":
        comando_snmp(args)
        return

    if args.cmd == "lldp":
        comando_lldp(args)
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
        restore_all(engine, provedores.principal(engine))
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