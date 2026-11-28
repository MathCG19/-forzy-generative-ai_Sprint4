"""
gerar_figuras.py
================
Sprint 4 - Forzy Promon | FIAP IA 2025

Gera os graficos da documentacao a partir dos arquivos de evidencia (nenhum
numero e digitado a mao):

    docs/evidencias/avaliacao_rag.json  -> rag_01_qualidade_recuperacao.png
                                           rag_02_limiar_suficiencia.png
    docs/evidencias/cenarios_resumo.json -> assistente_01_verificacoes.png

Uso:
    python docs/gerar_figuras.py
"""

from __future__ import annotations

import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
EVID = os.path.join(RAIZ, "docs", "evidencias")
FIG = os.path.join(RAIZ, "docs", "figuras")

# Paleta de referencia (slots 1-3), validada com validate_palette.js:
# todas as verificacoes passam; contraste < 3:1 em laranja/agua -> rotulos
# de valor visiveis em todas as barras e tabela equivalente no texto.
AZUL, LARANJA, AGUA = "#257de0", "#f47230", "#00b894"
TEXTO, TEXTO_2, GRADE = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRADE,
    "axes.labelcolor": TEXTO_2, "xtick.color": TEXTO_2, "ytick.color": TEXTO_2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titlesize": 11,
    "axes.titleweight": "bold", "axes.titlecolor": TEXTO, "figure.dpi": 150,
})


def _carregar(nome: str) -> dict:
    with open(os.path.join(EVID, nome), encoding="utf-8") as f:
        return json.load(f)


def qualidade_recuperacao() -> None:
    d = _carregar("avaliacao_rag.json")
    metricas = [("hit@1", "Hit@1"), ("hit@3", "Hit@3"), ("mrr@5", "MRR@5")]
    modos = [("denso", "Denso (embeddings)", AZUL), ("lexico", "Léxico (BM25)", LARANJA),
             ("hibrido", "Híbrido (RRF)", AGUA)]
    nomes = {"intfloat/multilingual-e5-small": "multilingual-e5-small (adotado)",
             "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2":
                 "paraphrase-multilingual-MiniLM-L12-v2"}

    fig, eixos = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    x = np.arange(len(metricas))
    w = 0.26
    for ax, m in zip(eixos, d["modelos"]):
        for i, (chave, rotulo, cor) in enumerate(modos):
            vals = [m["modos"][chave][k] for k, _ in metricas]
            barras = ax.bar(x + (i - 1) * w, vals, w, color=cor, label=rotulo,
                            edgecolor="white", linewidth=2)
            for b, v in zip(barras, vals):
                ax.text(b.get_x() + b.get_width() / 2, v + 0.015, f"{v:.2f}",
                        ha="center", va="bottom", fontsize=8, color=TEXTO)
        ax.set_xticks(x, [r for _, r in metricas])
        ax.set_ylim(0, 1.1)
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        ax.yaxis.grid(True, color=GRADE, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.set_title(nomes.get(m["modelo"], m["modelo"]), loc="left")
    eixos[0].set_ylabel(f"fração das {d['n_dentro']} perguntas")
    eixos[0].legend(loc="upper left", frameon=False, fontsize=8.5, ncol=3,
                    bbox_to_anchor=(0, -0.1))
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "rag_01_qualidade_recuperacao.png"), bbox_inches="tight")
    plt.close(fig)


def limiar_suficiencia() -> None:
    d = _carregar("avaliacao_rag.json")
    m = d["modelos"][0]
    dentro, fora = np.array(m["similaridade_dentro"]), np.array(m["similaridade_fora"])
    lim = m["limiar"]["limiar"]
    rng = np.random.default_rng(42)

    fig, ax = plt.subplots(figsize=(10, 2.6))
    ax.scatter(dentro, 1 + rng.uniform(-0.12, 0.12, len(dentro)), s=46, color=AZUL,
               edgecolor="white", linewidth=1.5, zorder=3)
    ax.scatter(fora, 0 + rng.uniform(-0.12, 0.12, len(fora)), s=46, color=LARANJA,
               edgecolor="white", linewidth=1.5, zorder=3)
    ax.axvline(lim, color=TEXTO, linestyle=(0, (4, 3)), linewidth=1.2)
    ax.text(lim + 0.002, 1.42, f"limiar {lim:.3f}", fontsize=9, color=TEXTO)
    ax.set_yticks([0, 1], [f"Fora do escopo (n={len(fora)})", f"Dentro do escopo (n={len(dentro)})"])
    ax.set_ylim(-0.5, 1.6)
    ax.set_xlabel("similaridade de cosseno do melhor trecho (multilingual-e5-small)")
    ax.xaxis.grid(True, color=GRADE, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "rag_02_limiar_suficiencia.png"), bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    os.makedirs(FIG, exist_ok=True)
    qualidade_recuperacao()
    limiar_suficiencia()
    print("Figuras gravadas em docs/figuras/")


if __name__ == "__main__":
    main()
