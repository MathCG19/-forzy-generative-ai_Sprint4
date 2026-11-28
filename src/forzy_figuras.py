"""
forzy_figuras.py
================
Sprint 3 - Forzy Promon | Motor WEG W22 3cv | FIAP IA 2025

Geracao de todas as figuras do relatorio e dos notebooks.

Padrao visual
-------------
Paleta categorica validada para deficiencia de visao de cores (Delta E >= 8 em
OKLab sob simulacao de protanopia, deuteranopia e tritanopia). Onde uma figura
compara mais de tres categorias em contexto de dispersao, ela e facetada em vez
de ganhar mais cores -- alem de tres slots nao ha separacao garantida entre
todos os pares.

Nenhuma figura usa dois eixos y. Quando duas grandezas de escalas diferentes
precisam aparecer juntas (vibracao e temperatura, por exemplo), viram dois
paineis empilhados compartilhando o eixo de tempo.

Autores (Grupo):
    Paulo Gabriel Pessoa da Silva      - RM 566446
    Matheus Cardoso Gomes              - RM 564898
    Caique Signorelli e Sousa Salerno  - RM 563621
    Lucas Fuliaro Gambini              - RM 564750
    William Stahl Sanches Furquim Garcia - RM 562800
"""

from __future__ import annotations

import os

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from sklearn.metrics import precision_recall_curve, roc_curve

from forzy_etl import FEATURES, LIMIAR_OPERACAO, LIMIAR_PARADO

# ─────────────────────────────────────────────────────────────────────────────
# PALETA (validada -- ver docstring do modulo)
# ─────────────────────────────────────────────────────────────────────────────

SUPERFICIE = "#fcfcfb"
TINTA = "#0b0b0b"
TINTA_2 = "#52514e"
GRADE = "#e6e5e1"

# Tres primeiros slots: unicos que garantem separacao em TODOS os pares.
AZUL, LARANJA, AGUA = "#2a78d6", "#eb6834", "#1baf7a"
AMARELO, MAGENTA, VERDE = "#eda100", "#e87ba4", "#008300"
SLOTS = [AZUL, LARANJA, AGUA, AMARELO, MAGENTA, VERDE]

COR_REGIME = {"OPERACAO": AZUL, "TRANSIENTE": LARANJA, "PARADO": AGUA}
COR_SEVERIDADE = {
    "NORMAL": "#0ca30c",
    "ATENCAO": "#fab219",
    "ALERTA": "#ec835a",
    "CRITICO": "#d03b3b",
}
COR_MODELO = {"mahalanobis": AGUA, "isolation_forest": LARANJA, "autoencoder": AZUL}
NOME_MODELO = {
    "mahalanobis": "Mahalanobis robusta",
    "isolation_forest": "Isolation Forest",
    "autoencoder": "Autoencoder",
}

#: Rampa sequencial de um unico tom (azul, claro -> escuro). Nunca arco-iris.
RAMPA_AZUL = LinearSegmentedColormap.from_list(
    "forzy_azul", ["#eef5fd", "#cde2fb", "#9ec5f4", "#5598e7", "#256abf", "#0d366b"]
)

NOME_CURTO = {
    "F1_DESBALANCEAMENTO": "F1 Desbalanc.",
    "F2_SOBREAQUECIMENTO": "F2 Sobreaquec.",
    "F3_ROLAMENTO": "F3 Rolamento",
    "F4_SENSOR_TRAVADO": "F4 Sensor trav.",
    "F5_DERIVA_SENSOR": "F5 Deriva sensor",
    "F6_PARADA_NAO_PROGRAMADA": "F6 Parada n/prog.",
}


def aplicar_estilo() -> None:
    """Estilo global: grade recessiva, sem molduras, tipografia sobria."""
    mpl.rcParams.update(
        {
            "figure.facecolor": SUPERFICIE,
            "axes.facecolor": SUPERFICIE,
            "savefig.facecolor": SUPERFICIE,
            "axes.edgecolor": GRADE,
            "axes.labelcolor": TINTA_2,
            "axes.titlecolor": TINTA,
            "axes.titlesize": 11,
            "axes.titleweight": "bold",
            "axes.labelsize": 9,
            "axes.grid": True,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "grid.color": GRADE,
            "grid.linewidth": 0.7,
            "text.color": TINTA,
            "xtick.color": TINTA_2,
            "ytick.color": TINTA_2,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "legend.fontsize": 8,
            "legend.frameon": False,
            "lines.linewidth": 1.6,
            "figure.dpi": 130,
            "savefig.dpi": 160,
            "savefig.bbox": "tight",
            "font.size": 9,
        }
    )


