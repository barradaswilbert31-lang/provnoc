"""Vídeo curto da demonstração: uma falha feita na WebFig de um roteador MikroTik real vira um
chamado no ProvNOC, e o chamado se fecha sozinho quando a porta volta. Tudo em tempo real.

Usa o motor de gravação do tutorial (docs/tutorial/producao). Pré-requisitos: o laboratório de
Altamira no ar (lab/altamira/LEIA-ME.md), o ProvNOC na porta 8000 com SCHEDULER_INTERVAL=15 e
nenhum chamado aberto no altamira-lab.

Uso, a partir desta pasta:
    python gravar_demo.py seco       -> lista das falas para a voz (voz_lista.json)
    powershell -File ../../tutorial/producao/tts.ps1 -Lista voz_lista.json -Pasta ../../tutorial/producao/voz -Voz Maria
    python gravar_demo.py preparar   -> fecha os chamados de ensaio (senão a próxima queda reabre o antigo)
    python gravar_demo.py ensaio     -> confere o fluxo sem narração (saida_ensaio/)
    python gravar_demo.py gravar     -> grava (saida/)
    python gravar_demo.py montar     -> gera demonstracao-altamira.mp4 e .srt

A senha do noc.altamira vem da variável PROVNOC_DEMO_SENHA; a da WebFig, de lab/altamira/.env.
"""
import array
import json
import os
import subprocess
import sys
import time
import wave
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
PRODUCAO = RAIZ / "docs" / "tutorial" / "producao"
sys.path.insert(0, str(PRODUCAO))
from motor import VOZ, Gravador, falado, id_voz  # noqa: E402

API = "http://127.0.0.1:8000"
WEBFIG = "http://127.0.0.1:8091"
NOME = "demonstracao-altamira"
LAYOUT = "!!document.querySelector('.layout') && !document.body.classList.contains('carregando')"
CHIP = "[...document.querySelectorAll('#conteudo .chip')].some(c => c.textContent === %s)"
ETHER2 = ("(() => { const tr = [...document.querySelectorAll('tr')].find(t => t.cells.length > 3 && "
          "t.cells[3].textContent.trim() === 'ether2'); if (!tr) return false; tr.id = 'wf-ether2'; return true; })()")
ABERTO = ("(() => { const tr = [...document.querySelectorAll('tbody tr.clicavel')].find(t => "
          "[...t.querySelectorAll('.chip')].some(c => c.textContent === 'Aberto')); if (!tr) return false; "
          "tr.id = 'inc-aberto'; return true; })()")
CARDS = ("(() => { const m = {'Causa raiz': 'card-causa', 'Impacto': 'card-impacto', 'Alertas suprimidos': 'card-suprimidos'}; "
         "let n = 0; for (const c of document.querySelectorAll('#conteudo .card')) { const t = c.querySelector('h3'); "
         "if (!t) continue; for (const [k, v] of Object.entries(m)) if (t.textContent.startsWith(k)) { c.id = v; n++; } } "
         "return n === 3; })()")


def senha_webfig() -> str:
    for linha in (RAIZ / "lab" / "altamira" / ".env").read_text(encoding="utf-8").splitlines():
        if linha.startswith("ALTAMIRA_SENHA="):
            return linha.split("=", 1)[1].strip()
    raise SystemExit("lab/altamira/.env sem ALTAMIRA_SENHA")


def navegar(g, url: str, pronto: str, limite: float = 30):
    if g.seco:
        return
    g.cdp("Page.navigate", url=url)
    g.esperar_js(pronto, limite)
    time.sleep(0.6)


def marcado(g, marca: str, metodo: str, *args, **kw):
    """Ação que primeiro marca o elemento (a tela se redesenha sozinha e perde as marcas) e depois age."""
    def acao():
        g.js(marca)
        getattr(g, metodo)(*args, **kw)
    return acao


def webfig_interfaces(g, senha_wf: str, fala: str | None = None):
    """Entra na WebFig (a sessão não sobrevive a sair da página) e abre a lista de interfaces."""
    navegar(g, WEBFIG + "/", "!!document.querySelector('#password')")
    acoes = (g.A("digitar", "#name", "admin", cps=12), g.A("digitar", "#password", senha_wf, cps=16))
    if fala:
        g.fala(fala, *acoes)
    else:
        for a in acoes:
            if not g.seco:
                a()
    g.clicar("input[type=submit]", depois=0.3)
    g.esperar_js("location.hash.length > 1", 20)
    g.js("location.hash = '#Interfaces'")
    g.esperar_js(ETHER2, 30)
    g.esperar(0.6)


