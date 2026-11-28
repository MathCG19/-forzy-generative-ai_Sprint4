"""
agente_anomalias.py
===================
Sprint 3 - Forzy Promon | Motor WEG W22 3cv | FIAP IA 2025

Agente conversacional de deteccao de anomalias, com function calling.

O que muda em relacao a Sprint 2
--------------------------------
O agente da Sprint 2 expunha uma unica tool que classificava UMA leitura em uma
das quatro classes conhecidas. Aqui a unidade de analise deixa de ser a leitura
isolada e passa a ser a JANELA DE LEITURAS, porque o detector de anomalias
depende de features de janela movel: desvio, tendencia termica, fracao de
leituras repetidas. Uma leitura sozinha nao carrega nenhuma dessas informacoes.

A resposta tambem muda de natureza. Em vez de "esta e a falha X", o agente
responde:

    score de anomalia -> quanto o comportamento se afasta do normal daquele
                         ativo NAQUELE regime;
    severidade        -> NORMAL / ATENCAO / ALERTA / CRITICO;
    sensores          -> quais variaveis carregaram o desvio, com o z-score;
    contexto          -> o baseline saudavel contra o qual a comparacao foi feita.

O LLM recebe esses numeros por function calling e produz a explicacao em
linguagem natural, a interpretacao fisica e a recomendacao de manutencao.

PROVEDOR DO LLM
    OpenRouter, atraves do SDK da OpenAI (a API do OpenRouter e compativel).
    Modelo: google/gemini-3.1-flash-lite -- ver a nota em MODEL sobre a escolha.
    Trocar de modelo e mudar uma string; nenhuma tool precisa ser reescrita.

COMO USAR
    # 1. Gerar os modelos de anomalia (uma vez)
    python src/executar_pipeline.py

    # 2. Modo demonstracao -- chama as tools direto, SEM LLM e sem chave
    python agente/agente_anomalias.py --demo

    # 3. Chat real
    export OPENROUTER_API_KEY=sk-or-v1-...   # Linux/macOS
    setx OPENROUTER_API_KEY sk-or-v1-...     # Windows
    python agente/agente_anomalias.py

    # 4. No Colab: use o notebook 03_agente_conversacional.ipynb

DEPENDENCIAS
    pip install -r requirements.txt

Autores (Grupo):
    Paulo Gabriel Pessoa da Silva      - RM 566446
    Matheus Cardoso Gomes              - RM 564898
    Caique Signorelli e Sousa Salerno  - RM 563621
    Lucas Fuliaro Gambini              - RM 564750
    William Stahl Sanches Furquim Garcia - RM 562800
"""

from __future__ import annotations

import json
import os
import sys

import joblib
import numpy as np
import pandas as pd
from openai import OpenAI

_AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_AQUI, "..", "src"))

import forzy_etl as E          # noqa: E402
import forzy_modelos as M      # noqa: E402

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURACAO
# ─────────────────────────────────────────────────────────────────────────────

# ============================================================
# CONFIGURAÇÕES OPENROUTER
# ============================================================

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

#: Escolhido por teste, nao por catalogo. Os tres candidatos Gemini com suporte
#: a function calling foram submetidos a mesma pergunta do agente:
#:
#:   gemini-2.5-flash-lite  -> NAO chamou a ferramenta; devolveu uma pergunta
#:                             de esclarecimento. Inutil para este uso.
#:   gemini-3.1-flash-lite  -> chamou corretamente. US$ 0,25 / 1,50 por Mtok.
#:   gemini-2.5-flash       -> chamou corretamente. US$ 0,30 / 2,50 por Mtok.
#:
#: Ficamos com o 3.1-flash-lite: acerta a chamada, e a geracao mais nova e sai
#: 40% mais barato na saida, que e onde esta o custo de um agente que explica.
MODEL = "google/gemini-3.1-flash-lite"

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    # O "or" nao e decoracao: o construtor do SDK lanca excecao quando a chave e
    # None, e isso derrubaria o import do modulo inteiro -- inclusive o modo
    # --demo, que nao usa LLM nenhum. Com o placeholder, o modulo importa sempre
    # e a chave real entra depois, via configurar_chave().
    api_key=OPENROUTER_API_KEY or "chave-nao-configurada"
)

#: Cabecalhos opcionais do OpenRouter, usados por ele para atribuicao de uso.
#: Somente ASCII: cabecalho HTTP nao aceita acento nem travessao, e um travessao
#: aqui derruba a requisicao com UnicodeEncodeError antes mesmo de sair.
CABECALHOS = {
    "HTTP-Referer": "https://github.com/fiap-ia-2025/forzy-promon-sprint3",
    "X-Title": "Forzy Promon - Agente de Anomalias (FIAP Sprint 3)",
}

def _achar_raiz() -> str:
    """Descobre onde estao ``modelos/`` e ``dados/processado/``.

    Dois layouts precisam funcionar sem configuracao:

        repositorio -> este arquivo em agente/, artefatos em ../modelos/
        Colab       -> tudo achatado no diretorio de trabalho, ./modelos/

    Procuramos nos dois, na ordem, e ficamos com o primeiro que existir. Se
    nenhum existir ainda -- o notebook 02 nao rodou --, devolvemos o layout do
    repositorio para que a mensagem de erro aponte o caminho esperado.
    """
    for candidato in (os.path.abspath(os.path.join(_AQUI, "..")), os.getcwd()):
        if os.path.isdir(os.path.join(candidato, "modelos")):
            return candidato
    return os.path.abspath(os.path.join(_AQUI, ".."))


