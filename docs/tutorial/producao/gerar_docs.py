"""Gera os documentos do tutorial a partir dos manifestos da gravação (tempos reais).

Uso: python gerar_docs.py <pasta_saida> <pasta_docs>"""
import json
import sys
from pathlib import Path

AQUI = Path(__file__).parent
sys.path.insert(0, str(AQUI))
from roteiro import TITULOS  # noqa: E402

SAIDA = AQUI / sys.argv[1]
DOCS = Path(sys.argv[2])
FADE_ENTRE = 0.0

RESUMO = {
    1: "O que é o ProvNOC, o problema que resolve (enxurrada de alertas), para quem foi feito, a arquitetura e o ambiente de demonstração usado no vídeo.",
    2: "Tela de login, tentativa com senha errada, bloqueio de conta, recuperação de acesso pelo gestor, verificação em duas etapas, perfis de acesso e saída do sistema.",
    3: "Menu lateral, tema claro/escuro, atualização automática, indicadores do Dashboard, comparativo de correlação, Topologia (legenda e caixas), tela de equipamento e lista de Incidentes com filtro.",
    4: "Ciclos de coleta, coletores remotos, histerese (3 falhas / 2 respostas), detalhes de um equipamento e o exemplo prático da OLT-02 fora do ar, com a diferença entre detectar, alertar, investigar e resolver.",
    5: "Como os chamados são abertos, campos calculados, prioridade, tela do chamado, fluxo de status, assumir e delegar, o caso do cliente sem internet e o trabalho do técnico de campo.",
    6: "Roteiro de investigação em sete passos, do aviso ao fechamento: o que o sistema faz sozinho e o que depende da equipe, com o reparo e a resolução automática do chamado.",
    7: "Usuários e perfis, auditoria, importação de topologia (analisar, confirmar, desfazer), coletores remotos, notificações, manutenções programadas, backup e Minha conta.",
    8: "Indicadores disponíveis, consulta de chamados anteriores, linha do tempo, qualidade do equipamento, auditoria e histórico de avisos, com as limitações de relatórios.",
    9: "Cenário completo com o POP-A sem energia: detecção, correlação, chamado, delegação, trabalho do técnico, volta do equipamento e fechamento.",
    10: "Recapitulação, benefícios, limitações atuais e orientações para praticar.",
}


def mmss(t: float) -> str:
    t = int(round(t))
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def carregar():
    caps, t = [], 0.0
    for n in range(1, 11):
        p = SAIDA / f"cap{n:02d}" / "manifesto.json"
        if not p.exists():
            continue
        m = json.loads(p.read_text(encoding="utf-8"))
        caps.append({"n": n, "titulo": TITULOS[n - 1], "inicio": t, "m": m})
        t += m["duracao"] + FADE_ENTRE
    return caps, t


def falas_da_cena(m, i):
    ini = 0.0 if i == 0 else m["cenas"][i]["t"]
    fim = m["cenas"][i + 1]["t"] if i + 1 < len(m["cenas"]) else m["duracao"]
    return [f for f in m["falas"] if ini - 0.05 <= f["t"] < fim - 0.05], ini, fim


def narracao(caps, total):
    L = ["# Roteiro da narração", "",
         "Texto completo falado no tutorial, por capítulo, com o tempo de cada frase. "
         "**Vídeo** é o tempo no vídeo completo; **Ep.** é o tempo dentro do episódio do capítulo.",
         f"Duração total: {mmss(total)}.", ""]
    for c in caps:
        m = c["m"]
        L += [f"## {c['n']}. {c['titulo']}", "",
              f"Episódio: `{c['n']:02d} - {c['titulo']}.mp4` · duração {mmss(m['duracao'])} · começa em {mmss(c['inicio'])} no vídeo completo.", "",
              "| Vídeo | Ep. | Narração |", "|---|---|---|"]
        for f in m["falas"]:
            L.append(f"| {mmss(c['inicio'] + f['t'])} | {mmss(f['t'])} | {f['texto'].replace('|', '/')} |")
        L.append("")
    return "\n".join(L)


def visual(caps, total):
    L = ["# Roteiro visual das cenas", "",
         "Cada cena indica a tela, a ação executada, o elemento destacado, o que a narração explica e o tempo real gasto na gravação. "
         "Os tempos são do episódio de cada capítulo.", ""]
    for c in caps:
        m = c["m"]
        L += [f"## {c['n']}. {c['titulo']}", "",
              "| # | Início | Duração | Tela | Ação | Destaque | O que a narração explica |", "|---|---|---|---|---|---|---|"]
        for i, cena in enumerate(m["cenas"]):
            fs, ini, fim = falas_da_cena(m, i)
            texto = " ".join(f["texto"] for f in fs)
            if len(texto) > 260:
                texto = texto[:257].rsplit(" ", 1)[0] + "…"
            L.append(f"| {i + 1} | {mmss(ini)} | {int(round(fim - ini))} s | {cena['tela']} | {cena['acao']} | "
                     f"{cena.get('destaque') or '—'} | {texto.replace('|', '/')} |")
        L.append("")
    return "\n".join(L)


def por_capitulos(caps, total):
    L = ["# Tutorial do ProvNOC, por capítulo", "",
         "Consulte direto o módulo que você quer aprender. Cada capítulo tem o seu episódio em vídeo (pasta `video/`) "
         "e começa no tempo indicado do vídeo completo (`ProvNOC - Tutorial completo.mp4`, com marcadores de capítulo).", "",
         "| Capítulo | Episódio | Duração | No vídeo completo |", "|---|---|---|---|"]
    for c in caps:
        L.append(f"| [{c['n']}. {c['titulo']}](#{c['n']}-{c['titulo'].lower().replace(' ', '-').replace(',', '')}) | "
                 f"`{c['n']:02d} - {c['titulo']}.mp4` | {mmss(c['m']['duracao'])} | {mmss(c['inicio'])} |")
    L += ["", f"Duração total: {mmss(total)}.", ""]
    for c in caps:
        m = c["m"]
        L += [f"## {c['n']}. {c['titulo']}", "", f"**O que você aprende:** {RESUMO[c['n']]}", ""]
        for i, cena in enumerate(m["cenas"]):
            fs, ini, _ = falas_da_cena(m, i)
            if not fs:
                continue
            L += [f"### {cena['acao']} ({mmss(ini)})", "", f"*Tela: {cena['tela']}.*", "", " ".join(f["texto"] for f in fs), ""]
    return "\n".join(L)


if __name__ == "__main__":
    caps, total = carregar()
    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / "roteiro-narracao.md").write_text(narracao(caps, total), encoding="utf-8")
    (DOCS / "roteiro-visual.md").write_text(visual(caps, total), encoding="utf-8")
    (DOCS / "tutorial-por-capitulos.md").write_text(por_capitulos(caps, total), encoding="utf-8")
    print(len(caps), "capítulos,", mmss(total))
