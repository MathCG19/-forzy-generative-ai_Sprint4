"""
executar_pipeline.py
====================
Sprint 3 - Forzy Promon | Motor WEG W22 3cv | FIAP IA 2025

Roda o experimento inteiro de ponta a ponta e grava todos os artefatos:

    dados/processado/     tabelas intermediarias (parquet/csv)
    modelos/              detectores treinados (joblib) e resultados (json)
    figuras/              graficos usados no relatorio

Uso:
    python src/executar_pipeline.py

Tempo aproximado: 2 a 4 minutos numa maquina comum (CPU, sem GPU).
Reprodutibilidade: toda aleatoriedade usa semente 42.
"""

from __future__ import annotations

import json
import os
import time

import joblib
import numpy as np
import pandas as pd

import forzy_avaliacao as A
import forzy_etl as E
import forzy_falhas as F
import forzy_figuras as G
import forzy_modelos as M

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DADOS = os.path.join(RAIZ, "dados")
PROC = os.path.join(DADOS, "processado")
MODELOS = os.path.join(RAIZ, "modelos")
FIGURAS = os.path.join(RAIZ, "figuras")

CSV = os.path.join(DADOS, "History_32026-05-19T11-46-10-920.csv")
XLSX = os.path.join(DADOS, "forzy_data.xlsx")

MODELOS_TREINAR = ["mahalanobis", "isolation_forest", "autoencoder"]
ROTULO_MODELO = {
    "mahalanobis": "Baseline estatistico (Mahalanobis robusta)",
    "isolation_forest": "Isolation Forest",
    "autoencoder": "Autoencoder (PyTorch)",
}


def _titulo(txt: str) -> None:
    print(f"\n{'=' * 74}\n{txt}\n{'=' * 74}")