RAIZ = _achar_raiz()
DIR_MODELOS = os.path.join(RAIZ, "modelos")
DIR_PROC = os.path.join(RAIZ, "dados", "processado")


def recarregar_caminhos() -> None:
    """Recalcula onde estao os artefatos.

    ``_achar_raiz`` roda no import. Num notebook e comum importar o modulo
    ANTES de gerar ``modelos/`` -- e nesse instante a busca falha e a raiz cai
    no palpite de reserva. Sem recalcular, o modulo continuaria procurando no
    lugar errado mesmo depois de os arquivos existirem.
    """
    global RAIZ, DIR_MODELOS, DIR_PROC
    RAIZ = _achar_raiz()
    DIR_MODELOS = os.path.join(RAIZ, "modelos")
    DIR_PROC = os.path.join(RAIZ, "dados", "processado")

#: Numero minimo de leituras para que as features de janela movel facam sentido.
#: Abaixo disso o agente responde, mas avisa que a confianca cai -- e melhor
#: dizer "nao tenho contexto suficiente" do que devolver um score sem base.
MINIMO_LEITURAS = 20

#: Segundos iniciais descartados de cada janela. As features de janela movel de
#: 60 s so ficam validas depois que a janela enche; antes disso o desvio movel
#: e calculado sobre duas amostras e nao descreve o equipamento.
AQUECIMENTO_JANELA_S = 60.0

#: Duracao minima (s) para que o detector de regime consiga reconhecer o estado
#: OPERACAO, que exige 60 s continuos acima do limiar mais as margens de rampa.
#: Uma janela mais curta e classificada como TRANSIENTE, e o alarme fica
#: suprimido -- correto, mas inutil para quem queria avaliar o equipamento.
DURACAO_MINIMA_JANELA_S = 120.0

SISTEMA = """Voce e o assistente de manutencao preditiva da plataforma Forzy \
Promon. Voce monitora motores WEG W22 3cv monofasico IP55 instrumentados com \
sensores de vibracao IO-Link.

Seu papel e traduzir a saida de um detector de anomalias para a linguagem do \
time de manutencao. Use SEMPRE as ferramentas para obter numeros; nunca invente \
valores de sensor, score ou limiar.

COMO O DETECTOR FUNCIONA -- e importante que voce explique isso corretamente:

- Ele NAO classifica falhas conhecidas. Ele aprendeu como e o comportamento \
NORMAL de cada motor em cada regime operacional e mede o quanto uma leitura se \
afasta desse normal.
- O score e normalizado: 1,0 e exatamente o percentil 99 do comportamento \
saudavel daquele motor naquele regime. Score 0,3 e normal; score 5 e um desvio \
grande; score 50 e um desvio enorme.
- Existem tres regimes: PARADO, TRANSIENTE (partida/parada) e OPERACAO. O mesmo \
valor de vibracao pode ser perfeitamente normal num regime e anomalo em outro. \
Motor parado com vibracao de 0,04 mm/s e NORMAL, nao e falha.
- Em regime TRANSIENTE o sistema calcula o score mas NAO emite alarme, porque \
durante a partida a vibracao varia legitimamente em uma ordem de grandeza.

AO RESPONDER:
1. Diga o veredito primeiro, em uma linha.
2. Depois o numero: score, severidade e regime.
3. Depois quais sensores carregaram o desvio e o que isso significa \
fisicamente para um motor de inducao.
4. Por fim a recomendacao de manutencao, com urgencia.

Se o desvio for compativel com mais de uma causa fisica, diga isso em vez de \
escolher uma. Se os dados forem insuficientes, diga o que falta.
Responda em portugues do Brasil, de forma direta e tecnica, sem enrolacao."""


# ─────────────────────────────────────────────────────────────────────────────
# CARGA DOS ARTEFATOS
# ─────────────────────────────────────────────────────────────────────────────

_DETECTOR = None
_HISTORICO = None


def _carregar_detector():
    """Carrega o detector treinado (autoencoder + pesos PyTorch)."""
    global _DETECTOR
    if _DETECTOR is not None:
        return _DETECTOR

    # A raiz foi resolvida no import; se modelos/ so apareceu depois -- que e o
    # caso quando o notebook gera os artefatos apos importar este modulo --,
    # e preciso procurar de novo.
    if not os.path.isdir(DIR_MODELOS):
        recarregar_caminhos()

    caminho = os.path.join(DIR_MODELOS, "detector_autoencoder.joblib")
    if not os.path.exists(caminho):
        # Excecao em vez de sys.exit: num notebook, sair do processo derruba o
        # kernel e o usuario perde tudo que ja tinha rodado na sessao.
        raise FileNotFoundError(
            f"Detector nao encontrado em {DIR_MODELOS}. Gere os artefatos "
            f"rodando o notebook 02, ou 'python src/executar_pipeline.py'."
        )

    det = joblib.load(caminho)
    # Os pesos da rede sao gravados a parte, no formato nativo do PyTorch.
    import torch

    pesos = torch.load(
        os.path.join(DIR_MODELOS, "autoencoder_pesos.pt"), weights_only=True
    )
    for chave, estado in pesos.items():
        rede = M._construir_autoencoder(len(E.FEATURES), det.semente)
        rede.load_state_dict(estado)
        rede.eval()
        det.modelos[chave] = rede

    _DETECTOR = det
    return det


def _carregar_historico() -> pd.DataFrame | None:
    global _HISTORICO
    if _HISTORICO is None:
        if not os.path.isdir(DIR_PROC):
            recarregar_caminhos()
        caminho = os.path.join(DIR_PROC, "historico_features.parquet")
        _HISTORICO = pd.read_parquet(caminho) if os.path.exists(caminho) else None
    return _HISTORICO


