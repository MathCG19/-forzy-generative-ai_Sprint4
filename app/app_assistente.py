"""
app_assistente.py
=================
Sprint 4 - Forzy Promon | FIAP IA 2025

Interface web do Assistente de Manutencao Forzy (Streamlit).

    streamlit run app/app_assistente.py

Abas:
    Assistente           -> chat com o LLM (RAG + function calling), com filtros
                            de ativo e periodo e painel de fontes por resposta.
    Base de conhecimento -> busca direta na documentacao, sem LLM e sem chave.
    Ativos               -> ranking de ativos e baseline, direto dos modelos.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys

import pandas as pd
import streamlit as st

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(RAIZ, "agente"))
sys.path.insert(0, os.path.join(RAIZ, "src"))

import assistente_forzy as AF  # noqa: E402

st.set_page_config(page_title="Assistente de Manutenção Forzy", page_icon="🛠️",
                   layout="wide")

EXEMPLOS = [
    "Como está o MOTOR-01 agora?",
    "O MOTOR-02 já teve problema de rolamento? O que devo observar nos dados?",
    "Se o MOTOR-01 desenvolver um defeito de rolamento, o sistema detecta? O que fazer?",
    "Quais manutenções corretivas o MOTOR-02 teve em 2025?",
    "Como verifico se o sensor de vibração travou?",
    "Qual a corrente elétrica do MOTOR-02 agora?",
]


@st.cache_resource(show_spinner="Carregando índice RAG e modelos...")
def _recursos():
    rec = AF.R.recuperador()
    AF.S3._carregar_detector()
    return rec


def _estado():
    ss = st.session_state
    ss.setdefault("mensagens", [])
    ss.setdefault("assistente", None)
    ss.setdefault("chave", os.getenv("OPENROUTER_API_KEY", ""))
    ss.setdefault("pendente", None)


def _assistente():
    ss = st.session_state
    if ss.assistente is None and ss.chave:
        ss.assistente = AF.Assistente(chave=ss.chave)
    return ss.assistente


def _tabela_fontes(fontes: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([{
        "Citada": "✔" if f.get("citada") else "",
        "Fonte": f["citacao"],
        "Descrição": f["titulo"],
        "Arquivo": f.get("arquivo") or "—",
        "Simulado": "SIMULADO" if f.get("simulado") else "real",
        "Similaridade": f.get("similaridade"),
    } for f in fontes])


def _mostrar_resposta(r: dict) -> None:
    if r.get("alerta_seguranca"):
        st.error("Alerta de segurança: a pergunta pode envolver uma prática insegura. "
                 "Intervenções dependem de avaliação e autorização do profissional responsável.")
    st.markdown(r["texto"])
    st.caption(f"{len(r['ferramentas'])} ferramenta(s) · {r['rodadas']} rodada(s) · "
               f"{r['tokens_entrada']}+{r['tokens_saida']} tokens · "
               f"US$ {r['custo_usd']:.4f} · {r['duracao_s']} s · {r['modelo']}")
    if r.get("citacoes_sem_suporte"):
        st.warning("Citações sem suporte nas ferramentas: "
                   + ", ".join(r["citacoes_sem_suporte"]))
    if r["fontes"]:
        n_cit = sum(1 for f in r["fontes"] if f.get("citada"))
        with st.expander(f"Fontes consultadas ({len(r['fontes'])}, {n_cit} citadas na resposta)"):
            st.dataframe(_tabela_fontes(r["fontes"]), hide_index=True, width="stretch")
    if r["ferramentas"]:
        with st.expander("Ferramentas executadas"):
            for c in r["ferramentas"]:
                st.markdown(f"**{c['nome']}** `{json.dumps(c['argumentos'], ensure_ascii=False)}` "
                            f"· {c['duracao_s']} s")
                st.json(c["resultado"], expanded=False)


# ─────────────────────────────────────────────────────────────────────────────

_estado()
rec = _recursos()
ss = st.session_state

with st.sidebar:
    st.header("Filtros da consulta")
    ativo = st.selectbox("Ativo", ["Todos", "MOTOR-01", "MOTOR-02"],
                         help="Restringe dados e documentos ao motor escolhido.")
    usar_periodo = st.checkbox("Filtrar período", value=False,
                               help="Aplicado ao histórico de manutenção e aos registros datados.")
    inicio = fim = None
    if usar_periodo:
        intervalo = st.date_input("Período", value=(dt.date(2025, 1, 1), dt.date(2026, 12, 31)),
                                  format="DD/MM/YYYY")
        if isinstance(intervalo, tuple) and len(intervalo) == 2:
            inicio, fim = intervalo[0].isoformat(), intervalo[1].isoformat()

    st.divider()
    st.header("Configuração")
    if not ss.chave:
        chave = st.text_input("Chave OpenRouter", type="password",
                              help="Fica só nesta sessão do navegador; não é gravada em disco.")
        if chave:
            ss.chave = chave
            st.rerun()
    else:
        st.success("Chave do OpenRouter configurada")
    st.caption(f"LLM: `{AF.MODELO_LLM}`")
    st.caption(f"Embeddings: `{rec.info['modelo_embedding']}`")
    st.caption(f"Base: {rec.info['n_documentos']} documentos · {rec.info['n_trechos']} trechos")
    if st.button("Nova conversa", width="stretch"):
        ss.mensagens = []
        if ss.assistente:
            ss.assistente.limpar()
        st.rerun()

filtros = {"ativo": None if ativo == "Todos" else ativo, "inicio": inicio, "fim": fim}

st.title("Assistente de Manutenção Forzy")
st.caption("Motores WEG W22 3 cv · sensores de vibração IO-Link · detecção de anomalias + "
           "documentação técnica (RAG). O assistente apoia a investigação; intervenções "
           "dependem de avaliação do profissional responsável.")

aba_chat, aba_docs, aba_ativos = st.tabs(["Assistente", "Base de conhecimento", "Ativos"])

# ── Aba 1: chat ──────────────────────────────────────────────────────────────
with aba_chat:
    # Containers criados antes da caixa de pergunta: tudo o que for escrito
    # neles aparece ACIMA dela, inclusive a resposta da pergunta atual.
    topo, corpo = st.container(), st.container()
    pergunta = st.chat_input("Pergunte sobre sensores, falhas, anomalias, manutenção ou procedimentos")
    pergunta = pergunta or ss.pendente
    ss.pendente = None

    if not ss.mensagens and not pergunta:
        with topo:
            st.markdown("**Exemplos de perguntas**")
            colunas = st.columns(3)
            for i, ex in enumerate(EXEMPLOS):
                if colunas[i % 3].button(ex, key=f"ex{i}", width="stretch"):
                    ss.pendente = ex
                    st.rerun()

    with corpo:
        for m in ss.mensagens:
            with st.chat_message(m["papel"]):
                if m["papel"] == "user":
                    st.markdown(m["texto"])
                    if any(m.get("filtros", {}).values()):
                        st.caption("Filtros: " + ", ".join(f"{k}={v}" for k, v in m["filtros"].items() if v))
                else:
                    _mostrar_resposta(m["resposta"])

    if pergunta:
        if not ss.chave:
            corpo.error("Configure a chave do OpenRouter na barra lateral para usar o chat. "
                        "Sem chave, use a aba Base de conhecimento.")
        else:
            ss.mensagens.append({"papel": "user", "texto": pergunta, "filtros": filtros})
            with corpo.chat_message("user"):
                st.markdown(pergunta)
                if any(filtros.values()):
                    st.caption("Filtros: " + ", ".join(f"{k}={v}" for k, v in filtros.items() if v))
            with corpo.chat_message("assistant"):
                with st.spinner("Consultando dados, modelos e documentação..."):
                    try:
                        r = _assistente().perguntar(pergunta, **filtros).para_dict()
                    except Exception as e:
                        st.error(f"Falha ao consultar o assistente: {type(e).__name__}: {e}")
                        ss.mensagens.pop()
                        st.stop()
                _mostrar_resposta(r)
            ss.mensagens.append({"papel": "assistant", "resposta": r})

# ── Aba 2: busca documental sem LLM ──────────────────────────────────────────
with aba_docs:
    st.markdown("Busca direta na base de conhecimento (sem LLM). Usa os mesmos filtros "
                "da barra lateral e o mesmo recuperador híbrido do assistente.")
    consulta = st.text_input("Buscar na documentação", placeholder="ex.: como trocar o rolamento")
    if consulta:
        r = AF.buscar_documentacao(consulta, filtros["ativo"], inicio, fim)
        if r["contexto_suficiente"]:
            st.success(f"Contexto suficiente (melhor similaridade {r['melhor_similaridade']})")
        else:
            st.warning(f"Pouca correspondência (melhor similaridade {r['melhor_similaridade']} "
                       f"< limiar {r.get('limiar_suficiencia')}). Os trechos abaixo podem não responder.")
        for t in r["trechos"]:
            selo = " · :orange[SIMULADO]" if t["simulado"] else ""
            with st.expander(f"{t['citacao']} — {t['titulo']}{selo}"):
                st.caption(f"{t['fonte']} · similaridade {t['similaridade']}"
                           + (f" · período {t['periodo'][0]} a {t['periodo'][1]}" if t["periodo"] else ""))
                st.markdown(t["texto"])

# ── Aba 3: visão dos ativos ──────────────────────────────────────────────────
with aba_ativos:
    st.markdown("Saída direta do detector de anomalias (Sprint 3) sobre o histórico real "
                "de 19/05/2026. Score 1,0 = percentil 99 do comportamento saudável do ativo.")
    rk = AF.S3.ranking_ativos()
    if "ranking" in rk:
        st.dataframe(pd.DataFrame(rk["ranking"]), hide_index=True, width="stretch")
    c1, c2 = st.columns(2)
    for col, a in zip((c1, c2), ("MOTOR-01", "MOTOR-02")):
        with col:
            st.subheader(a)
            b = AF.S3.consultar_baseline(a, "OPERACAO")
            if "canais" in b:
                st.caption(f"Baseline em OPERACAO · {b['amostras_de_treino']} amostras de treino")
                st.dataframe(pd.DataFrame(b["canais"]).T, width="stretch")
            u = AF.S3.avaliar_ultima_janela(a)
            st.metric("Última janela gravada", u.get("severidade", "—"),
                      help=f"Regime {u.get('regime_detectado')} · score {u.get('score_anomalia')} · "
                           f"até {u.get('instante_final')}")