def main() -> dict:
    t0 = time.time()
    for d in (PROC, MODELOS, FIGURAS):
        os.makedirs(d, exist_ok=True)
    np.random.seed(M.SEMENTE)

    # ── 1. ETL ──────────────────────────────────────────────────────────────
    _titulo("1. CARGA E PREPARACAO DOS DADOS")
    df = E.preparar(CSV, XLSX)
    hist = df[df.origem == "historico_iolink"].reset_index(drop=True)
    api = df[df.origem == "api_forzy"].reset_index(drop=True)

    print(f"Historico IO-Link : {len(hist):>6,} leituras | "
          f"{hist.ts.min():%d/%m/%Y %H:%M} -> {hist.ts.max():%H:%M}")
    print(f"Coletas API Forzy : {len(api):>6,} leituras | "
          f"{api.ts.min():%d/%m/%Y %H:%M} -> {api.ts.max():%d/%m %H:%M}")
    print("\nDistribuicao por regime (historico):")
    print(hist.groupby(["ativo", "regime"]).size().unstack(fill_value=0).to_string())

    regimes = E.resumo_regimes(hist)
    regimes.to_csv(os.path.join(PROC, "blocos_regime.csv"), index=False)
    hist.to_parquet(os.path.join(PROC, "historico_features.parquet"), index=False)
    api.to_parquet(os.path.join(PROC, "api_features.parquet"), index=False)

    # ── 2. Divisao treino / teste ───────────────────────────────────────────
    _titulo("2. DIVISAO CRONOLOGICA TREINO / TESTE (70 / 30)")
    treino, teste = M.dividir_cronologico(hist, 0.70, por_bloco=True)
    print(f"Treino: {len(treino):,} | Teste: {len(teste):,}")
    print(treino.groupby("regime").size().rename("treino").to_frame()
          .join(teste.groupby("regime").size().rename("teste")).to_string())

    # ── 3. Bancada de falhas ────────────────────────────────────────────────
    _titulo("3. BANCADA DE INJECAO DE FALHAS (so sobre a particao de teste)")
    bancada = F.construir_bancada(teste)
    aval = F.particao_avaliacao(bancada)
    resumo_b = F.resumo_bancada(bancada)
    print(resumo_b.to_string(index=False))
    print(f"\nParticao de avaliacao: {len(aval):,} amostras "
          f"({int(aval.anomalia.sum()):,} anomalas / "
          f"{int((aval.anomalia == 0).sum()):,} normais)")
    resumo_b.to_csv(os.path.join(PROC, "resumo_bancada.csv"), index=False)

    # ── 4. Treino dos tres detectores ───────────────────────────────────────
    _titulo("4. TREINAMENTO DOS DETECTORES")
    detectores, resultados = {}, {}
    for tipo in MODELOS_TREINAR:
        ti = time.time()
        det = M.DetectorAnomalias(tipo).fit(treino)
        detectores[tipo] = det

        col = f"score_{tipo}"
        aval[col] = det.score(aval)
        bancada[col] = det.score(bancada)
        teste[col] = det.score(teste)

        ok = aval[col].notna()
        met = A.metricas_globais(
            aval.loc[ok, "anomalia"].to_numpy(), aval.loc[ok, col].to_numpy()
        )
        met.update(A.metricas_macro(aval, col))
        resultados[tipo] = met
        print(f"  {ROTULO_MODELO[tipo]:<42} "
              f"PR-AUC(macro)={met['PR_AUC_macro']:.4f}  "
              f"ROC-AUC(macro)={met['ROC_AUC_macro']:.4f}  "
              f"recall={met['recall_macro']:.3f}  "
              f"(incip.={met['recall_incipiente']:.3f})  "
              f"FPR={met['taxa_falso_positivo']:.4f}  ({time.time() - ti:.1f}s)")

    melhor = max(resultados, key=lambda t: resultados[t]["PR_AUC_macro"])
    col_melhor = f"score_{melhor}"

    # Comparacao em FALSO POSITIVO EQUIPARADO -- a unica leitura justa entre os
    # tres. No limiar nominal de cada modelo o falso positivo difere, e um
    # detector que simplesmente alarma mais parece ter recall melhor sem ser.
    print("\nRecall macro com o limiar reajustado ao MESMO falso positivo:")
    curvas = {t: A.curva_operacao(aval, f"score_{t}") for t in MODELOS_TREINAR}
    print("  " + f"{'modelo':<44}"
          + "".join(f"  r@{int(f * 100)}%FP" for f in (0.01, 0.02, 0.05, 0.10)))
    for t in MODELOS_TREINAR:
        print(f"  {ROTULO_MODELO[t]:<44}"
              + "".join(f"{v:>10.3f}" for v in curvas[t].recall_macro))
        curvas[t].to_csv(os.path.join(PROC, f"curva_operacao_{t}.csv"), index=False)

    print(f"\nMelhor por PR-AUC macro: {ROTULO_MODELO[melhor]}")

    # ── 5. Avaliacao detalhada ──────────────────────────────────────────────
    _titulo("5. AVALIACAO POR MODO DE FALHA E SEVERIDADE")
    por_modo = {t: A.metricas_por_modo(aval, f"score_{t}") for t in MODELOS_TREINAR}
    tabela = por_modo[melhor]
    print(f"[{ROTULO_MODELO[melhor]}]")
    print(tabela.round(4).to_string(index=False))
    for t, d in por_modo.items():
        d.to_csv(os.path.join(PROC, f"metricas_modo_{t}.csv"), index=False)

    _titulo("6. LATENCIA DE DETECCAO")
    lat = A.latencia_por_episodio(bancada, col_melhor)
    res_lat = A.resumo_latencia(lat)
    print(res_lat.to_string(index=False))
    lat.to_csv(os.path.join(PROC, "latencia_episodios.csv"), index=False)
    res_lat.to_csv(os.path.join(PROC, "resumo_latencia.csv"), index=False)

    _titulo("7. FALSO ALARME NA SERIE SAUDAVEL DE CONTROLE")
    controle = bancada[bancada.cenario == "NORMAL"]
    fa = {t: A.falso_alarme_por_hora(controle, f"score_{t}") for t in MODELOS_TREINAR}
    print(f"[{ROTULO_MODELO[melhor]}]")
    print(fa[melhor].to_string(index=False))
    fa[melhor].to_csv(os.path.join(PROC, "falso_alarme.csv"), index=False)

    _titulo("8. SENSORES RESPONSAVEIS POR CADA MODO DE FALHA")
    det = detectores[melhor]
    z = det.atribuicao(bancada)
    sens = A.sensores_responsaveis(bancada, z, E.FEATURES)
    print(sens.to_string(index=False))
    sens.to_csv(os.path.join(PROC, "sensores_responsaveis.csv"), index=False)

    _titulo("9. RANKING DE ATIVOS")
    rank = A.ranking_ativos(bancada, col_melhor)
    print(rank.to_string(index=False))
    rank.to_csv(os.path.join(PROC, "ranking_ativos.csv"), index=False)

    # ── 10. Sensibilidade: corte cronologico global ─────────────────────────
    _titulo("10. ANALISE DE SENSIBILIDADE (corte cronologico global)")
    tr_g, te_g = M.dividir_cronologico(hist, 0.70, por_bloco=False)
    sens_res = {}
    for tipo in MODELOS_TREINAR:
        d = M.DetectorAnomalias(tipo).fit(tr_g)
        b = F.construir_bancada(te_g)
        a = F.particao_avaliacao(b)
        a["s"] = d.score(a)
        ok = a["s"].notna()
        if ok.sum() and a.loc[ok, "anomalia"].nunique() > 1:
            m = A.metricas_macro(a, "s")
            sens_res[tipo] = m
            print(f"  {ROTULO_MODELO[tipo]:<42} "
                  f"PR-AUC(macro)={m['PR_AUC_macro']:.4f}  "
                  f"recall={m['recall_macro']:.3f}  "
                  f"FPR={m['taxa_falso_positivo']:.4f}")

    # ── 11. Verificacao no stream independente da API ───────────────────────
    _titulo("11. VERIFICACAO NO STREAM DA API (3 meses depois, dado nao visto)")
    api_s = api.copy()
    api_s["score"] = det.score(api_s)
    ok = api_s["score"].notna()
    if ok.any():
        sev = det.severidade(api_s.loc[ok, "score"])
        print(f"Amostras pontuadas: {int(ok.sum())} de {len(api_s)} "
              f"(as demais estao em regime nao alarmavel)")
        print(f"Score mediano: {api_s.loc[ok, 'score'].median():.3f} | "
              f"p95: {api_s.loc[ok, 'score'].quantile(0.95):.3f} | "
              f"max: {api_s.loc[ok, 'score'].max():.3f}")
        print(sev.value_counts().to_string())
    api_s.to_parquet(os.path.join(PROC, "api_scores.parquet"), index=False)

    # ── 12. Figuras ─────────────────────────────────────────────────────────
    _titulo("12. GERACAO DAS FIGURAS")
    figuras = G.gerar_todas(
        {
            "hist": hist, "api": api_s, "aval": aval, "bancada": bancada,
            "detector": det, "col": col_melhor, "z": z,
            "colunas": {t: f"score_{t}" for t in MODELOS_TREINAR},
            "curvas": curvas, "por_modo": por_modo[melhor],
            "res_lat": res_lat, "rank": rank,
        },
        FIGURAS,
    )
    print(f"{len(figuras)} figuras gravadas em {FIGURAS}")
    for f in figuras:
        print(f"  - {os.path.basename(f)}")

    # ── 13. Persistencia ────────────────────────────────────────────────────
    _titulo("13. GRAVACAO DOS ARTEFATOS")
    for tipo, d in detectores.items():
        if tipo == "autoencoder":
            import torch

            torch.save(
                {r: m.state_dict() for r, m in d.modelos.items()},
                os.path.join(MODELOS, "autoencoder_pesos.pt"),
            )
            aux = M.DetectorAnomalias("autoencoder")
            aux.escaladores, aux.calibracao = d.escaladores, d.calibracao
            aux.perfil_saudavel, aux.historico_treino = (
                d.perfil_saudavel, d.historico_treino
            )
            joblib.dump(aux, os.path.join(MODELOS, "detector_autoencoder.joblib"))
        else:
            joblib.dump(d, os.path.join(MODELOS, f"detector_{tipo}.joblib"))

    bancada.to_parquet(os.path.join(PROC, "bancada_scores.parquet"), index=False)
    aval.to_parquet(os.path.join(PROC, "avaliacao_scores.parquet"), index=False)
    teste.to_parquet(os.path.join(PROC, "teste_scores.parquet"), index=False)
    treino.to_parquet(os.path.join(PROC, "treino.parquet"), index=False)

    relatorio = {
        "semente": M.SEMENTE,
        "features": E.FEATURES,
        "limiar_alarme": A.LIMIAR_ALARME,
        "percentil_limiar": M.PERCENTIL_LIMIAR,
        "persistencia": A.PERSISTENCIA,
        "n_historico": int(len(hist)),
        "n_api": int(len(api)),
        "n_treino": int(len(treino)),
        "n_teste": int(len(teste)),
        "regimes_treino": treino.groupby("regime").size().to_dict(),
        "regimes_teste": teste.groupby("regime").size().to_dict(),
        "metricas": resultados,
        "curva_operacao": {t: c.to_dict("records") for t, c in curvas.items()},
        "melhor_modelo": melhor,
        "sensibilidade_corte_global": sens_res,
        "latencia": res_lat.to_dict("records"),
        "falso_alarme": fa[melhor].to_dict("records"),
        "por_modo": por_modo[melhor].to_dict("records"),
        "sensores_responsaveis": sens.to_dict("records"),
        "ranking_ativos": rank.to_dict("records"),
        "calibracao": {
            t: {r: c for r, c in d.calibracao.items()} for t, d in detectores.items()
        },
    }
    with open(os.path.join(MODELOS, "resultados.json"), "w", encoding="utf-8") as f:
        json.dump(relatorio, f, indent=2, ensure_ascii=False)

    print(f"Artefatos gravados em {MODELOS} e {PROC}")
    print(f"\nTempo total: {time.time() - t0:.1f}s")
    return relatorio


if __name__ == "__main__":
    main()