# ─────────────────────────────────────────────────────────────────────────────
# IMPLEMENTACAO DAS TOOLS
# ─────────────────────────────────────────────────────────────────────────────

def _preparar_janela(ativo: str, leituras: list[dict]) -> pd.DataFrame:
    """Converte leituras cruas em um dataframe com regime e features."""
    df = pd.DataFrame(leituras)
    if "ts" in df:
        # format="ISO8601" e obrigatorio: as leituras chegam do LLM ou do
        # usuario com formatacao irregular -- umas com fracao de segundo,
        # outras sem -- e a inferencia automatica do pandas usa o formato da
        # primeira linha para todas, quebrando na segunda.
        df["ts"] = pd.to_datetime(df["ts"], format="ISO8601")
    else:
        # Sem carimbo de tempo, assume a cadencia nominal do sensor (~0,6 s).
        df["ts"] = pd.Timestamp("2026-01-01") + pd.to_timedelta(
            np.arange(len(df)) * 0.6, unit="s"
        )
    df["ativo"] = ativo
    df["origem"] = "agente"
    for canal in E.CANAIS:
        if canal not in df:
            df[canal] = np.nan
    df = E.tratar_apeak(df)
    df = E.detectar_regime(df)
    return E.engenharia_features(df)


def avaliar_janela(ativo: str, leituras: list[dict]) -> dict:
    """Pontua uma sequencia de leituras informada na conversa.

    Use quando o operador colar alguns valores na mensagem. Para uma janela
    longa, prefira :func:`avaliar_ultima_janela`, que le do armazenamento em
    vez de exigir que o modelo transcreva centenas de leituras.
    """
    if not leituras:
        return {"erro": "Nenhuma leitura fornecida."}
    return _avaliar_quadro(ativo, _preparar_janela(ativo, leituras))


def _avaliar_quadro(ativo: str, df: pd.DataFrame) -> dict:
    """Nucleo da avaliacao, compartilhado por todas as tools que pontuam.

    Recebe um quadro que ja passou pelo ETL (regime e features calculados) e
    devolve o dicionario que vai para o LLM.
    """
    det = _carregar_detector()
    df = df.sort_values("ts").reset_index(drop=True)
    chaves = det._chaves(df)
    conhecidas = chaves.isin(det.modelos.keys())
    if not conhecidas.any():
        return {
            "erro": f"Nao ha baseline treinado para {ativo} nos regimes "
                    f"{sorted(set(df.regime))}.",
            "ativos_disponiveis": sorted({k.split('|')[0] for k in det.modelos}),
        }

    scores = det.score(df)
    z = det.atribuicao(df)

    # Descarta a fase de aquecimento das janelas moveis. Nas primeiras leituras
    # o desvio movel e calculado sobre 1 ou 2 amostras e a fracao de repeticao
    # e indefinida -- valores que nao descrevem o equipamento, so a falta de
    # historico. Sem esse corte, o score maximo da janela cai sempre na
    # primeira leitura e a resposta e sempre a mesma, qualquer que seja o sinal.
    decorrido = (df["ts"] - df["ts"].iloc[0]).dt.total_seconds()
    aquecida = decorrido >= AQUECIMENTO_JANELA_S
    if aquecida.sum() < 10:
        aquecida = pd.Series(True, index=df.index)

    validas = aquecida & scores.notna()
    if not validas.any():
        validas = scores.notna()

    # O estado reportado e o da leitura MAIS RECENTE valida -- o operador
    # pergunta "como esta o motor agora", nao "qual foi o pior instante".
    #
    # Com uma ressalva: o detector de regime descarta os 15 s finais de cada
    # bloco, porque num historico gravado esse trecho e o inicio da parada por
    # inercia. Numa consulta ao vivo nao ha futuro -- a ultima leitura E o
    # presente --, entao esse descarte jogaria toda avaliacao para TRANSIENTE.
    # Preferimos a ultima leitura em regime alarmavel; so se nao houver
    # nenhuma e que caimos na ultima valida.
    alarmavel = validas & df.regime.isin(M.REGIMES_ALARMAVEIS)
    if alarmavel.any():
        i = int(df.index[alarmavel][-1])
    elif validas.any():
        i = int(df.index[validas][-1])
    else:
        i = int(df.index[-1])
    score = float(scores.loc[i]) if pd.notna(scores.loc[i]) else None
    regime = df.regime.loc[i]

    desvios = z.loc[i].abs().sort_values(ascending=False).head(4)
    sensores = [
        {
            "feature": nome,
            "valor": round(float(df.loc[i, nome]), 4),
            "z_score": round(float(z.loc[i, nome]), 2),
            "direcao": "acima do normal" if z.loc[i, nome] > 0 else "abaixo do normal",
        }
        for nome in desvios.index
        if abs(z.loc[i, nome]) > 1.0
    ]

    duracao = float(decorrido.iloc[-1])
    avisos = []
    if len(df) < MINIMO_LEITURAS:
        avisos.append(
            f"Apenas {len(df)} leituras. As features de janela movel precisam "
            f"de pelo menos {MINIMO_LEITURAS} para serem confiaveis."
        )
    if duracao < DURACAO_MINIMA_JANELA_S and regime == "TRANSIENTE":
        avisos.append(
            f"A janela cobre {duracao:.0f} s. O detector de regime precisa de "
            f"pelo menos {DURACAO_MINIMA_JANELA_S:.0f} s continuos para "
            f"reconhecer OPERACAO, entao esta janela foi classificada como "
            f"TRANSIENTE e o alarme fica suprimido. Envie uma janela mais longa "
            f"para uma avaliacao conclusiva."
        )

    return {
        "ativo": ativo,
        "leituras_recebidas": len(df),
        "duracao_s": round(duracao, 1),
        "contexto_suficiente": len(df) >= MINIMO_LEITURAS
                               and duracao >= DURACAO_MINIMA_JANELA_S,
        "aviso": " ".join(avisos) or None,
        "regime_detectado": regime,
        "score_anomalia": None if score is None else round(score, 3),
        "severidade": det.severidade(pd.Series([score])).iloc[0]
        if score is not None else "NAO_AVALIADO",
        "limiar_alarme": 1.0,
        "alarme_habilitado_neste_regime": regime in M.REGIMES_ALARMAVEIS,
        "distribuicao_regimes": df.regime.value_counts().to_dict(),
        "score_mediano_da_janela": round(float(scores.median()), 3)
        if scores.notna().any() else None,
        "sensores_em_desvio": sensores,
        "medias_da_janela": {
            c: round(float(df[c].mean()), 3) for c in E.CANAIS
        },
    }


