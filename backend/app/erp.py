"""Clientes por CTO a partir do relatório que o ERP exporta (IXC Soft, MK-Auth, SGP, planilha...).

Quase todo ERP exporta a lista de clientes com a caixa (CTO) de cada um. Aqui o arquivo é lido
em memória, os clientes são somados por CTO e só a contagem vira um CSV de importação
(nome, tipo, pai, clientes), que passa pela análise de sempre: prévia, tudo ou nada, auditoria
e desfazer. Nomes, CPF, endereços e as outras colunas do relatório nunca são gravados (LGPD:
a plataforma precisa só do número de clientes por CTO, seção 10.3 do documento técnico).
"""
import csv
import io
import re
import unicodedata

MAX_CARACTERES = 5 * 1024 * 1024      # um relatório com dezenas de milhares de clientes
MAX_LINHAS = 200_000
# cabeçalhos comuns nos relatórios dos ERPs (comparados sem acento, maiúscula ou pontuação)
COLUNAS_CTO = ["cto", "caixa", "caixa ftth", "id caixa ftth", "caixa de atendimento", "caixa de emenda",
               "nome caixa", "nome da caixa", "nap", "splitter", "ponto de acesso", "caixa atendimento"]
COLUNAS_SITUACAO = ["situacao", "status", "situacao contrato", "status contrato", "situacao do contrato",
                    "status do contrato", "ativo", "status internet"]
ATIVOS = {"ativo", "ativa", "a", "s", "sim", "1", "liberado", "normal", "habilitado", "online", "conectado"}


class RelatorioInvalido(ValueError):
    pass


def normalizar(texto: str) -> str:
    """Sem acento, minúsculas, pontuação vira espaço, espaços simples."""
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def chave_cto(nome: str) -> str:
    """Compara nomes de CTO como as pessoas escrevem: "CTO 05", "cto-5" e "CTO_05" são a mesma."""
    return re.sub(r"\d+", lambda m: str(int(m.group())), normalizar(nome).replace(" ", ""))


def _achar(cabecalho: list[str], pedida: str | None, aliases: list[str], nome: str) -> int | None:
    norm = [normalizar(c) for c in cabecalho]
    if pedida:
        alvo = normalizar(pedida)
        if alvo not in norm:
            raise RelatorioInvalido(f"A coluna '{pedida}' não está no arquivo. Colunas: " + ", ".join(cabecalho))
        return norm.index(alvo)
    for a in aliases:                      # primeiro o nome exato, na ordem de preferência
        if a in norm:
            return norm.index(a)
    if nome == "cto":
        for i, c in enumerate(norm):       # depois qualquer coluna que fale de caixa/CTO
            if re.search(r"\b(cto|caixa)\b", c):
                return i
    return None


def ler_relatorio(texto: str, coluna_cto: str | None = None, coluna_situacao: str | None = None) -> dict:
    """Conta os clientes por CTO. Com uma coluna de situação, só os ativos contam."""
    texto = texto.lstrip("﻿")
    if not texto.strip():
        raise RelatorioInvalido("O arquivo está vazio.")
    if len(texto) > MAX_CARACTERES:
        raise RelatorioInvalido(f"O arquivo passa de {MAX_CARACTERES // 1048576} MB.")
    if "\x00" in texto:
        raise RelatorioInvalido("O arquivo contém caracteres inválidos (não é um CSV de texto).")
    primeira = texto.splitlines()[0]
    sep = max([";", ",", "\t"], key=primeira.count)
    leitor = csv.reader(io.StringIO(texto), delimiter=sep)
    try:
        cabecalho = [c.strip() for c in next(leitor)]
    except (StopIteration, csv.Error):
        raise RelatorioInvalido("Não foi possível ler o cabeçalho do arquivo.") from None
    i_cto = _achar(cabecalho, coluna_cto, COLUNAS_CTO, "cto")
    if i_cto is None:
        raise RelatorioInvalido("Não achei a coluna da CTO. Escolha qual é. Colunas do arquivo: " + ", ".join(cabecalho))
    # "-": contar todos, sem olhar a situação
    i_sit = None if coluna_situacao == "-" else _achar(cabecalho, coluna_situacao, COLUNAS_SITUACAO, "situacao")
    contagem: dict[str, int] = {}
    nomes: dict[str, str] = {}              # chave -> como apareceu no relatório
    lidas = sem_cto = inativos = 0
    situacoes: dict[str, int] = {}
    try:
        for linha in leitor:
            if not any(c.strip() for c in linha):
                continue
            lidas += 1
            if lidas > MAX_LINHAS:
                raise RelatorioInvalido(f"O arquivo passa de {MAX_LINHAS} linhas.")
            cto = linha[i_cto].strip() if i_cto < len(linha) else ""
            if i_sit is not None:
                sit = normalizar(linha[i_sit]) if i_sit < len(linha) else ""
                situacoes[sit or "(vazio)"] = situacoes.get(sit or "(vazio)", 0) + 1
                if sit not in ATIVOS and sit.split(" ")[0] not in ATIVOS:   # "Ativo - Normal" também vale
                    inativos += 1
                    continue
            if not cto:
                sem_cto += 1
                continue
            k = chave_cto(cto)
            contagem[k] = contagem.get(k, 0) + 1
            nomes.setdefault(k, cto[:100])
    except csv.Error as e:
        raise RelatorioInvalido(f"Erro de leitura na linha {leitor.line_num}: {e}") from None
    return {"colunas": cabecalho, "coluna_cto": cabecalho[i_cto],
            "coluna_situacao": cabecalho[i_sit] if i_sit is not None else None,
            "linhas": lidas, "sem_cto": sem_cto, "inativos": inativos,
            "situacoes": dict(sorted(situacoes.items(), key=lambda x: -x[1])[:15]),
            "contagem": {nomes[k]: n for k, n in sorted(contagem.items(), key=lambda x: nomes[x[0]])}}


def sugerir(relatorio: dict, existentes: dict) -> dict:
    """Casa as CTOs do relatório com os equipamentos e monta o CSV (só a coluna clientes muda)."""
    por_chave: dict[str, list[str]] = {}
    for n in existentes:
        por_chave.setdefault(chave_cto(n), []).append(n)
    linhas, desconhecidas, ambiguas = [], [], []
    for nome_erp, n in relatorio["contagem"].items():
        achados = por_chave.get(chave_cto(nome_erp), [])
        if len(achados) == 1:
            linhas.append((achados[0], n))
        elif not achados:
            desconhecidas.append({"cto": nome_erp, "clientes": n})
        else:
            ambiguas.append({"cto": nome_erp, "clientes": n, "equipamentos": sorted(achados)})
    somados: dict[str, int] = {}
    for nome, n in linhas:                   # duas grafias da mesma CTO somam
        somados[nome] = somados.get(nome, 0) + n
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["nome", "tipo", "pai", "clientes"])
    for nome in sorted(somados):
        e = existentes[nome]
        w.writerow([nome, e["type"], e["parent"] or "", somados[nome]])
    sem_clientes = sorted(n for n, e in existentes.items() if e["type"] == "cto" and n not in somados)
    return {"conteudo": buf.getvalue(), "casadas": len(somados), "clientes": sum(somados.values()),
            "desconhecidas": desconhecidas, "ambiguas": ambiguas, "ctos_fora_do_relatorio": sem_clientes}
