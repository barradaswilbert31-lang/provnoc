"""Gera o PDF do roteiro (Markdown simples -> HTML -> PDF pelo Chrome headless).
Uso, nesta pasta:  python roteiro_pdf.py   (lê roteiro-26-11.md e grava roteiro-26-11.pdf)"""
import html
import re
import subprocess
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ENT, SAI = AQUI / "roteiro-26-11.md", AQUI / "roteiro-26-11.pdf"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*([^*]+)\*(?![\w*])", r"<em>\1</em>", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"<span class='link'>\1</span>", t)
    return t


def blocos(linhas):
    out, i = [], 0
    while i < len(linhas):
        ln = linhas[i]
        if not ln.strip():
            i += 1
            continue
        if ln.strip() == "---":
            out.append("<hr>")
            i += 1
            continue
        m = re.match(r"(#{1,4}) (.*)", ln)
        if m:
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
            i += 1
            continue
        if ln.startswith(">"):
            bloco = []
            while i < len(linhas) and linhas[i].startswith(">"):
                bloco.append(linhas[i][1:].lstrip() if linhas[i] != ">" else "")
                i += 1
            out.append("<blockquote>" + blocos(bloco) + "</blockquote>")
            continue
        if ln.startswith("|"):
            rows = []
            while i < len(linhas) and linhas[i].startswith("|"):
                rows.append([c.strip() for c in linhas[i].strip().strip("|").split("|")])
                i += 1
            cab, corpo = rows[0], [r for r in rows[1:] if not all(re.fullmatch(r":?-+:?", c) for c in r)]
            t = "<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in cab) + "</tr></thead><tbody>"
            t += "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in corpo)
            out.append(t + "</tbody></table>")
            continue
        if re.match(r"\s*(- |\d+\. )", ln):
            ordenada = bool(re.match(r"\s*\d+\. ", ln))
            itens = []
            while i < len(linhas) and re.match(r"\s*(- |\d+\. )", linhas[i]):
                txt = re.sub(r"^\s*(- |\d+\. )", "", linhas[i])
                caixa = ""
                if txt.startswith("[ ] "):
                    caixa, txt = "<span class='caixa'></span>", txt[4:]
                itens.append(f"<li>{caixa}{inline(txt)}</li>")
                i += 1
            tag = "ol" if ordenada else "ul"
            classe = " class='check'" if "caixa" in "".join(itens) else ""
            out.append(f"<{tag}{classe}>" + "".join(itens) + f"</{tag}>")
            continue
        par = []
        while i < len(linhas) and linhas[i].strip() and not re.match(r"(#{1,4} |>|\||---|\s*(- |\d+\. ))", linhas[i]):
            par.append(linhas[i].strip())
            i += 1
        out.append("<p>" + "<br>".join(inline(p) for p in par) + "</p>")
    return "\n".join(out)


CSS = """
@page { size: A4; margin: 16mm 15mm 16mm 15mm; }
* { box-sizing: border-box; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 10.2pt; line-height: 1.45; color: #0f1b2a; }
h1 { font-size: 20pt; margin: 0 0 10pt; border-bottom: 2.5pt solid #0b6fa4; padding-bottom: 6pt; }
h2 { font-size: 14.5pt; margin: 16pt 0 6pt; color: #0b6fa4; page-break-after: avoid; }
h3 { font-size: 12pt; margin: 12pt 0 4pt; page-break-after: avoid; }
h4 { font-size: 10.8pt; margin: 10pt 0 3pt; color: #334155; page-break-after: avoid; }
p { margin: 0 0 6pt; }
hr { border: 0; border-top: 1pt solid #e2e7ed; margin: 12pt 0; }
code { font-family: Consolas, monospace; font-size: 9pt; background: #eef1f5; padding: 0 3pt; border-radius: 3pt; }
blockquote { margin: 6pt 0 8pt; padding: 6pt 10pt; background: #f7f9fa; border-left: 3pt solid #0b6fa4; border-radius: 0 4pt 4pt 0; page-break-inside: avoid; }
blockquote p:last-child, blockquote ol:last-child { margin-bottom: 0; }
table { width: 100%; border-collapse: collapse; margin: 6pt 0 10pt; font-size: 9.2pt; }
tr { page-break-inside: avoid; }
th { background: #0c1625; color: #fff; text-align: left; padding: 4pt 6pt; font-weight: 600; }
td { border: 0.75pt solid #e2e7ed; padding: 4pt 6pt; vertical-align: top; }
tbody tr:nth-child(even) td { background: #f7f9fa; }
ul, ol { margin: 0 0 6pt 16pt; padding: 0; }
li { margin: 0 0 2pt; }
ul.check { list-style: none; margin-left: 4pt; }
.caixa { display: inline-block; width: 8pt; height: 8pt; border: 1pt solid #5f6c7d; border-radius: 2pt; margin-right: 6pt; vertical-align: -0.5pt; }
.link { color: #0a5f8c; }
"""

corpo = blocos(ENT.read_text(encoding="utf-8").splitlines())
doc = (f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><title>Roteiro da apresentação do ProvNOC</title>"
       f"<style>{CSS}</style></head><body>{corpo}</body></html>")
tmp = SAI.with_suffix(".html")
tmp.write_text(doc, encoding="utf-8")
try:
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={SAI}",
                    tmp.resolve().as_uri()], check=True, capture_output=True, timeout=120)
finally:
    tmp.unlink()
print("ok:", SAI)