def avaliar_ultima_janela(ativo: str, minutos: float = 5.0) -> dict:
    """Pontua os ultimos ``minutos`` de dado gravado daquele ativo.

    E esta a tool que um operador usa de verdade. A ``avaliar_janela`` exige que
    as leituras venham na mensagem, e uma janela util tem centenas delas --
    pedir ao modelo que as transcreva seria caro, lento e sujeito a erro de
    digitacao. Aqui o agente so diz QUAL ativo e QUANTO tempo; os dados saem do
    proprio armazenamento.
    """
    hist = _carregar_historico()
    if hist is None:
        return {"erro": "Historico processado nao encontrado."}

    g = hist[hist.ativo == ativo].sort_values("ts")
    if g.empty:
        return {"erro": f"Ativo {ativo} nao encontrado.",
                "disponiveis": sorted(hist.ativo.unique())}

    fim = g.ts.max()
    janela = g[g.ts >= fim - pd.Timedelta(minutes=minutos)]
    if len(janela) < MINIMO_LEITURAS:
        janela = g.tail(MINIMO_LEITURAS * 5)

    resultado = _avaliar_quadro(ativo, janela)
    resultado["fonte"] = "ultimas leituras gravadas"
    resultado["instante_final"] = str(fim)
    return resultado


def simular_falha(ativo: str, modo: str, severidade: str = "moderada") -> dict:
    """Aplica uma falha da bancada sobre dado real e pontua o resultado.

    Responde a pergunta "e se...": o sistema pegaria um desbalanceamento
    incipiente neste motor? Toma uma janela real de operacao saudavel, aplica o
    injetor correspondente -- o MESMO usado na avaliacao do modelo, com as
    amplitudes calibradas por norma -- e devolve o score.

    Serve para o operador calibrar a confianca no sistema antes de depender
    dele, e para demonstrar a deteccao sem esperar uma falha real acontecer.
    """
    import forzy_falhas as F

    if modo not in F.CATALOGO:
        return {"erro": f"Modo desconhecido: {modo}",
                "modos_disponiveis": list(F.CATALOGO)}
    if severidade not in F.SEVERIDADES:
        return {"erro": f"Severidade desconhecida: {severidade}",
                "severidades": list(F.SEVERIDADES)}

    hist = _carregar_historico()
    if hist is None:
        return {"erro": "Historico processado nao encontrado."}

    # Maior bloco contiguo de operacao saudavel daquele ativo, como portador.
    op = hist[(hist.ativo == ativo) & (hist.regime == "OPERACAO")]
    if op.empty:
        return {"erro": f"Sem trecho de operacao gravado para {ativo}."}
    portador = op[op.bloco == op.bloco.value_counts().idxmax()].sort_values("ts")
    portador = portador.tail(400).reset_index(drop=True).copy()

    rng = np.random.default_rng(M.SEMENTE)
    k = F.SEVERIDADES[severidade]
    portador["__perfil"] = F._perfil(F.CATALOGO[modo]["perfil"], len(portador), rng)
    perturbado = F.INJETORES[modo](portador, k, rng).drop(columns="__perfil")
    perturbado = F.requantizar(perturbado)

    # Recalcular regime e features NAO e opcional. Os injetores mexem apenas
    # nos quatro canais brutos; sem refazer o ETL, o quadro seguiria com as 12
    # features derivadas do dado SAUDAVEL, incoerentes com os canais. O sintoma
    # e inconfundivel: a atribuicao aponta v_rms com z negativo -- o modelo
    # comparando a vibracao perturbada com uma media movel que nunca subiu.
    perturbado = E.engenharia_features(E.detectar_regime(perturbado))

    resultado = _avaliar_quadro(ativo, perturbado)
    resultado["simulacao"] = {
        "modo": modo,
        "nome": F.CATALOGO[modo]["nome"],
        "severidade": severidade,
        "assinatura_esperada": F.CATALOGO[modo]["assinatura"],
        "coberto_pelo_classificador_da_sprint2": F.CATALOGO[modo]["sprint2"],
    }
    resultado["aviso_simulacao"] = (
        "Falha SIMULADA sobre dado real saudavel. Nao e uma medicao do "
        "equipamento agora."
    )

    # Quando a propria falha muda o regime, o baseline de comparacao muda
    # junto e o score despenca. E uma limitacao conhecida do detector, nao um
    # acerto -- e o LLM precisa saber disso para nao anunciar "tudo normal".
    if resultado.get("regime_detectado") != "OPERACAO":
        resultado["limitacao_conhecida"] = (
            f"A falha simulada mudou o regime de OPERACAO para "
            f"{resultado['regime_detectado']}. O detector compara cada leitura "
            f"com o baseline do regime em que ela se encontra, entao passou a "
            f"comparar com o baseline de motor parado -- onde esses valores sao "
            f"normais. O score baixo aqui NAO significa que esta tudo bem: "
            f"significa que este modo de falha cai num ponto cego do detector, "
            f"documentado na secao 7.3 do relatorio. Explique isso ao usuario "
            f"em vez de dizer que a condicao e normal."
        )
    return resultado


