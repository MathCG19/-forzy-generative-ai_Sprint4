"""
gerar_pdf.py
============
Sprint 4 - Forzy Promon | FIAP IA 2025

Converte docs/DOCUMENTACAO_FINAL.md em HTML (markdown-it-py) e o imprime em
PDF A4 com o Microsoft Edge (ou Chrome) via Playwright.

Uso:
    python docs/gerar_pdf.py
Saida:
    docs/DOCUMENTACAO_FINAL.html
    Sprint4_Forzy_Promon_Documentacao_Final.pdf   (raiz do projeto)
"""

from __future__ import annotations

import os
import re
import sys
import unicodedata

from markdown_it import MarkdownIt

DOCS = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(DOCS, ".."))
ORIGEM = os.path.join(DOCS, "DOCUMENTACAO_FINAL.md")
HTML = os.path.join(DOCS, "DOCUMENTACAO_FINAL.html")
PDF = os.path.join(RAIZ, "Sprint4_Forzy_Promon_Documentacao_Final.pdf")

CSS = """
@page { size: A4; }
:root { --tinta: #1b1f24; --tinta2: #4b5563; --linha: #d6dbe1; --fundo: #f4f6f8;
        --acento: #c2410c; --azul: #1d4ed8; }
html { background: #fff; }
body { font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif; color: var(--tinta);
       font-size: 10.2pt; line-height: 1.5; margin: 0; background: #fff; }
h1, h2, h3, h4 { line-height: 1.25; color: #111; }
h2 { font-size: 17pt; margin: 0 0 10pt; padding-bottom: 5pt; border-bottom: 2px solid var(--acento);
     break-before: page; }
h3 { font-size: 12.2pt; margin: 16pt 0 6pt; color: #1f2937; break-after: avoid; }
h4 { font-size: 10.8pt; margin: 12pt 0 4pt; break-after: avoid; }
p { margin: 0 0 7pt; text-align: justify; hyphens: auto; }
ul, ol { margin: 0 0 8pt; padding-left: 18pt; }
li { margin-bottom: 3pt; }
a { color: var(--azul); text-decoration: none; }
strong { color: #111; }
code { font-family: Consolas, "Courier New", monospace; font-size: 8.8pt; background: var(--fundo);
       padding: 0 3px; border-radius: 3px; }
pre { background: var(--fundo); border: 1px solid var(--linha); border-radius: 5px; padding: 8pt 10pt;
      white-space: pre-wrap; word-break: break-word; font-size: 8.3pt; line-height: 1.38; }
pre code { background: none; padding: 0; font-size: inherit; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0 12pt; font-size: 8.6pt; line-height: 1.35; }
th { background: #eef1f4; text-align: left; font-weight: 600; }
th, td { border: 1px solid var(--linha); padding: 4pt 6pt; vertical-align: top; }
tr { break-inside: avoid; }
figure { margin: 10pt 0 14pt; text-align: center; break-inside: avoid; }
figure img { max-width: 100%; border: 1px solid var(--linha); border-radius: 4px; }
figcaption { font-size: 8.6pt; color: var(--tinta2); margin-top: 5pt; font-style: italic; }
.st { display: inline-block; font-size: 7.2pt; font-weight: 700; letter-spacing: .04em;
      padding: 1px 5px; border-radius: 3px; white-space: nowrap; }
.st.ok { background: #dcfce7; color: #14532d; }
.st.parc { background: #fef3c7; color: #78350f; }
.st.pend { background: #e5e7eb; color: #1f2937; }
.st.sim { background: #ffedd5; color: #7c2d12; }
.capa { height: 255mm; display: flex; flex-direction: column; justify-content: center;
        text-align: center; break-after: page; }
.capa .inst { font-size: 11pt; color: var(--tinta2); margin-bottom: 26mm; text-align: center; }
.capa .ch { font-size: 12pt; font-weight: 600; color: var(--acento); letter-spacing: .03em; text-align: center; }
.capa .titulo-capa { font-size: 30pt; margin: 6mm 0 6mm; border: none; }
.capa .subtitulo-capa { font-size: 13.5pt; color: #374151; max-width: 150mm; margin: 0 auto 8mm; text-align: center; }
.capa .ativo-capa { font-size: 10.5pt; color: var(--tinta2); text-align: center; }
.capa .grupo { margin-top: 30mm; font-size: 10.5pt; }
.capa .grupo p { text-align: center; }
.capa .repo-capa { margin-top: 14mm; font-size: 10.5pt; text-align: center; }
.capa .data-capa { margin-top: 10mm; color: var(--tinta2); text-align: center; }
.sumario h2 { break-before: avoid; }
.sumario ul { list-style: none; padding-left: 0; font-size: 11pt; }
.sumario li { padding: 4pt 0; border-bottom: 1px dotted var(--linha); }
"""

RODAPE = """
<div style="font-family:Segoe UI,Arial,sans-serif;font-size:7.5px;color:#6b7280;width:100%;
            padding:0 16mm;display:flex;justify-content:space-between;">
  <span>Sprint 4 — Forzy Promon · Documentação Final da Solução</span>
  <span><span class="pageNumber"></span> / <span class="totalPages"></span></span>
</div>"""


def _slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", re.sub(r"<[^>]+>", "", texto))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = re.sub(r"[^a-z0-9\s-]", "", t)
    return re.sub(r"[\s-]+", "-", t).strip("-")


def _ancoras(html: str) -> str:
    """Acrescenta id aos h2/h3, para os links do sumario."""
    def troca(m):
        nivel, conteudo = m.group(1), m.group(2)
        return f'<h{nivel} id="{_slug(conteudo)}">{conteudo}</h{nivel}>'
    return re.sub(r"<h([23])>(.*?)</h\1>", troca, html)


def gerar_html() -> str:
    with open(ORIGEM, encoding="utf-8") as f:
        md = f.read()
    corpo = MarkdownIt("commonmark", {"html": True, "typographer": False}).enable("table").render(md)
    corpo = _ancoras(corpo)
    pagina = (f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
              f'<title>Documentação Final — Forzy Promon</title><style>{CSS}</style></head>'
              f'<body>{corpo}</body></html>')
    with open(HTML, "w", encoding="utf-8") as f:
        f.write(pagina)
    return HTML


def gerar_pdf(html: str) -> None:
    from pathlib import Path

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        try:
            nav = p.chromium.launch(channel="msedge", headless=True)
        except Exception:
            nav = p.chromium.launch(channel="chrome", headless=True)
        pg = nav.new_page()
        pg.goto(Path(html).as_uri(), wait_until="networkidle")
        pg.pdf(path=PDF, format="A4", print_background=True,
               margin={"top": "16mm", "bottom": "18mm", "left": "17mm", "right": "17mm"},
               display_header_footer=True, header_template="<div></div>",
               footer_template=RODAPE)
        nav.close()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    html = gerar_html()
    gerar_pdf(html)
    from pypdf import PdfReader

    print(f"PDF gerado: {os.path.relpath(PDF, RAIZ)} ({len(PdfReader(PDF).pages)} páginas)")


if __name__ == "__main__":
    main()