def _salvar(fig, pasta: str, nome: str) -> str:
    caminho = os.path.join(pasta, f"{nome}.png")
    fig.savefig(caminho)
    plt.close(fig)
    return caminho


def _blocos(mascara: np.ndarray) -> list[tuple[int, int]]:
    """Pares (inicio, fim) posicionais de cada trecho contiguo de ``True``."""
    if not mascara.any():
        return []
    bordas = np.diff(mascara.astype(np.int8))
    inicios = list(np.flatnonzero(bordas == 1) + 1)
    fins = list(np.flatnonzero(bordas == -1))
    if mascara[0]:
        inicios.insert(0, 0)
    if mascara[-1]:
        fins.append(len(mascara) - 1)
    return list(zip(inicios, fins))


def _faixas_regime(ax, g: pd.DataFrame) -> None:
    """Pinta o fundo do eixo conforme o regime, como contexto recessivo."""
    troca = g["regime"].ne(g["regime"].shift()).to_numpy()
    inicios = np.flatnonzero(troca)
    for i, ini in enumerate(inicios):
        fim = inicios[i + 1] if i + 1 < len(inicios) else len(g) - 1
        ax.axvspan(
            g["ts"].iloc[ini],
            g["ts"].iloc[fim],
            color=COR_REGIME[g["regime"].iloc[ini]],
            alpha=0.10,
            linewidth=0,
        )


# ═════════════════════════════════════════════════════════════════════════════
# BLOCO 1 -- ANALISE EXPLORATORIA
# ═════════════════════════════════════════════════════════════════════════════

def fig_regimes_temporal(hist: pd.DataFrame, pasta: str) -> str:
    """Historico completo com os regimes ao fundo. Dois paineis, um eixo cada."""
    fig, axes = plt.subplots(2, 1, figsize=(11, 5.6), sharex=True)
    g = hist[hist.ativo == "MOTOR-01"].sort_values("ts")

    _faixas_regime(axes[0], g)
    axes[0].plot(g.ts, g.v_rms, color=AZUL, linewidth=0.9)
    axes[0].set_ylabel("v-RMS [mm/s]")
    axes[0].set_title(
        "MOTOR-01 — 3 h 57 min de histórico: cinco acionamentos entre períodos parado"
    )

    _faixas_regime(axes[1], g)
    axes[1].plot(g.ts, g.temp_c, color=LARANJA, linewidth=1.4)
    axes[1].set_ylabel("Temperatura [°C]")
    axes[1].set_xlabel("19/05/2026")
    # Ancora a anotacao no PICO termico, que acontece ~8 min depois do fim da
    # corrida (14:00:45 -> 14:08:51; a carcaca sobe de 38 para 46 C).
    pos_pico = g.temp_c.idxmax()
    axes[1].annotate(
        "pico térmico 8 min APÓS o fim da corrida:\n"
        "a carcaça sobe de 38 para 46 °C sem ventilação",
        xy=(g.ts.loc[pos_pico], g.temp_c.loc[pos_pico]),
        xytext=(-40, -62),
        textcoords="offset points",
        fontsize=8,
        color=TINTA_2,
        ha="right",
        arrowprops={"arrowstyle": "->", "color": TINTA_2, "linewidth": 0.8},
    )

    axes[0].legend(
        handles=[
            Line2D([], [], color=c, alpha=0.35, linewidth=8, label=r.capitalize())
            for r, c in COR_REGIME.items()
        ],
        ncol=3,
        loc="upper left",
    )
    fig.tight_layout()
    return _salvar(fig, pasta, "eda_01_regimes_temporal")