def consultar_baseline(ativo: str, regime: str) -> dict:
    """Devolve o comportamento normal aprendido para um ativo e regime."""
    det = _carregar_detector()
    chave = f"{ativo}|{regime}"
    if chave not in det.perfil_saudavel:
        return {
            "erro": f"Sem baseline para {chave}.",
            "disponiveis": sorted(det.perfil_saudavel.keys()),
        }
    perfil = det.perfil_saudavel[chave]
    cal = det.calibracao[chave]
    return {
        "ativo": ativo,
        "regime": regime,
        "amostras_de_treino": cal["n_treino"],
        "canais": {
            c: {
                "mediana": round(float(perfil.loc[c, "mediana"]), 3),
                "desvio_robusto": round(float(perfil.loc[c, "desvio"]), 4),
            }
            for c in E.CANAIS + ["crest"]
            if c in perfil.index
        },
        "observacao": "Desvio robusto = MAD x 1,4826, resistente a outliers.",
    }


def consultar_historico(ativo: str, inicio: str, fim: str) -> dict:
    """Pontua um trecho do historico gravado e resume o que houve nele."""
    hist = _carregar_historico()
    if hist is None:
        return {"erro": "Historico processado nao encontrado."}

    g = hist[(hist.ativo == ativo)
             & (hist.ts >= pd.Timestamp(inicio))
             & (hist.ts <= pd.Timestamp(fim))]
    if g.empty:
        return {
            "erro": "Nenhuma leitura nesse intervalo.",
            "intervalo_disponivel": [
                str(hist.ts.min()), str(hist.ts.max())
            ],
        }

    det = _carregar_detector()
    s = det.score(g)
    alarmavel = g.regime.isin(M.REGIMES_ALARMAVEIS) & s.notna()

    return {
        "ativo": ativo,
        "intervalo": [inicio, fim],
        "leituras": int(len(g)),
        "regimes": g.regime.value_counts().to_dict(),
        "score_mediano": round(float(s.median()), 3) if s.notna().any() else None,
        "score_p95": round(float(s.quantile(0.95)), 3) if s.notna().any() else None,
        "score_maximo": round(float(s.max()), 3) if s.notna().any() else None,
        "leituras_acima_do_limiar": int((s[alarmavel] >= 1.0).sum()),
        "temperatura_min_max": [float(g.temp_c.min()), float(g.temp_c.max())],
        "v_rms_min_max": [float(g.v_rms.min()), float(g.v_rms.max())],
    }


def ranking_ativos() -> dict:
    """Ordena os ativos monitorados por desvio acumulado."""
    hist = _carregar_historico()
    if hist is None:
        return {"erro": "Historico processado nao encontrado."}

    det = _carregar_detector()
    hist = hist.copy()
    hist["score"] = det.score(hist)
    d = hist[hist.regime.isin(M.REGIMES_ALARMAVEIS) & hist.score.notna()]

    linhas = [
        {
            "ativo": ativo,
            "regime": regime,
            "leituras": int(len(g)),
            "score_mediano": round(float(g.score.median()), 3),
            "score_p95": round(float(g.score.quantile(0.95)), 3),
            "fracao_acima_do_limiar": round(float((g.score >= 1.0).mean()), 4),
        }
        for (ativo, regime), g in d.groupby(["ativo", "regime"])
    ]
    return {
        "ranking": sorted(linhas, key=lambda r: -r["score_p95"]),
        "periodo": [str(hist.ts.min()), str(hist.ts.max())],
    }


# ─────────────────────────────────────────────────────────────────────────────
# DEFINICAO DAS TOOLS PARA O LLM
# ─────────────────────────────────────────────────────────────────────────────

_LEITURA = {
    "type": "object",
    "properties": {
        "ts": {"type": "string", "description": "Carimbo ISO-8601. Opcional."},
        "v_rms": {"type": "number", "description": "Velocidade de vibracao RMS [mm/s]"},
        "a_rms": {"type": "number", "description": "Aceleracao RMS [g]"},
        "a_peak": {"type": "number", "description": "Aceleracao de pico [g]"},
        "temp_c": {"type": "number", "description": "Temperatura da carcaca [C]"},
    },
    "required": ["v_rms", "a_rms", "temp_c"],
}