def demo(g, senha_noc: str, senha_wf: str):
    A = g.A
    g.cena("Abertura", "Cartela de abertura")
    g.cartela("Demonstração", "ProvNOC",
              "Uma falha feita direto num roteador vira um chamado, sem ninguém mexer no sistema.",
              ["Rede fictícia de laboratório, inspirada em Altamira (PA)",
               "Roteadores MikroTik reais (RouterOS 7.16) com OSPF e SNMP",
               "Gravação em tempo real, sem cortes"])
    g.fala("Nesta demonstração, uma falha feita direto num roteador da rede vira um chamado no ProvNOC, "
           "sem ninguém mexer no sistema.")
    g.fala("A rede é fictícia, inspirada na cidade de Altamira, no Pará. Mas os roteadores são MikroTik de verdade, "
           "e a gravação é em tempo real.")
    g.cartela(None)

    g.cena("Login do ProvNOC", "Entrar como operador do NOC")
    g.fala("Primeiro, entramos no ProvNOC como operador do NOC.",
           A("digitar", "#usuario", "noc.altamira", cps=12), A("digitar", "#senha", senha_noc, cps=16))
    g.clicar("btn:Entrar", depois=0.2)
    g.esperar_js(LAYOUT)
    g.esperar(0.8)
    g.cena("Painel", "Rede no ar", "Faixa de rede fictícia")
    g.fala("A faixa amarela lembra que os equipamentos e os clientes deste provedor são inventados.",
           A("destacar", ".faixa-ficticia", None, foco=True))
    g.limpar()
    g.fala("No painel, a rede está toda no ar.")

    g.cena("Topologia", "Mostrar a árvore da rede")
    g.ir("#/topologia")
    g.fala("A topologia mostra a árvore da rede: o roteador de borda, dois POPs, as OLTs, as portas de fibra "
           "e as caixas de atendimento. É esse desenho que o ProvNOC usa para achar a causa de uma queda.")

    g.cena("WebFig da BORDA-01", "Entrar no roteador de borda")
    webfig_interfaces(g, senha_wf, "Agora, a WebFig: a tela de administração do roteador de borda.")
    g.cena("WebFig: interfaces", "Desligar a ether2", "Linha da ether2")
    g.fala("Estas são as portas do roteador. A ether2 liga a borda ao POP do Centro.",
           marcado(g, ETHER2, "destacar", "#wf-ether2", None, foco=True))
    g.fala("Vamos desligar essa porta, como se a fibra entre os dois tivesse sido cortada.",
           marcado(g, ETHER2, "clicar", "#wf-ether2 a.tbtn"))
    g.limpar()
    g.esperar(1.0)

    g.cena("Incidentes", "Esperar a confirmação da queda")
    navegar(g, API + "/app/#/incidentes", LAYOUT)
    g.nota("Confirmando a queda", "3 ciclos de 15 s sem resposta")
    g.fala("O ProvNOC não abre chamado por causa de um ping perdido. Ele espera três ciclos seguidos sem resposta. "
           "Aqui, cada ciclo dura quinze segundos. Num provedor de verdade, seria um minuto.")
    g.esperar_js(ABERTO, 150)
    g.nota(None)
    g.fala("Pronto: um único chamado.", marcado(g, ABERTO, "destacar", "#inc-aberto", None, foco=True))
    g.limpar()
    marcado(g, ABERTO, "clicar", "#inc-aberto")()
    g.esperar_js(CARDS, 20)
    incidente = g.js("location.hash")
    g.cena("Chamado", "Causa raiz, impacto e alertas suprimidos")
    g.fala("A causa raiz é o POP Centro. O roteador de borda, acima dele, continua no ar.",
           marcado(g, CARDS, "destacar", "#card-causa", None, foco=True))
    g.fala("No impacto, os clientes que ficaram sem serviço e a prioridade calculada a partir deles.",
           marcado(g, CARDS, "destacar", "#card-impacto", None, foco=True))
    g.limpar()
    g.fala("A OLT, as portas e as caixas atrás do POP também pararam de responder. Mas entram como consequência, "
           "e não como chamados separados.",
           marcado(g, CARDS, "rolar", "#card-suprimidos", "center"),
           marcado(g, CARDS, "destacar", "#card-suprimidos", None, foco=True))
    g.limpar()

    g.cena("WebFig: interfaces", "Religar a ether2")
    webfig_interfaces(g, senha_wf, "Voltamos ao roteador.")
    g.fala("A fibra foi consertada: ligamos a porta de novo.",
           marcado(g, ETHER2, "destacar", "#wf-ether2", None, foco=True),
           marcado(g, ETHER2, "clicar", "#wf-ether2 a.tbtn"))
    g.limpar()
    g.esperar(1.0)

    g.cena("Chamado", "Esperar o fechamento automático")
    navegar(g, API + "/app/" + (incidente or "#/incidentes"), CARDS)
    g.nota("Confirmando a volta", "2 ciclos com resposta")
    g.fala("O sistema espera dois ciclos com resposta e fecha o chamado sozinho.")
    g.esperar_js(CHIP % json.dumps("Resolvido"), 150)
    g.nota(None)
    g.fala("Chamado resolvido.", marcado(g, CARDS, "destacar", "#card-impacto", None, foco=True))
    g.limpar()

    g.cena("Encerramento", "Cartela final")
    g.cartela("ProvNOC", "Da falha ao chamado, sem intervenção",
              "A falha foi feita no roteador. O ProvNOC percebeu pela coleta, apontou a causa raiz, "
              "contou os clientes afetados e fechou o chamado quando a rede voltou.",
              ["Coleta por ping e SNMP, de dentro da rede", "Um chamado por causa raiz",
               "Rede fictícia de laboratório; roteadores reais"])
    g.fala("Da falha no roteador ao chamado aberto e fechado, sem ninguém mexer no ProvNOC.")
    g.esperar(2.0)