def fig_distribuicao_vrms(hist: pd.DataFrame, pasta: str) -> str:
    """Bimodalidade do v-RMS e as fronteiras de regime escolhidas."""
    fig, ax = plt.subplots(figsize=(8, 3.8))
    v = hist.v_rms.clip(lower=0.02)
    ax.hist(np.log10(v), bins=90, color=AZUL, alpha=0.85, edgecolor="none")

    for x, rot in [(LIMIAR_PARADO, "0,30 mm/s"), (LIMIAR_OPERACAO, "2,00 mm/s")]:
        ax.axvline(np.log10(x), color=TINTA, linestyle="--", linewidth=1.1)
        ax.text(
            np.log10(x), ax.get_ylim()[1] * 0.94, f"  {rot}",
            fontsize=8, color=TINTA, va="top",
        )

    ticks = [0.03, 0.1, 0.3, 1, 3, 8]
    ax.set_xticks(np.log10(ticks))
    ax.set_xticklabels([str(t).replace(".", ",") for t in ticks])
    ax.set_xlabel("v-RMS [mm/s] — escala logarítmica")
    ax.set_ylabel("Leituras")
    ax.set_title("Duas populações separadas por uma ordem de grandeza")
    ax.text(
        np.log10(0.045), ax.get_ylim()[1] * 0.55, "motor parado\n0,049 mm/s",
        fontsize=8, color=TINTA_2, ha="center",
    )
    ax.text(
        np.log10(6.5), ax.get_ylim()[1] * 0.55, "em regime\n6,50 mm/s",
        fontsize=8, color=TINTA_2, ha="center",
    )
    fig.tight_layout()
    return _salvar(fig, pasta, "eda_02_distribuicao_vrms")


def fig_perfil_regimes(hist: pd.DataFrame, pasta: str) -> str:
    """Os quatro canais brutos, por regime. Facetado -- nunca eixo duplo."""
    canais = [
        ("v_rms", "v-RMS [mm/s]"),
        ("a_rms", "a-RMS [g]"),
        ("a_peak", "a-Peak [g]"),
        ("temp_c", "Temperatura [°C]"),
    ]
    ordem = ["PARADO", "TRANSIENTE", "OPERACAO"]
    fig, axes = plt.subplots(1, 4, figsize=(12, 3.4))

    for ax, (col, rotulo) in zip(axes, canais):
        dados = [hist.loc[hist.regime == r, col].dropna().to_numpy() for r in ordem]
        bp = ax.boxplot(
            dados, patch_artist=True, widths=0.55, showfliers=False,
            medianprops={"color": TINTA, "linewidth": 1.4},
            whiskerprops={"color": TINTA_2}, capprops={"color": TINTA_2},
            boxprops={"linewidth": 0},
        )
        for caixa, r in zip(bp["boxes"], ordem):
            caixa.set_facecolor(COR_REGIME[r])
            caixa.set_alpha(0.85)
        ax.set_xticklabels(["Parado", "Transiente", "Operação"], rotation=20)
        ax.set_title(rotulo, fontsize=9.5)

    fig.suptitle(
        "Perfil dos sensores por regime operacional — a base do baseline",
        fontsize=11, fontweight="bold", y=1.04,
    )
    fig.tight_layout()
    return _salvar(fig, pasta, "eda_03_perfil_regimes")


def fig_correlacoes(hist: pd.DataFrame, pasta: str) -> str:
    """Correlacao entre canais em regime -- justifica o gargalo do autoencoder."""
    cols = ["v_rms", "a_rms", "a_peak", "temp_c", "crest"]
    rot = ["v-RMS", "a-RMS", "a-Peak", "Temp.", "Crest"]
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 4))

    for ax, regime in zip(axes, ["OPERACAO", "PARADO"]):
        m = hist.loc[hist.regime == regime, cols].corr()
        im = ax.imshow(m, cmap="RdBu_r", vmin=-1, vmax=1)
        ax.set_xticks(range(len(cols)), rot, rotation=45, ha="right")
        ax.set_yticks(range(len(cols)), rot)
        ax.set_title(f"Regime {regime.capitalize()}", fontsize=9.5)
        ax.grid(False)
        for i in range(len(cols)):
            for j in range(len(cols)):
                v = m.iloc[i, j]
                ax.text(
                    j, i, f"{v:.2f}".replace(".", ","), ha="center", va="center",
                    fontsize=7.5, color="white" if abs(v) > 0.55 else TINTA,
                )
    fig.colorbar(im, ax=axes, shrink=0.75, label="Correlação de Pearson")
    fig.suptitle(
        "Em regime os canais de vibração são quase colineares",
        fontsize=11, fontweight="bold", x=0.44,
    )
    return _salvar(fig, pasta, "eda_04_correlacoes")


