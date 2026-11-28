"""
forzy_avaliacao.py
==================
Sprint 3 - Forzy Promon | Motor WEG W22 3cv | FIAP IA 2025

Metricas de avaliacao do detector de anomalias (entregavel 7).

O que se mede aqui, e por que
-----------------------------
Como a bancada de injecao fornece rotulos, e possivel usar as metricas
supervisionadas classicas. Mas nem todas fazem sentido neste problema:

* **Acuracia e inutil.** A classe normal domina; um detector que nunca alarma
  ja acerta a maioria das amostras. Nao e reportada como metrica principal.
* **PR-AUC e a metrica primaria**, nao ROC-AUC. Com forte desbalanceamento, a
  ROC fica otimista porque o eixo de falso positivo e diluido pelo tamanho da
  classe negativa. A PR-AUC olha diretamente o que interessa a manutencao:
  entre os pontos que o sistema alarmou, quantos eram falha de verdade.
* **Recall por modo e por severidade** importa mais que o recall agregado. Um
  detector que acha 100% das falhas severas e 0% das incipientes tem recall
  agregado razoavel e valor preditivo nulo -- a manutencao preditiva vive
  justamente da deteccao na fase incipiente.
* **Latencia de deteccao** e a metrica que a Forzy realmente compra: quantos
  segundos depois do inicio do desvio o sistema alarmou.
* **Taxa de falso alarme** e medida sobre o cenario de controle, em alarmes por
  hora de operacao -- unidade que o time de manutencao entende, ao contrario de
  uma taxa por amostra.

Autores (Grupo):
    Paulo Gabriel Pessoa da Silva      - RM 566446
    Matheus Cardoso Gomes              - RM 564898
    Caique Signorelli e Sousa Salerno  - RM 563621
    Lucas Fuliaro Gambini              - RM 564750
    William Stahl Sanches Furquim Garcia - RM 562800
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    precision_recall_fscore_support,
    roc_auc_score,
)

#: Limiar de alarme em unidades de score normalizado (percentil 99 do saudavel).
LIMIAR_ALARME = 1.0

#: Numero de amostras consecutivas acima do limiar para confirmar um alarme.
#: Filtra o disparo isolado por ruido sem atrasar significativamente a
#: deteccao: a ~1,7 leituras por segundo, 3 amostras sao menos de 2 s.
PERSISTENCIA = 3


def metricas_globais(
    y: np.ndarray, score: np.ndarray, limiar: float = LIMIAR_ALARME
) -> dict:
    """Metricas agregadas sobre a particao de avaliacao."""
    ok = np.isfinite(score)
    y, score = y[ok], score[ok]
    pred = (score >= limiar).astype(int)

    p, r, f1, _ = precision_recall_fscore_support(
        y, pred, average="binary", zero_division=0
    )
    mc = confusion_matrix(y, pred, labels=[0, 1])
    tn, fp, fn, tp = mc.ravel()

    return {
        "n": int(len(y)),
        "positivos": int(y.sum()),
        "PR_AUC": float(average_precision_score(y, score)),
        "ROC_AUC": float(roc_auc_score(y, score)),
        "precisao": float(p),
        "recall": float(r),
        "f1": float(f1),
        "especificidade": float(tn / max(tn + fp, 1)),
        "taxa_falso_positivo": float(fp / max(tn + fp, 1)),
        "VN": int(tn), "FP": int(fp), "FN": int(fn), "VP": int(tp),
    }


def limiar_para_fpr(normais: np.ndarray, fpr_alvo: float) -> float:
    """Limiar que produz ``fpr_alvo`` sobre um conjunto saudavel de referencia."""
    s = normais[np.isfinite(normais)]
    return float(np.quantile(s, 1.0 - fpr_alvo)) if len(s) else np.inf


def curva_operacao(
    aval: pd.DataFrame,
    coluna_score: str,
    fprs=(0.01, 0.02, 0.05, 0.10),
) -> pd.DataFrame:
    """Recall macro em FPR EQUIPARADO -- a comparacao justa entre modelos.

    Comparar dois detectores pelo recall no limiar nominal de cada um nao diz
    nada: um modelo pode parecer melhor apenas por alarmar mais. Aqui o limiar
    de cada modelo e reajustado ate que todos produzam o MESMO falso positivo
    sobre a serie saudavel de controle, e so entao os recalls sao comparados.

    Serve tambem para escolher o ponto de operacao: a tabela mostra quanto de
    deteccao se ganha ao aceitar cada nivel de falso alarme.
    """
    normais = aval.loc[aval.anomalia == 0, coluna_score].to_numpy()
    linhas = []
    for fpr in fprs:
        limiar = limiar_para_fpr(normais, fpr)
        cel = metricas_por_modo(aval, coluna_score, limiar)
        linhas.append(
            {
                "fpr_alvo": fpr,
                "limiar": round(limiar, 3),
                "recall_macro": round(float(cel["recall"].mean()), 4),
                "recall_incipiente": round(
                    float(cel.loc[cel.severidade == "incipiente", "recall"].mean()), 4
                ),
                "recall_moderada": round(
                    float(cel.loc[cel.severidade == "moderada", "recall"].mean()), 4
                ),
                "recall_severa": round(
                    float(cel.loc[cel.severidade == "severa", "recall"].mean()), 4
                ),
            }
        )
    return pd.DataFrame(linhas)


def metricas_macro(
    aval: pd.DataFrame, coluna_score: str, limiar: float = LIMIAR_ALARME
) -> dict:
    """Metrica PRINCIPAL: media macro das 18 celulas (modo x severidade).

    Por que nao usar a PR-AUC agrupada
    ----------------------------------
    A bancada gera uma copia da serie de teste para cada combinacao de modo,
    severidade e repeticao. Juntando tudo num unico pool, os positivos passam a
    ser 85% das amostras -- e a PR-AUC de um classificador aleatorio ja e igual
    a prevalencia, ou seja 0,85. Um numero como "PR-AUC = 0,98" pareceria
    excelente sendo apenas um pouco melhor que o acaso.

    A media macro resolve isso avaliando cada celula (modo x severidade)
    separadamente contra o MESMO pool de normais do cenario de controle, com
    prevalencia realista de ~24%, e so depois tirando a media. Cada modo de
    falha pesa igual, independentemente de quantas amostras gerou -- o que e o
    comportamento desejado: detectar sobreaquecimento nao vale menos do que
    detectar desbalanceamento so porque um deles rendeu menos amostras.
    """
    cel = metricas_por_modo(aval, coluna_score, limiar)
    if cel.empty:
        return {}

    normais = aval.loc[aval.anomalia == 0, coluna_score].to_numpy()
    normais = normais[np.isfinite(normais)]
    n_pos = len(aval[aval.anomalia == 1])

    return {
        "PR_AUC_macro": float(cel["PR_AUC"].mean()),
        "ROC_AUC_macro": float(cel["ROC_AUC"].mean()),
        "recall_macro": float(cel["recall"].mean()),
        "recall_incipiente": float(
            cel.loc[cel.severidade == "incipiente", "recall"].mean()
        ),
        "recall_severa": float(cel.loc[cel.severidade == "severa", "recall"].mean()),
        "taxa_falso_positivo": float((normais >= limiar).mean()),
        "prevalencia_por_celula": round(
            float(cel["amostras"].mean() / (cel["amostras"].mean() + len(normais))), 3
        ),
        "celulas": int(len(cel)),
        "n_normais": int(len(normais)),
        "n_anomalos": int(n_pos),
    }


def metricas_por_modo(
    aval: pd.DataFrame, coluna_score: str, limiar: float = LIMIAR_ALARME
) -> pd.DataFrame:
    """Recall por modo de falha e severidade, contra o mesmo pool de normais.

    Cada linha responde: "com o limiar calibrado em 1% de falso positivo, que
    fracao das amostras deste modo, nesta severidade, o sistema pegou?"
    """
    normais = aval[aval.anomalia == 0]
    linhas = []

    for (modo, sev), g in aval[aval.anomalia == 1].groupby(
        ["falha", "severidade"], sort=False
    ):
        s_pos = g[coluna_score].to_numpy()
        s_neg = normais[coluna_score].to_numpy()
        s_pos, s_neg = s_pos[np.isfinite(s_pos)], s_neg[np.isfinite(s_neg)]
        if not len(s_pos) or not len(s_neg):
            continue

        y = np.r_[np.ones(len(s_pos)), np.zeros(len(s_neg))]
        s = np.r_[s_pos, s_neg]
        linhas.append(
            {
                "falha": modo,
                "severidade": sev,
                "amostras": len(s_pos),
                "recall": float((s_pos >= limiar).mean()),
                "PR_AUC": float(average_precision_score(y, s)),
                "ROC_AUC": float(roc_auc_score(y, s)),
                "score_mediano": float(np.median(s_pos)),
            }
        )
    return pd.DataFrame(linhas)


def _primeiro_alarme(mascara: np.ndarray, persistencia: int) -> int | None:
    """Indice do primeiro ponto de uma sequencia de ``persistencia`` alarmes."""
    if len(mascara) < persistencia:
        return None
    janela = np.convolve(mascara.astype(int), np.ones(persistencia, int), "valid")
    hits = np.flatnonzero(janela == persistencia)
    return int(hits[0]) if len(hits) else None


def latencia_por_episodio(
    bancada: pd.DataFrame,
    coluna_score: str,
    limiar: float = LIMIAR_ALARME,
    persistencia: int = PERSISTENCIA,
) -> pd.DataFrame:
    """Tempo entre o inicio de cada episodio injetado e a confirmacao do alarme.

    Um episodio conta como DETECTADO quando ``persistencia`` amostras seguidas
    ficam acima do limiar. Episodios nunca detectados entram com latencia NaN e
    ``detectado = False``, para nao enviesar a media da latencia com o
    sobrevivente -- a taxa de deteccao e reportada ao lado.
    """
    alvo = bancada[bancada.anomalia == 1]
    linhas = []

    for (cenario, ativo, ep), g in alvo.groupby(
        ["cenario", "ativo", "episodio"], sort=False
    ):
        g = g.sort_values("ts")
        s = g[coluna_score].to_numpy()
        idx = _primeiro_alarme(np.nan_to_num(s, nan=-np.inf) >= limiar, persistencia)
        t = (g["ts"] - g["ts"].iloc[0]).dt.total_seconds().to_numpy()

        linhas.append(
            {
                "cenario": cenario,
                "falha": g["falha"].iloc[0],
                "severidade": g["severidade"].iloc[0],
                "ativo": ativo,
                "episodio": ep,
                "duracao_s": float(t[-1]),
                "detectado": idx is not None,
                "latencia_s": float(t[idx]) if idx is not None else np.nan,
                "score_max": float(np.nanmax(s)) if np.isfinite(s).any() else np.nan,
            }
        )
    return pd.DataFrame(linhas)


def resumo_latencia(lat: pd.DataFrame) -> pd.DataFrame:
    """Agrega a latencia por modo e severidade."""
    return (
        lat.groupby(["falha", "severidade"])
        .agg(
            episodios=("detectado", "size"),
            taxa_deteccao=("detectado", "mean"),
            latencia_mediana_s=("latencia_s", "median"),
            latencia_p90_s=("latencia_s", lambda s: s.quantile(0.90)),
            score_max_mediano=("score_max", "median"),
        )
        .round(3)
        .reset_index()
    )


def falso_alarme_por_hora(
    controle: pd.DataFrame,
    coluna_score: str,
    limiar: float = LIMIAR_ALARME,
    persistencia: int = PERSISTENCIA,
) -> pd.DataFrame:
    """Alarmes por hora sobre a serie saudavel de controle.

    Conta EVENTOS, nao amostras: uma rajada contigua acima do limiar e um unico
    alarme, porque e assim que o operador a percebe. A taxa por amostra
    superestima o incomodo real do sistema.
    """
    linhas = []
    for (ativo, regime), g in controle.groupby(["ativo", "regime"], sort=False):
        g = g.sort_values("ts")
        s = np.nan_to_num(g[coluna_score].to_numpy(), nan=-np.inf)
        acima = s >= limiar

        # Eventos = inicios de rajadas com pelo menos `persistencia` amostras.
        eventos, corrida = 0, 0
        for v in acima:
            corrida = corrida + 1 if v else 0
            if corrida == persistencia:
                eventos += 1
        horas = (g["ts"].iloc[-1] - g["ts"].iloc[0]).total_seconds() / 3600.0

        linhas.append(
            {
                "ativo": ativo,
                "regime": regime,
                "amostras": len(g),
                "horas": round(horas, 3),
                "amostras_acima": int(acima.sum()),
                "taxa_amostral": round(float(acima.mean()), 4),
                "alarmes": eventos,
                "alarmes_por_hora": round(eventos / horas, 2) if horas > 0 else np.nan,
            }
        )
    return pd.DataFrame(linhas)


def ranking_ativos(
    bancada: pd.DataFrame, coluna_score: str, limiar: float = LIMIAR_ALARME
) -> pd.DataFrame:
    """Ranking de ativos por desvio acumulado -- entregavel 8."""
    d = bancada[bancada.anomalia >= 0]
    return (
        d.groupby(["ativo", "regime"])
        .agg(
            amostras=(coluna_score, "size"),
            score_mediano=(coluna_score, "median"),
            score_p95=(coluna_score, lambda s: s.quantile(0.95)),
            score_max=(coluna_score, "max"),
            frac_acima_limiar=(coluna_score, lambda s: (s >= limiar).mean()),
        )
        .round(3)
        .reset_index()
        .sort_values("score_p95", ascending=False)
    )


def sensores_responsaveis(
    bancada: pd.DataFrame, atribuicoes: pd.DataFrame, features: list[str]
) -> pd.DataFrame:
    """Feature mais desviante em cada modo de falha -- entregavel 8.

    Valida se a assinatura fisica esperada de cada modo aparece de fato na
    atribuicao. Se F3 (rolamento) nao destacar o crest, ou F2 nao destacar a
    temperatura, o modelo esta acertando pelo motivo errado.
    """
    linhas = []
    for modo, g in bancada[bancada.anomalia == 1].groupby("falha", sort=False):
        z = atribuicoes.loc[g.index, features].abs().mean().sort_values(ascending=False)
        linhas.append(
            {
                "falha": modo,
                "top1": z.index[0], "z1": round(float(z.iloc[0]), 2),
                "top2": z.index[1], "z2": round(float(z.iloc[1]), 2),
                "top3": z.index[2], "z3": round(float(z.iloc[2]), 2),
            }
        )
    return pd.DataFrame(linhas)