def montar():
    pasta = AQUI / "saida" / NOME
    man = json.loads((pasta / "manifesto.json").read_text(encoding="utf-8"))
    total, quadros = man["duracao"], man["quadros"]
    linhas = ["ffconcat version 1.0"]
    for i, (t, arq) in enumerate(quadros):
        prox = quadros[i + 1][0] if i + 1 < len(quadros) else total
        linhas += [f"file '{arq}'", f"duration {max(prox - t, 0.001):.4f}"]
    linhas.append(f"file '{quadros[-1][1]}'")
    (pasta / "quadros" / "lista.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    taxa = 16000
    amostras = array.array("h", bytes(2 * int(taxa * (total + 1))))
    for f in man["falas"]:
        with wave.open(str(VOZ / f["arquivo"])) as w:
            dados = array.array("h", w.readframes(w.getnframes()))
        ini = int(f["t"] * taxa)
        fim = min(ini + len(dados), len(amostras))
        amostras[ini:fim] = dados[:fim - ini]
    with wave.open(str(pasta / "narracao.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(amostras.tobytes())

    def hms(t):
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    (AQUI / f"{NOME}.srt").write_text("\n".join(
        f"{i}\n{hms(f['t'])} --> {hms(f['t'] + f['dur'])}\n{f['texto']}\n" for i, f in enumerate(man["falas"], 1)),
        encoding="utf-8")
    fade = 0.45
    cmd = ["docker", "run", "--rm", "-v", f"{AQUI}:/w", "provnoc-ffmpeg:1", "-hide_banner", "-loglevel", "error", "-y",
           "-f", "concat", "-safe", "0", "-i", f"/w/saida/{NOME}/quadros/lista.txt", "-i", f"/w/saida/{NOME}/narracao.wav",
           "-vf", f"fps=30,scale=1920:1080:flags=lanczos,format=yuv420p,fade=t=in:st=0:d={fade},"
                  f"fade=t=out:st={total - fade:.3f}:d={fade}",
           "-af", f"highpass=f=70,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,afade=t=out:st={total - fade:.3f}:d={fade}",
           "-ac", "2", "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-profile:v", "high",
           "-c:a", "aac", "-b:a", "160k", "-metadata", "title=ProvNOC — Demonstração (rede de Altamira)",
           "-metadata", "language=por", "-movflags", "+faststart", f"/w/{NOME}.mp4"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("ffmpeg falhou:\n" + r.stderr[-3000:])
    print(f"{NOME}.mp4: {total:.1f} s")


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else ""
    if modo == "seco":
        g = Gravador(API, AQUI / "saida", seco=True)
        g.iniciar(NOME)
        demo(g, "", "")
        lista = [{"id": id_voz(fal), "texto": fal} for _, fal in g.falas_coletadas]
        (AQUI / "voz_lista.json").write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{len(lista)} frases, {sum(len(f.split()) for f, _ in g.falas_coletadas)} palavras")
    elif modo in ("ensaio", "gravar"):
        senha_noc = os.environ.get("PROVNOC_DEMO_SENHA") or sys.exit("Defina PROVNOC_DEMO_SENHA (senha do noc.altamira)")
        g = Gravador(API, AQUI / ("saida" if modo == "gravar" else "saida_ensaio"))
        g.rapido = modo == "ensaio"
        try:
            g.iniciar(NOME)
            demo(g, senha_noc, senha_webfig())
            g.terminar()
        finally:
            g.fechar()
    elif modo == "preparar":
        # chamados resolvidos há menos de 30 min seriam reabertos na próxima queda: fecha os de ensaio,
        # como o técnico faria, para a gravação mostrar um chamado novo
        import httpx
        senha_noc = os.environ.get("PROVNOC_DEMO_SENHA") or sys.exit("Defina PROVNOC_DEMO_SENHA (senha do noc.altamira)")
        c = httpx.Client(base_url=API, headers={"X-ProvNOC": "1"}, timeout=30)
        c.post("/auth/login", data={"username": "noc.altamira", "password": senha_noc}).raise_for_status()
        abertos = 0
        for i in c.get("/incidents").json():
            if i["status"] == "resolved":
                c.patch(f"/incidents/{i['id']}", json={"status": "closed"}).raise_for_status()
                print(f"fechado: {i.get('code', i['id'])}")
            elif i["status"] not in ("closed", "merged"):
                abertos += 1
        if abertos:
            sys.exit(f"{abertos} chamado(s) ainda aberto(s): espere a rede voltar e rode de novo")
        print("pronto para gravar")
    elif modo == "montar":
        montar()
    else:
        print(__doc__)