def fig_crest(hist: pd.DataFrame, pasta: str) -> str:
    """Fator de crest em regime -- o canal recuperado do payload PDI."""
    fig, ax = plt.subplots(figsize=(8, 3.6))
    op = hist[(hist.regime == "OPERACAO") & (hist.crest > 0)]

    for cor, ativo in zip((AZUL, LARANJA), sorted(op.ativo.unique())):
        s = op.loc[op.ativo == ativo, "crest"]
        ax.hist(s, bins=60, range=(0, 10), histtype="step", linewidth=1.8,
                color=cor, label=f"{ativo} (mediana {s.median():.2f})".replace(".", ","))

    ax.axvspan(3.0, 4.0, color=AGUA, alpha=0.13, linewidth=0)
    ax.text(3.5, ax.get_ylim()[1] * 0.9, "faixa saudável\n3–4", fontsize=8,
            color=TINTA_2, ha="center", va="top")
    ax.set_xlabel("Fator de crest (a-Peak / a-RMS)")
    ax.set_ylabel("Leituras")
    ax.set_title("Fator de crest em regime — assinatura de máquina rotativa sadia")
    ax.legend()
    fig.tight_layout()
    return _salvar(fig, pasta, "eda_05_fator_crest")


def fig_apeak_latch(hist: pd.DataFrame, pasta: str) -> str:
    """Comportamento latched do canal a-Peak (atualiza a cada ~9 s)."""
    g = hist[(hist.ativo == "MOTOR-01") & (hist.regime == "OPERACAO")].sort_values("ts")
    g = g.iloc[:130]
    t = (g.ts - g.ts.iloc[0]).dt.total_seconds()

    fig, ax = plt.subplots(figsize=(9, 3.4))
    ax.step(t, g.a_peak, where="post", color=AZUL, linewidth=1.8,
            label="a-Peak — atualiza a cada ~9 s")
    ax.plot(t, g.a_rms, color=LARANJA, linewidth=1.4,
            label="a-RMS — atualiza a cada ~0,6 s")
    ax.set_xlabel("Tempo dentro da corrida [s]")
    ax.set_ylabel("Aceleração [g]")
    ax.set_title("O canal a-Peak é latched — exige tratamento próprio no ETL")
    ax.legend(loc="center right")
    fig.tight_layout()
    return _salvar(fig, pasta, "eda_06_apeak_latch")


def fig_corrida_longa(hist: pd.DataFrame, pasta: str) -> str:
    """A corrida de 15,7 min: o unico trecho de regime plenamente estabelecido."""
    g = hist[(hist.ativo == "MOTOR-01")].sort_values("ts")
    g = g[(g.ts >= pd.Timestamp("2026-05-19 13:44:00"))
          & (g.ts <= pd.Timestamp("2026-05-19 14:03:00"))]
    t = (g.ts - g.ts.iloc[0]).dt.total_seconds() / 60

    fig, axes = plt.subplots(2, 1, figsize=(9.5, 5), sharex=True)
    axes[0].plot(t, g.v_rms, color=AZUL, linewidth=1.0)
    axes[0].set_ylabel("v-RMS [mm/s]")
    axes[0].set_title("Corrida de 15,7 min — o platô assenta enquanto o motor aquece")
    axes[0].annotate(
        "7,0 → 6,4 mm/s: a viscosidade do lubrificante\ncai conforme a temperatura sobe",
        xy=(8, 6.6), xytext=(3.0, 3.4), fontsize=8, color=TINTA_2,
        arrowprops={"arrowstyle": "->", "color": TINTA_2, "linewidth": 0.8},
    )
    axes[1].plot(t, g.temp_c, color=LARANJA, linewidth=1.6)
    axes[1].set_ylabel("Temperatura [°C]")
    axes[1].set_xlabel("Tempo desde a partida [min]")
    fig.tight_layout()
    return _salvar(fig, pasta, "eda_07_corrida_longa")