#: As tools sao declaradas neste formato neutro (nome, descricao, schema) e
#: convertidas para o formato do provedor por :func:`tools_openai`. Manter a
#: declaracao independente do SDK evita reescrever as quatro descricoes -- que
#: sao o que realmente ensina o modelo a usar as ferramentas -- caso o provedor
#: mude de novo.
TOOLS = [
    {
        "name": "avaliar_janela",
        "description": (
            "Calcula o score de anomalia de uma sequencia de leituras de sensor "
            "e diz quais variaveis carregaram o desvio. Use sempre que o usuario "
            "fornecer valores de sensor ou pedir para avaliar a condicao de um "
            "motor. Prefira receber pelo menos 20 leituras consecutivas: o "
            "modelo usa features de janela movel (desvio, tendencia termica, "
            "repeticao de leitura) que uma unica leitura nao carrega."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ativo": {
                    "type": "string",
                    "description": "Identificador do motor, por exemplo MOTOR-01.",
                },
                "leituras": {
                    "type": "array",
                    "items": _LEITURA,
                    "description": "Leituras consecutivas, em ordem cronologica.",
                },
            },
            "required": ["ativo", "leituras"],
        },
    },
    {
        "name": "avaliar_ultima_janela",
        "description": (
            "Pontua os ultimos minutos de dado JA GRAVADO de um motor e diz "
            "quais variaveis carregaram o desvio. PREFIRA ESTA TOOL sempre que "
            "o usuario perguntar como esta um motor sem colar valores de "
            "sensor na mensagem -- ela le direto do armazenamento, sem exigir "
            "que voce transcreva centenas de leituras."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ativo": {"type": "string",
                          "description": "Ex.: MOTOR-01 ou MOTOR-02."},
                "minutos": {"type": "number",
                            "description": "Tamanho da janela. Padrao: 5."},
            },
            "required": ["ativo"],
        },
    },
    {
        "name": "simular_falha",
        "description": (
            "Responde perguntas do tipo 'e se...': aplica uma falha simulada "
            "sobre dado real saudavel do motor e devolve o score que o sistema "
            "produziria. Use quando o usuario perguntar se o sistema "
            "detectaria determinada falha, ou pedir uma demonstracao. Deixe "
            "SEMPRE claro na resposta que o resultado e de uma simulacao e nao "
            "uma medicao do equipamento agora."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ativo": {"type": "string"},
                "modo": {
                    "type": "string",
                    "enum": ["F1_DESBALANCEAMENTO", "F2_SOBREAQUECIMENTO",
                             "F3_ROLAMENTO", "F4_SENSOR_TRAVADO",
                             "F5_DERIVA_SENSOR", "F6_PARADA_NAO_PROGRAMADA"],
                    "description": "Modo de falha do catalogo da bancada.",
                },
                "severidade": {
                    "type": "string",
                    "enum": ["incipiente", "moderada", "severa"],
                    "description": "Intensidade. Padrao: moderada.",
                },
            },
            "required": ["ativo", "modo"],
        },
    },
    {
        "name": "consultar_baseline",
        "description": (
            "Devolve o comportamento normal aprendido para um motor num regime "
            "(PARADO, TRANSIENTE ou OPERACAO): mediana e dispersao de cada canal. "
            "Use para responder 'o que e normal para este motor' ou para dar "
            "contexto a um score."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ativo": {"type": "string"},
                "regime": {
                    "type": "string",
                    "enum": ["PARADO", "TRANSIENTE", "OPERACAO"],
                },
            },
            "required": ["ativo", "regime"],
        },
    },
    {
        "name": "consultar_historico",
        "description": (
            "Pontua um intervalo do historico ja gravado e resume score, regimes "
            "e faixas de sensor. Use para perguntas sobre o passado, do tipo "
            "'como esteve o motor ontem a tarde'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ativo": {"type": "string"},
                "inicio": {"type": "string", "description": "Data-hora ISO-8601."},
                "fim": {"type": "string", "description": "Data-hora ISO-8601."},
            },
            "required": ["ativo", "inicio", "fim"],
        },
    },
    {
        "name": "ranking_ativos",
        "description": (
            "Lista os motores monitorados ordenados por desvio acumulado. Use "
            "para 'qual motor esta pior' ou para priorizar inspecoes."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
]

EXECUTORES = {
    "avaliar_janela": avaliar_janela,
    "avaliar_ultima_janela": avaliar_ultima_janela,
    "simular_falha": simular_falha,
    "consultar_baseline": consultar_baseline,
    "consultar_historico": consultar_historico,
    "ranking_ativos": ranking_ativos,
}


def executar_tool(nome: str, entrada: dict) -> str:
    """Despacha a chamada e serializa o resultado para o LLM."""
    if nome not in EXECUTORES:
        return json.dumps({"erro": f"Ferramenta desconhecida: {nome}"},
                          ensure_ascii=False)
    try:
        resultado = EXECUTORES[nome](**entrada)
    except Exception as erro:  # devolve o erro ao modelo em vez de derrubar
        resultado = {"erro": f"{type(erro).__name__}: {erro}"}
    return json.dumps(resultado, ensure_ascii=False, default=str)


def tools_openai() -> list[dict]:
    """Converte :data:`TOOLS` para o formato de function calling da OpenAI.

    O OpenRouter expoe todos os provedores atras da API da OpenAI, entao o
    schema vai dentro de ``function.parameters`` -- e nao em ``input_schema``,
    como na API da Anthropic.
    """
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["input_schema"],
            },
        }
        for t in TOOLS
    ]


# ─────────────────────────────────────────────────────────────────────────────
# LOOP CONVERSACIONAL
# ─────────────────────────────────────────────────────────────────────────────

#: Teto de idas e voltas com o modelo numa unica pergunta. Protege contra um
#: laco em que o modelo fica repetindo a mesma chamada de ferramenta.
MAX_RODADAS = 8


