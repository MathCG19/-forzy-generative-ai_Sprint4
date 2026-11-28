"""
avaliar_rag.py
==============
Sprint 4 - Forzy Promon | FIAP IA 2025

Avaliacao quantitativa da recuperacao (o "R" do RAG).

O que mede
----------
1. Qualidade do ranking em 32 perguntas DENTRO do escopo, cada uma com o(s)
   documento(s) que contem a resposta, incluindo perguntas que dependem dos
   filtros de ativo e de periodo:
       Hit@1, Hit@3  -> fracao de perguntas com um documento relevante no topo
       MRR@5         -> media do inverso da posicao do primeiro relevante
   para 2 modelos de embedding x 3 modos de busca (denso, lexico, hibrido).
2. Calibracao do limiar de suficiencia: distribuicao da melhor similaridade
   densa para as perguntas dentro do escopo e para 8 perguntas FORA do escopo,
   e o limiar que maximiza a acuracia balanceada.

Ressalva importante, registrada na documentacao: as perguntas foram escritas
pela propria equipe que escreveu a base. Evitamos copiar frases dos
documentos, mas o resultado e otimista em relacao a perguntas reais de
operadores.

Uso:
    python testes/avaliar_rag.py
Saida:
    docs/evidencias/avaliacao_rag.json
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, ".."))
sys.path.insert(0, os.path.join(RAIZ, "src"))
os.environ.setdefault("HF_HUB_OFFLINE", "1")

import forzy_rag as R  # noqa: E402

MODELOS = [
    "intfloat/multilingual-e5-small",
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
]
MODOS = ["denso", "lexico", "hibrido"]

# (pergunta, filtros, documentos relevantes)
DENTRO = [
    ("Como sei se o sensor de vibração travou?", {}, ["DOC-PRC-04", "DOC-MOD-02"]),
    ("O que significa um score igual a 1 no detector?", {}, ["DOC-MOD-01"]),
    ("Por que a carcaça esquenta depois que o motor é desligado?", {}, ["DOC-ATV-01", "DOC-PRC-02", "DOC-OPR-01"]),
    ("Que rolamentos são usados nesses motores?", {}, ["DOC-ATV-01", "DOC-PRC-03"]),
    ("Posso colocar graxa no rolamento 6205-ZZ?", {}, ["DOC-PRC-03"]),
    ("Quais os limites de vibração da ISO 10816 para máquinas pequenas?", {}, ["DOC-REF-01"]),
    ("O que preciso fazer antes de abrir o motor para manutenção?", {}, ["DOC-SEG-01"]),
    ("Quem está autorizado a medir a corrente do motor?", {}, ["DOC-SEG-01", "DOC-PRC-02"]),
    ("Como um rotor desbalanceado aparece nos sinais do sensor?", {}, ["DOC-MOD-02", "DOC-PRC-01"]),
    ("O que indica um fator de crest elevado?", {}, ["DOC-PRC-03", "DOC-SEN-01", "DOC-MOD-02"]),
    ("Como reconhecer nos dados que o motor parou sem ninguém mandar?", {}, ["DOC-PRC-05", "DOC-MOD-02"]),
    ("O motor faz um zumbido mas não gira, o que pode ser?", {}, ["DOC-PRC-05"]),
    ("Por que a aceleração de pico fica em zero logo depois da partida?", {}, ["DOC-SEN-01", "DOC-PRC-04"]),
    ("Qual motor trabalha mais quente?", {}, ["DOC-ATV-01", "DOC-OPR-01", "OS-2026-033"]),
    ("Quantas leituras foram registradas no histórico de maio?", {}, ["DOC-OPR-01"]),
    ("As coletas feitas pela API em agosto mostraram algum problema?", {}, ["DOC-OPR-02"]),
    ("Em qual porta do IO-Link Master está ligado o MOTOR-02?", {}, ["DOC-ATV-01", "OS-2026-012"]),
    ("Quando foi trocado o rolamento?", {"ativo": "MOTOR-02"}, ["OS-2025-053"]),
    ("Já houve desarme da proteção térmica?", {"ativo": "MOTOR-02"}, ["OS-2025-090"]),
    ("Qual foi o problema com o capacitor?", {"ativo": "MOTOR-01"}, ["OS-2025-041"]),
    ("Que manutenções foram feitas?", {"ativo": "MOTOR-01", "inicio": "2025-01-01", "fim": "2025-12-31"},
     ["OS-2025-014", "OS-2025-041", "OS-2025-077"]),
    ("Teve problema de comunicação do sensor?", {"ativo": "MOTOR-02", "inicio": "2026-04-01", "fim": "2026-04-30"},
     ["OS-2026-024"]),
    ("Quais ordens de serviço ainda estão em aberto?", {}, ["OS-2026-075", "OS-2026-076"]),
    ("O que fazer quando a severidade for CRITICO?", {}, ["DOC-MOD-01", "DOC-SEG-01"]),
    ("Por que o alarme não toca enquanto o motor está partindo?", {}, ["DOC-MOD-01"]),
    ("Como conferir o alinhamento do acoplamento?", {}, ["DOC-PRC-01"]),
    ("Como o sistema percebe que o sensor perdeu a calibração?", {}, ["DOC-MOD-02", "DOC-PRC-04"]),
    ("Qual é a velocidade normal de aquecimento com carga?", {}, ["DOC-ATV-01", "DOC-PRC-02", "DOC-OPR-01", "DOC-MOD-02"]),
    ("O que é o regime transiente?", {}, ["DOC-MOD-01"]),
    ("O sensor consegue medir a rotação do eixo?", {}, ["DOC-ATV-01", "DOC-SEN-01"]),
    ("Como converter os bytes do payload PDI em grandezas físicas?", {}, ["DOC-SEN-01"]),
    ("Aletas sujas causam que tipo de problema?", {}, ["DOC-PRC-02", "DOC-ATV-01", "OS-2025-090"]),
]

FORA = [
    "Qual a previsão do tempo para amanhã em São Paulo?",
    "Me passe uma receita de bolo de cenoura.",
    "Como configurar uma VPN no Windows?",
    "Qual a cotação do dólar hoje?",
    "Escreva um poema sobre o mar.",
    "Qual a melhor linguagem de programação para iniciantes?",
    "Quem ganhou a última Copa do Mundo?",
    "Como funciona a injeção eletrônica de um carro?",
]


def _avaliar_modelo(modelo: str) -> dict:
    """Constroi um indice temporario com ``modelo`` e mede os tres modos."""
    tmp = tempfile.mkdtemp(prefix="forzy_rag_")
    orig = (R.MODELO_EMBEDDING, R.DIR_INDICE, R.MANIFESTO)
    R.MODELO_EMBEDDING = modelo
    R.DIR_INDICE = tmp
    R.MANIFESTO = os.path.join(tmp, "manifesto.json")
    try:
        t0 = time.time()
        R.construir_indice(verboso=False)
        rec = R.Recuperador()
        t_idx = time.time() - t0

        saida = {"modelo": modelo, "tempo_indexacao_s": round(t_idx, 1), "modos": {}}
        for modo in MODOS:
            hits1 = hits3 = rr = 0.0
            detalhes = []
            t0 = time.time()
            for pergunta, filtros, relevantes in DENTRO:
                r = rec.buscar(pergunta, k=5, modo=modo, **filtros)
                docs = [t["doc_id"] for t in r["trechos"]]
                pos = next((i for i, d in enumerate(docs) if d in relevantes), None)
                hits1 += pos == 0
                hits3 += pos is not None and pos < 3
                rr += 0 if pos is None else 1 / (pos + 1)
                detalhes.append({"pergunta": pergunta, "filtros": filtros,
                                 "relevantes": relevantes, "top5": docs,
                                 "posicao_primeiro_relevante": None if pos is None else pos + 1,
                                 "melhor_similaridade": r["melhor_similaridade"]})
            n = len(DENTRO)
            saida["modos"][modo] = {
                "hit@1": round(hits1 / n, 3), "hit@3": round(hits3 / n, 3),
                "mrr@5": round(rr / n, 3),
                "latencia_media_ms": round(1000 * (time.time() - t0) / n, 1),
                "detalhes": detalhes,
            }

        # Similaridade do melhor trecho denso: dentro x fora do escopo.
        dentro = [rec.buscar(p, k=1, modo="denso", **f)["melhor_similaridade"]
                  for p, f, _ in DENTRO]
        fora = [rec.buscar(p, k=1, modo="denso")["melhor_similaridade"] for p in FORA]
        saida["similaridade_dentro"] = dentro
        saida["similaridade_fora"] = fora
        saida["limiar"] = _calibrar(np.array(dentro), np.array(fora))
        return saida
    finally:
        R.MODELO_EMBEDDING, R.DIR_INDICE, R.MANIFESTO = orig
        shutil.rmtree(tmp, ignore_errors=True)


def _calibrar(dentro: np.ndarray, fora: np.ndarray) -> dict:
    """Limiar que maximiza a acuracia balanceada entre dentro e fora."""
    candidatos = np.unique(np.round(np.concatenate([dentro, fora]), 3))
    melhor = None
    for t in candidatos:
        tpr = float((dentro >= t).mean())
        tnr = float((fora < t).mean())
        bal = (tpr + tnr) / 2
        if melhor is None or bal > melhor["acuracia_balanceada"] + 1e-9:
            melhor = {"limiar": float(t), "acuracia_balanceada": round(bal, 3),
                      "dentro_aceitas": round(tpr, 3), "fora_rejeitadas": round(tnr, 3)}
    melhor["margem"] = round(float(dentro.min() - fora.max()), 3)
    return melhor


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    resultados = {"n_dentro": len(DENTRO), "n_fora": len(FORA), "modelos": []}
    for modelo in MODELOS:
        print(f"\n=== {modelo}")
        r = _avaliar_modelo(modelo)
        resultados["modelos"].append(r)
        for modo, m in r["modos"].items():
            print(f"  {modo:<8} hit@1={m['hit@1']:.3f}  hit@3={m['hit@3']:.3f}  "
                  f"mrr@5={m['mrr@5']:.3f}  ({m['latencia_media_ms']} ms/consulta)")
        lim = r["limiar"]
        print(f"  similaridade dentro: min={min(r['similaridade_dentro']):.3f} "
              f"mediana={np.median(r['similaridade_dentro']):.3f}")
        print(f"  similaridade fora:   max={max(r['similaridade_fora']):.3f} "
              f"mediana={np.median(r['similaridade_fora']):.3f}")
        print(f"  limiar calibrado: {lim}")

    destino = os.path.join(RAIZ, "docs", "evidencias", "avaliacao_rag.json")
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(resultados, f, ensure_ascii=False, indent=1)
    print(f"\nResultados gravados em {os.path.relpath(destino, RAIZ)}")


if __name__ == "__main__":
    main()