# ═════════════════════════════════════════════════════════════════════════════
# BLOCO 2 -- MODELO E AVALIACAO
# ═════════════════════════════════════════════════════════════════════════════

def fig_treino_autoencoder(detector, pasta: str) -> str:
    """Curvas de perda do autoencoder, uma faceta por modelo treinado."""
    hist = {k: v for k, v in detector.historico_treino.items() if v}
    if not hist:
        return ""
    n = len(hist)
    fig, axes = plt.subplots(1, n, figsize=(2.6 * n, 3.0), sharey=True)
    axes = np.atleast_1d(axes)

    for ax, (chave, h) in zip(axes, sorted(hist.items())):
        tr = [x[0] for x in h]
        va = [x[1] for x in h]
        ax.plot(tr, color=AZUL, label="treino")
        ax.plot(va, color=LARANJA, label="validação")
        ax.set_yscale("log")
        ax.set_title(chave.replace("|", "\n"), fontsize=8)
        ax.set_xlabel("época")
    axes[0].set_ylabel("MSE (escala log)")
    axes[0].legend()
    fig.suptitle("Autoencoder — convergência com parada antecipada",
                 fontsize=11, fontweight="bold", y=1.05)
    fig.tight_layout()
    return _salvar(fig, pasta, "modelo_01_treino_autoencoder")


def fig_distribuicao_scores(aval: pd.DataFrame, col: str, pasta: str) -> str:
    """Score do normal contra o de cada modo de falha, em escala log."""
    modos = [m for m in NOME_CURTO if m in set(aval.falha)]
    fig, axes = plt.subplots(2, 3, figsize=(12, 5.6), sharex=True, sharey=True)
    normal = aval.loc[aval.anomalia == 0, col].dropna()
    lognorm = np.log10(np.clip(normal, 1e-3, None))

    for ax, modo in zip(axes.ravel(), modos):
        ax.hist(lognorm, bins=45, range=(-3, 3), color=TINTA_2, alpha=0.30,
                edgecolor="none", label="normal")
        s = aval.loc[(aval.falha == modo) & (aval.anomalia == 1), col].dropna()
        ax.hist(np.log10(np.clip(s, 1e-3, None)), bins=45, range=(-3, 3),
                color=LARANJA, alpha=0.72, edgecolor="none", label="falha injetada")
        ax.axvline(0, color=TINTA, linestyle="--", linewidth=1.1)
        ax.set_title(NOME_CURTO[modo], fontsize=9)

    for ax in axes[1]:
        ax.set_xticks([-3, -2, -1, 0, 1, 2, 3])
        ax.set_xticklabels(["0,001", "0,01", "0,1", "1", "10", "100", "1000"],
                           fontsize=7)
        ax.set_xlabel("score de anomalia")
    axes[0, 0].legend(loc="upper left")
    fig.suptitle(
        "Separação entre normal e anômalo — a linha tracejada é o limiar de alarme",
        fontsize=11, fontweight="bold", y=1.0,
    )
    fig.tight_layout()
    return _salvar(fig, pasta, "modelo_02_distribuicao_scores")