def conversar(mensagens: list[dict], verboso: bool = True) -> str:
    """Loop agentico manual: pede, executa as tools, devolve o texto final.

    Escrito a mao de proposito. Existem bibliotecas que automatizam este ciclo,
    mas elas escondem justamente a parte que interessa mostrar num trabalho
    academico: o modelo pede a ferramenta, o codigo executa o modelo de ML
    treinado nas seções anteriores, devolve o resultado, e o modelo interpreta.

    ``mensagens`` e alterada no lugar, acumulando o historico da conversa --
    inclusive as chamadas de ferramenta e seus resultados, que o modelo precisa
    ver nas rodadas seguintes.
    """
    for _ in range(MAX_RODADAS):
        resposta = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "system", "content": SISTEMA}] + mensagens,
            tools=tools_openai(),
            tool_choice="auto",
            max_tokens=4000,
            temperature=0.2,
            extra_headers=CABECALHOS,
        )
        msg = resposta.choices[0].message

        if not msg.tool_calls:
            return (msg.content or "").strip() or "[resposta vazia do modelo]"

        # O historico precisa da mensagem do assistente COM as tool_calls; sem
        # ela, a mensagem de role "tool" seguinte fica orfa e a API rejeita.
        mensagens.append({
            "role": "assistant",
            "content": msg.content,
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name,
                                 "arguments": tc.function.arguments},
                }
                for tc in msg.tool_calls
            ],
        })

        for tc in msg.tool_calls:
            try:
                entrada = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                entrada = {}
            if verboso:
                print(f"   [tool] {tc.function.name}({', '.join(entrada)})")
            mensagens.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": executar_tool(tc.function.name, entrada),
            })

    return ("[limite de rodadas atingido — o modelo continuou pedindo "
            "ferramentas sem concluir]")


# ─────────────────────────────────────────────────────────────────────────────
# MODO DEMONSTRACAO (sem chave de API)
# ─────────────────────────────────────────────────────────────────────────────

#: 340 leituras a 0,6 s = 204 s, acima de DURACAO_MINIMA_JANELA_S. Janelas mais
#: curtas caem em TRANSIENTE e o proprio agente suprime o alarme -- correto,
#: porem inutil para demonstrar a deteccao.
N_LEITURAS_DEMO = 340


def _janela_sintetica(n: int, v: float, a: float, t: float, **desvios) -> list[dict]:
    """Gera uma janela plausivel em torno de um ponto de operacao.

    Reproduz duas caracteristicas do sensor real sem as quais a janela seria
    fisicamente impossivel e o detector reagiria ao artefato em vez do sinal:

    * **Quantizacao.** O sensor entrega multiplos exatos de 0,01 mm/s e graus
      inteiros. Sem arredondar, a feature ``frac_repetida`` cai a zero e domina
      a atribuicao -- foi exatamente o que aconteceu na primeira versao deste
      modo de demonstracao.
    * **Nao-negatividade.** v-RMS, a-RMS e a-Peak sao grandezas eficazes: nunca
      negativas. Com ruido gaussiano em torno de a = 0 (motor parado), sem o
      ``clip`` apareciam valores negativos e a razao a/v saia com sinal
      invertido.
    """
    rng = np.random.default_rng(42)
    dv = desvios.get("dv", 0.0)
    dt = desvios.get("dt", 0.0)
    travado = desvios.get("travado", False)
    crest = desvios.get("crest", 1.0)

    quantizar = lambda x, passo: round(max(x, 0.0) / passo) * passo  # noqa: E731

    # Ruido calibrado para reproduzir a estatistica de REPETICAO do sensor
    # real. Com quantizacao de 0,01 mm/s, duas leituras seguidas sao iguais
    # quando |dv| < 0,005; para bater a fracao de 0,578 medida no historico em
    # regime, o desvio precisa ser ~0,0045. Com ruido mais grosso a janela
    # sintetica nunca repete valor, ``frac_repetida`` desaba e o detector
    # acusa como anomalia um artefato do gerador de demonstracao.
    sigma_v = desvios.get("sigma_v", 0.0045)

    leituras = []
    for i in range(n):
        f = i / max(n - 1, 1)
        if travado and i > n * 0.25:
            leituras.append({**leituras[-1],
                             "ts": str(pd.Timestamp("2026-08-30 09:00:00")
                                       + pd.Timedelta(seconds=0.6 * i))})
            continue

        a_i = a + a * (dv / max(v, 0.01)) * f + rng.normal(0, sigma_v * 0.25)
        leituras.append(
            {
                "ts": str(pd.Timestamp("2026-08-30 09:00:00")
                          + pd.Timedelta(seconds=0.6 * i)),
                "v_rms": quantizar(v + dv * f + rng.normal(0, sigma_v), 0.01),
                "a_rms": quantizar(a_i, 0.01),
                "a_peak": quantizar(a_i * 3.3 * crest, 0.01),
                "temp_c": float(round(t + dt * f)),
            }
        )
    return leituras