def fig_curvas_pr_roc(aval: pd.DataFrame, colunas: dict, pasta: str) -> str:
    """Curvas PR e ROC dos tres detectores, sobre a mesma particao."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2))
    y = aval.anomalia.to_numpy()

    for tipo, col in colunas.items():
        s = aval[col].to_numpy()
        ok = np.isfinite(s)
        p, r, _ = precision_recall_curve(y[ok], s[ok])
        fpr, tpr, _ = roc_curve(y[ok], s[ok])
        axes[0].plot(r, p, color=COR_MODELO[tipo], label=NOME_MODELO[tipo])
        axes[1].plot(fpr, tpr, color=COR_MODELO[tipo], label=NOME_MODELO[tipo])

    axes[0].set_xlabel("Recall")
    axes[0].set_ylabel("Precisão")
    axes[0].set_title("Curva Precisão × Recall")
    axes[1].plot([0, 1], [0, 1], color=TINTA_2, linestyle=":", linewidth=1)
    axes[1].set_xlabel("Taxa de falso positivo")
    axes[1].set_ylabel("Taxa de verdadeiro positivo")
    axes[1].set_title("Curva ROC")
    axes[0].legend(loc="lower left")
    fig.tight_layout()
    return _salvar(fig, pasta, "modelo_03_curvas_pr_roc")


def fig_curva_operacao(curvas: dict, pasta: str) -> str:
    """Recall macro em falso positivo equiparado -- a comparacao justa."""
    fig, ax = plt.subplots(figsize=(7.5, 4))
    for tipo, c in curvas.items():
        ax.plot(c.fpr_alvo * 100, c.recall_macro, marker="o", markersize=6,
                color=COR_MODELO[tipo], label=NOME_MODELO[tipo])
        ax.annotate(
            f"{c.recall_macro.iloc[0]:.2f}".replace(".", ","),
            xy=(c.fpr_alvo.iloc[0] * 100, c.recall_macro.iloc[0]),
            xytext=(4, 4), textcoords="offset points",
            fontsize=8, color=TINTA_2,
        )
    ax.set_xlabel("Falso positivo sobre a série saudável [%]")
    ax.set_ylabel("Recall macro")
    ax.set_title("Recall com o limiar reajustado ao mesmo falso positivo")
    ax.legend()
    fig.tight_layout()
    return _salvar(fig, pasta, "modelo_04_curva_operacao")


def fig_recall_heatmap(por_modo: pd.DataFrame, pasta: str) -> str:
    """Recall por modo de falha e severidade -- magnitude, rampa de um tom."""
    ordem_sev = ["incipiente", "moderada", "severa"]
    m = (
        por_modo.pivot(index="falha", columns="severidade", values="recall")
        .reindex(columns=ordem_sev)
        .reindex(index=[k for k in NOME_CURTO if k in set(por_modo.falha)])
    )
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    im = ax.imshow(m.to_numpy(), cmap=RAMPA_AZUL, vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(3), ["Incipiente", "Moderada", "Severa"])
    ax.set_yticks(range(len(m)), [NOME_CURTO[i] for i in m.index])
    ax.grid(False)
    for i in range(m.shape[0]):
        for j in range(m.shape[1]):
            v = m.iloc[i, j]
            ax.text(j, i, f"{v:.2f}".replace(".", ","), ha="center", va="center",
                    fontsize=8.5, color="white" if v > 0.55 else TINTA)
    fig.colorbar(im, ax=ax, shrink=0.8, label="Recall")
    ax.set_title("Recall por modo de falha e severidade")
    fig.tight_layout()
    return _salvar(fig, pasta, "modelo_05_recall_heatmap")


def fig_latencia(res_lat: pd.DataFrame, pasta: str) -> str:
    """Latencia de deteccao e taxa de deteccao por episodio."""
    ordem_sev = ["incipiente", "moderada", "severa"]
    modos = [k for k in NOME_CURTO if k in set(res_lat.falha)]
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.0))
    x = np.arange(len(modos))
    larg = 0.26

    for k, sev in enumerate(ordem_sev):
        sub = res_lat[res_lat.severidade == sev].set_index("falha").reindex(modos)
        axes[0].bar(x + (k - 1) * larg, sub.taxa_deteccao.fillna(0), larg,
                    color=SLOTS[k], label=sev.capitalize(), linewidth=0)
        axes[1].bar(x + (k - 1) * larg, sub.latencia_mediana_s.fillna(0), larg,
                    color=SLOTS[k], label=sev.capitalize(), linewidth=0)

    for ax, tit, rot in [
        (axes[0], "Fração de episódios detectados", "Taxa de detecção"),
        (axes[1], "Latência mediana até o alarme", "Segundos"),
    ]:
        ax.set_xticks(x, [NOME_CURTO[m] for m in modos], rotation=25, ha="right")
        ax.set_title(tit)
        ax.set_ylabel(rot)
    axes[0].set_ylim(0, 1.05)
    axes[0].legend(ncol=3, loc="lower right")
    fig.tight_layout()
    return _salvar(fig, pasta, "modelo_06_latencia")


def fig_series_anomalias(bancada: pd.DataFrame, col: str, pasta: str) -> str:
    """Serie temporal de cada modo com os episodios injetados destacados."""
    modos = [m for m in NOME_CURTO if m in set(bancada.falha)]
    fig, axes = plt.subplots(3, 2, figsize=(12.5, 8.0), sharex=True, sharey=True)

    # A janela de tempo vem do cenario de CONTROLE, não de cada cenário: em F6
    # o motor para, o regime deixa de ser OPERACAO, e filtrar por regime
    # esvaziaria justamente o painel que mostra o efeito mais interessante.
    # Fixar a janela pelo controle deixa os seis painéis comparáveis.
    ctrl = bancada[(bancada.cenario == "NORMAL") & (bancada.ativo == "MOTOR-01")
                   & (bancada.regime == "OPERACAO")]
    if ctrl.empty:
        return ""
    maior = ctrl.bloco.value_counts().idxmax()
    janela = ctrl[ctrl.bloco == maior]
    t0, t1 = janela.ts.min(), janela.ts.max()

    for ax, modo in zip(axes.ravel(), modos):
        # O eixo é o índice amostral dentro dessa janela, não o relógio: a
        # partição de teste é fragmentada e ligar os pontos pelo horário criaria
        # segmentos diagonais atravessando horas de motor desligado.
        cen = bancada[(bancada.falha == modo) & (bancada.severidade == "severa")
                      & (bancada.repeticao == 0) & (bancada.ativo == "MOTOR-01")
                      & (bancada.ts >= t0) & (bancada.ts <= t1)]
        if cen.empty:
            continue
        cen = cen.sort_values("ts").reset_index(drop=True)

        s = cen[col].clip(lower=1e-3)
        x = np.arange(len(cen))

        # Faixas sombreadas onde a falha foi de fato injetada.
        for ini, fim in _blocos(cen.anomalia.to_numpy() == 1):
            ax.axvspan(ini, fim, color=LARANJA, alpha=0.16, linewidth=0)

        ax.plot(x, s, color=TINTA_2, linewidth=0.9)
        alvo = (cen.anomalia == 1).to_numpy()
        ax.scatter(x[alvo], s[alvo], s=5, color=LARANJA, zorder=3)
        ax.axhline(1.0, color=TINTA, linestyle="--", linewidth=1.1)
        ax.set_yscale("log")
        ax.set_title(NOME_CURTO[modo], fontsize=9)

    for ax in axes[:, 0]:
        ax.set_ylabel("score (log)")
    for ax in axes[-1]:
        ax.set_xlabel("Leitura dentro do bloco de operação")

    axes[0, 0].legend(
        handles=[
            Line2D([], [], color=LARANJA, alpha=0.5, linewidth=8,
                   label="janela com falha injetada"),
            Line2D([], [], color=TINTA, linestyle="--", linewidth=1.1,
                   label="limiar de alarme"),
        ],
        loc="lower center", fontsize=7.5, ncol=2,
    )
    fig.suptitle(
        "Score ao longo do bloco de operação — severidade severa, MOTOR-01",
        fontsize=11, fontweight="bold", y=1.0,
    )
    fig.tight_layout()
    return _salvar(fig, pasta, "modelo_07_series_anomalias")


def fig_atribuicao(bancada: pd.DataFrame, z: pd.DataFrame, pasta: str) -> str:
    """Qual feature denuncia cada modo -- validacao da assinatura fisica."""
    modos = [m for m in NOME_CURTO if m in set(bancada.falha)]
    m = pd.DataFrame(
        {
            modo: z.loc[bancada.index[(bancada.falha == modo)
                                      & (bancada.anomalia == 1)], FEATURES]
            .abs().mean()
            for modo in modos
        }
    ).T

    fig, ax = plt.subplots(figsize=(11, 3.8))
    im = ax.imshow(np.log10(m.to_numpy() + 1), cmap=RAMPA_AZUL, aspect="auto")
    ax.set_xticks(range(len(FEATURES)), FEATURES, rotation=45, ha="right", fontsize=7.5)
    ax.set_yticks(range(len(modos)), [NOME_CURTO[i] for i in m.index], fontsize=8)
    ax.grid(False)
    for i in range(m.shape[0]):
        j = int(np.argmax(m.iloc[i].to_numpy()))
        ax.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, fill=False,
                                   edgecolor=LARANJA, linewidth=2.2))
    fig.colorbar(im, ax=ax, shrink=0.85, label="log₁₀(1 + |z| médio)")
    ax.set_title("Feature mais desviante em cada modo (destaque laranja)")
    fig.tight_layout()
    return _salvar(fig, pasta, "modelo_08_atribuicao")


def fig_api_stream(api: pd.DataFrame, col: str, pasta: str) -> str:
    """Verificacao no stream da API, tres meses depois do treino."""
    fig, axes = plt.subplots(2, 1, figsize=(9.5, 4.6), sharex=True)
    for cor, ativo in zip((AZUL, LARANJA), sorted(api.ativo.unique())):
        g = api[api.ativo == ativo].sort_values("ts")
        axes[0].plot(g.ts, g.v_rms, marker="o", markersize=3.5, color=cor, label=ativo)
        axes[1].plot(g.ts, g[col], marker="o", markersize=3.5, color=cor, label=ativo)

    axes[0].set_ylabel("v-RMS [mm/s]")
    axes[0].set_title("Coletas da API — 25 a 26/08/2026, três meses após o treino")
    axes[1].axhline(1.0, color=TINTA, linestyle="--", linewidth=1.1)
    axes[1].text(api.ts.min(), 1.05, " limiar de alarme", fontsize=8, color=TINTA)
    axes[1].set_ylabel("score de anomalia")
    axes[1].set_xlabel("Data")
    axes[0].legend(ncol=2)
    fig.tight_layout()
    return _salvar(fig, pasta, "modelo_09_api_stream")


def fig_ranking_ativos(rank: pd.DataFrame, pasta: str) -> str:
    """Ranking de ativos por desvio -- entregavel 8."""
    d = rank[rank.regime.isin(["OPERACAO", "PARADO"])].copy()
    d["rotulo"] = d.ativo + " · " + d.regime.str.capitalize()
    d = d.sort_values("score_p95")

    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    ax.barh(d.rotulo, d.score_p95, color=AZUL, height=0.62, linewidth=0)
    ax.axvline(1.0, color=TINTA, linestyle="--", linewidth=1.1)
    for y, v in enumerate(d.score_p95):
        ax.text(v, y, f" {v:.2f}".replace(".", ","), va="center", fontsize=8,
                color=TINTA_2)
    ax.set_xlabel("Score no percentil 95")
    ax.set_title("Ranking de ativos por desvio acumulado")
    fig.tight_layout()
    return _salvar(fig, pasta, "modelo_10_ranking_ativos")


# ═════════════════════════════════════════════════════════════════════════════

def gerar_todas(contexto: dict, pasta: str) -> list[str]:
    """Gera todas as figuras a partir do contexto produzido pelo pipeline."""
    aplicar_estilo()
    os.makedirs(pasta, exist_ok=True)
    c, feitas = contexto, []

    for chamada in (
        lambda: fig_regimes_temporal(c["hist"], pasta),
        lambda: fig_distribuicao_vrms(c["hist"], pasta),
        lambda: fig_perfil_regimes(c["hist"], pasta),
        lambda: fig_correlacoes(c["hist"], pasta),
        lambda: fig_crest(c["hist"], pasta),
        lambda: fig_apeak_latch(c["hist"], pasta),
        lambda: fig_corrida_longa(c["hist"], pasta),
        lambda: fig_treino_autoencoder(c["detector"], pasta),
        lambda: fig_distribuicao_scores(c["aval"], c["col"], pasta),
        lambda: fig_curvas_pr_roc(c["aval"], c["colunas"], pasta),
        lambda: fig_curva_operacao(c["curvas"], pasta),
        lambda: fig_recall_heatmap(c["por_modo"], pasta),
        lambda: fig_latencia(c["res_lat"], pasta),
        lambda: fig_series_anomalias(c["bancada"], c["col"], pasta),
        lambda: fig_atribuicao(c["bancada"], c["z"], pasta),
        lambda: fig_api_stream(c["api"], "score", pasta),
        lambda: fig_ranking_ativos(c["rank"], pasta),
    ):
        try:
            caminho = chamada()
            if caminho:
                feitas.append(caminho)
        except Exception as erro:  # uma figura quebrada nao derruba o pipeline
            print(f"  [figura] falhou: {type(erro).__name__}: {erro}")
    return feitas