CENARIOS = [
    (
        "Cenario 1 — Motor em operacao normal",
        "MOTOR-01 acabou de rodar 40 segundos. Segue a janela de leituras. "
        "Esta tudo bem com o motor?",
        _janela_sintetica(N_LEITURAS_DEMO, 6.50, 0.49, 34),
    ),
    (
        "Cenario 2 — Vibracao subindo (desbalanceamento incipiente)",
        "MOTOR-01 esta com a vibracao subindo ao longo da corrida. Avalie e diga "
        "se devo programar parada.",
        _janela_sintetica(N_LEITURAS_DEMO, 6.50, 0.49, 34, dv=4.2, dt=3),
    ),
    (
        "Cenario 3 — Motor parado (nao e falha)",
        "MOTOR-01 esta marcando vibracao de 0,04 mm/s. Isso e uma falha grave? "
        "O alarme do painel antigo dispararia aqui.",
        _janela_sintetica(N_LEITURAS_DEMO, 0.04, 0.00, 38),
    ),
    (
        "Cenario 4 — Sensor travado (modo que a Sprint 2 nao cobre)",
        "As leituras do MOTOR-02 pararam de variar mas continuam dentro da faixa "
        "nominal. O motor esta bem ou o instrumento falhou?",
        _janela_sintetica(N_LEITURAS_DEMO, 6.55, 0.49, 35, travado=True),
    ),
    (
        "Cenario 5 — Sobreaquecimento sem mudanca de vibracao",
        "MOTOR-02: a vibracao esta estavel mas a temperatura nao para de subir. "
        "Qual a urgencia?",
        _janela_sintetica(N_LEITURAS_DEMO, 6.55, 0.49, 36, dt=22),
    ),
]


def demonstrar() -> None:
    """Roda os cenarios chamando as tools diretamente, sem LLM."""
    print("=" * 78)
    print("MODO DEMONSTRACAO — tools chamadas diretamente, sem API")
    print("=" * 78)
    _carregar_detector()

    for titulo, pergunta, leituras in CENARIOS:
        print(f"\n{'─' * 78}\n{titulo}\n{'─' * 78}")
        print(f"Pergunta: {pergunta}\n")
        ativo = "MOTOR-02" if "MOTOR-02" in pergunta else "MOTOR-01"
        r = avaliar_janela(ativo, leituras)

        if r.get("erro"):
            print(f"  erro: {r['erro']}")
            continue

        print(f"  Regime detectado ....... {r['regime_detectado']}")
        print(f"  Score de anomalia ...... {r['score_anomalia']}")
        print(f"  Severidade ............. {r['severidade']}")
        print(f"  Alarme neste regime .... "
              f"{'sim' if r['alarme_habilitado_neste_regime'] else 'nao (suprimido)'}")
        print(f"  Medias da janela ....... {r['medias_da_janela']}")
        if r["sensores_em_desvio"]:
            print("  Sensores em desvio:")
            for s in r["sensores_em_desvio"]:
                print(f"    - {s['feature']:<16} valor={s['valor']:<10} "
                      f"z={s['z_score']:+.2f}  ({s['direcao']})")
        else:
            print("  Sensores em desvio ..... nenhum acima de |z| = 1")

    print(f"\n{'─' * 78}\nRanking de ativos\n{'─' * 78}")
    for linha in ranking_ativos().get("ranking", []):
        print(f"  {linha['ativo']} · {linha['regime']:<11} "
              f"p95={linha['score_p95']:<8} "
              f"acima do limiar={linha['fracao_acima_do_limiar']:.2%}")


# ─────────────────────────────────────────────────────────────────────────────

def configurar_chave(chave: str | None = None) -> bool:
    """Resolve a chave do OpenRouter e reconfigura o cliente.

    Ordem de procura, da mais segura para a mais conveniente:

        1. o argumento ``chave``, quando passado explicitamente;
        2. a variavel de ambiente ``OPENROUTER_API_KEY``;
        3. os Secrets do Colab (icone de chave na barra lateral), que e a
           forma recomendada de usar no Colab -- a chave nao aparece no
           notebook e nao vai junto quando ele e compartilhado.

    Devolve ``True`` se encontrou alguma. A chave NUNCA e escrita em disco nem
    embutida neste arquivo: o repositorio inteiro pode ser publicado sem
    vazar credencial.
    """
    global OPENROUTER_API_KEY, client

    if not chave:
        chave = os.getenv("OPENROUTER_API_KEY")
    if not chave:
        try:  # Colab Secrets
            from google.colab import userdata

            chave = userdata.get("OPENROUTER_API_KEY")
        except Exception:
            chave = None
    if not chave:
        return False

    OPENROUTER_API_KEY = chave
    client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=chave)
    return True


def perguntar(pergunta: str, historico: list[dict] | None = None,
              verboso: bool = True) -> str:
    """Uma pergunta ao agente. É esta a função usada pelo notebook."""
    _carregar_detector()
    if historico is None:
        historico = []
    historico.append({"role": "user", "content": pergunta})
    resposta = conversar(historico, verboso=verboso)
    historico.append({"role": "assistant", "content": resposta})
    return resposta


def main() -> None:
    if "--demo" in sys.argv:
        demonstrar()
        return

    if not configurar_chave():
        print("\nERRO: chave do OpenRouter nao encontrada.\n")
        print("  export OPENROUTER_API_KEY=sk-or-v1-...   (Linux/macOS)")
        print("  setx OPENROUTER_API_KEY sk-or-v1-...     (Windows)")
        print("\nOu rode sem chave nenhuma, com as tools diretas:")
        print("  python agente/agente_anomalias.py --demo\n")
        sys.exit(1)

    _carregar_detector()
    print("=" * 78)
    print(f"Agente de anomalias — Forzy Promon | LLM: {MODEL} (via OpenRouter)")
    print("Digite 'sair' para encerrar.")
    print("=" * 78)

    historico: list[dict] = []
    while True:
        try:
            pergunta = input("\nVoce: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if pergunta.lower() in {"sair", "exit", "quit"}:
            break
        if not pergunta:
            continue
        try:
            print(f"\nAgente: {perguntar(pergunta, historico)}")
        except Exception as erro:
            print(f"\n[erro] {type(erro).__name__}: {erro}")
            historico.pop()


if __name__ == "__main__":
    main()
