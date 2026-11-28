"""
forzy_falhas.py
===============
Sprint 3 - Forzy Promon | Motor WEG W22 3cv | FIAP IA 2025

BANCADA DE INJECAO DE FALHAS -- conjunto de validacao do detector de anomalias.

Por que isto existe
-------------------
O historico real da Forzy nao contem nenhuma falha. O motor foi monitorado
durante quase 4 horas em condicao saudavel, alternando entre parado e regime.
Isso e o cenario tipico de manutencao preditiva no inicio de um programa de
monitoramento: ha muito dado de "normal" e nenhum dado de "falha", porque a
falha ainda nao aconteceu (e o objetivo e justamente que nunca aconteca).

Sem rotulos de falha nao existe recall, F1 nem PR-AUC. A saida metodologica
padrao e a INJECAO CONTROLADA DE FALHAS: perturbamos deterministicamente o
sinal saudavel de teste com degradacoes fisicamente plausiveis e medimos se o
detector -- treinado APENAS em dado saudavel e que NUNCA viu nenhuma injecao --
consegue separa-las do normal.

Isso nao prova que o modelo detectaria uma falha real. Prova que ele detecta
desvios com a assinatura fisica esperada de cada modo de falha, e quantifica a
margem entre normal e anomalo. As limitacoes estao na secao 7 do relatorio.

Calibracao
----------
Nenhuma amplitude aqui e arbitraria. Cada uma vem de:
  * ISO 10816-3 / ISO 20816-3 -- zonas de severidade de vibracao para maquinas
    Classe I (potencia < 15 kW) em montagem flexivel: A/B ate 7,1 mm/s (operacao
    de longo prazo aceitavel), C ate 18 mm/s (restrita), D acima (danosa). O
    motor saudavel opera a 6,50 mm/s -- topo da zona B.
  * A propria dinamica termica medida no historico: a corrida de 15,7 min
    aqueceu a carcaca 6 C, ou seja ~0,38 C/min sob carga normal.
  * O fator de crest medido em regime: 3,22 +/- 0,82, faixa classica de
    maquina rotativa sadia. Rolamento em degradacao eleva o crest antes de
    elevar o RMS -- e por isso que ele e o indicador precoce.

Modos de falha
--------------
F1 a F3 espelham as classes do classificador da Sprint 2, para permitir a
comparacao direta pedida no entregavel 9. F4 a F6 sao modos que o classificador
da Sprint 2 NAO consegue representar, porque nao existiam no seu catalogo de
rotulos -- e sao a evidencia de que as duas abordagens se complementam.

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

from forzy_etl import (
    CANAIS,
    _blocos_contiguos,
    detectar_regime,
    engenharia_features,
)

SEMENTE = 42

# ─────────────────────────────────────────────────────────────────────────────
# CATALOGO DE MODOS DE FALHA
# ─────────────────────────────────────────────────────────────────────────────

CATALOGO = {
    "F1_DESBALANCEAMENTO": {
        "nome": "Desbalanceamento do rotor",
        "regime_alvo": "OPERACAO",
        "assinatura": (
            "Massa excentrica no rotor gera forca centrifuga na frequencia 1x "
            "rpm. A energia se concentra em baixa frequencia: v-RMS sobe muito, "
            "a-RMS sobe pouco e o fator de crest CAI (sinal mais senoidal)."
        ),
        "perfil": "rampa",
        "sprint2": True,
    },
    "F2_SOBREAQUECIMENTO": {
        "nome": "Sobreaquecimento / sobrecarga",
        "regime_alvo": "OPERACAO",
        "assinatura": (
            "Sobrecarga eletrica ou refrigeracao IC411 obstruida. A temperatura "
            "da carcaca sobe muito acima da taxa normal de 0,38 C/min medida no "
            "historico; a vibracao quase nao muda."
        ),
        "perfil": "rampa",
        "sprint2": True,
    },
    "F3_ROLAMENTO": {
        "nome": "Degradacao de rolamento",
        "regime_alvo": "OPERACAO",
        "assinatura": (
            "Defeito localizado na pista gera impactos periodicos de alta "
            "frequencia. O a-Peak dispara antes do a-RMS, o fator de crest sobe "
            "de ~3,2 para 6-9 e a vibracao fica erratica (desvio movel cresce). "
            "E o modo mais dificil: o v-RMS sobe muito pouco no inicio."
        ),
        "perfil": "rampa_ruidosa",
        "sprint2": True,
    },
    "F4_SENSOR_TRAVADO": {
        "nome": "Sensor travado (stuck-at)",
        "regime_alvo": "OPERACAO",
        "assinatura": (
            "Falha do proprio instrumento: o sensor congela na ultima leitura "
            "valida. Os valores continuam dentro da faixa nominal, mas a "
            "variabilidade natural desaparece por completo. Um classificador "
            "treinado em faixas de valor NAO ve nada de errado aqui."
        ),
        "perfil": "degrau",
        "sprint2": False,
    },
    "F5_DERIVA_SENSOR": {
        "nome": "Deriva de calibracao",
        "regime_alvo": "OPERACAO",
        "assinatura": (
            "O ganho do sensor derivou (perda de acoplamento, envelhecimento "
            "do piezo) e as leituras saem infladas em ate 40%. Numa janela de "
            "90 s o ganho errado e constante: nada na dinamica do sinal "
            "denuncia o problema, e os valores continuam plausiveis "
            "isoladamente. O que resta e a divergencia em relacao ao sensor "
            "gemeo, que na condicao normal acompanha com correlacao 0,99."
        ),
        "perfil": "degrau",
        "sprint2": False,
    },
    "F6_PARADA_NAO_PROGRAMADA": {
        "nome": "Parada nao programada",
        "regime_alvo": "OPERACAO",
        "assinatura": (
            "O motor deveria estar em regime e para abruptamente (protecao "
            "termica, queda de fase, rompimento de acoplamento). Os valores "
            "resultantes -- v-RMS ~0,05 mm/s -- sao IDENTICOS aos de um motor "
            "normalmente desligado. So o contexto revela a anomalia."
        ),
        "perfil": "degrau",
        "sprint2": False,
    },
}

#: Severidade de cada injecao, como multiplicador do desvio nominal. Permite
#: medir a curva de deteccao versus intensidade da falha (entregavel 7).
SEVERIDADES = {"incipiente": 0.35, "moderada": 0.70, "severa": 1.00}


# ─────────────────────────────────────────────────────────────────────────────
# PERFIS TEMPORAIS DE DEGRADACAO
# ─────────────────────────────────────────────────────────────────────────────

def _perfil(tipo: str, n: int, rng: np.random.Generator) -> np.ndarray:
    """Curva 0->1 que modula a intensidade da falha ao longo da janela.

    Uma falha real nao aparece pronta: ela cresce. O perfil define COMO ela
    cresce, e e ele que determina se o desvio sera detectado cedo (na rampa,
    onde a manutencao preditiva agrega valor) ou tarde (na falha plena).
    """
    t = np.linspace(0.0, 1.0, n)
    if tipo == "degrau":
        return (t >= 0.15).astype(float)
    if tipo == "rampa":
        return np.clip((t - 0.10) / 0.60, 0.0, 1.0)
    if tipo == "rampa_lenta":
        return t  # cresce durante toda a janela, sem saturar
    if tipo == "rampa_ruidosa":
        base = np.clip((t - 0.10) / 0.60, 0.0, 1.0)
        # impactos intermitentes: o defeito de pista nao bate a cada volta
        pulsos = rng.random(n) < 0.18
        return np.clip(base * (1.0 + 1.4 * pulsos), 0.0, 2.4)
    raise ValueError(f"Perfil desconhecido: {tipo}")


# ─────────────────────────────────────────────────────────────────────────────
# INJETORES -- um por modo de falha
# ─────────────────────────────────────────────────────────────────────────────

def _f1_desbalanceamento(j, k, rng):
    """v-RMS de 6,5 -> ate 14,5 mm/s (zona C/D da ISO 10816-3).

    O desbalanceamento concentra energia em 1x rpm, que e baixa frequencia: a
    velocidade de vibracao (integral da aceleracao) responde muito mais que a
    aceleracao. Por isso a_rms cresce so 35% do que v_rms cresce, e o a_peak
    acompanha o a_rms -- o que faz o fator de crest CAIR.
    """
    p = j["__perfil"]
    j["v_rms"] *= 1.0 + 1.25 * k * p
    j["a_rms"] *= 1.0 + 0.44 * k * p
    j["a_peak"] *= 1.0 + 0.30 * k * p
    j["temp_c"] += 2.5 * k * p  # atrito extra aquece um pouco
    return j


def _f2_sobreaquecimento(j, k, rng):
    """Rampa termica muito acima dos 0,38 C/min medidos em carga normal.

    A carcaca sobe ate +22 C sobre o baseline; a corrente maior tambem agita
    levemente o conjunto, entao v-RMS sobe 12% -- pouco o bastante para que um
    detector que so olhasse vibracao passasse batido.
    """
    j["temp_c"] += 22.0 * k * j["__perfil"]
    j["v_rms"] *= 1.0 + 0.12 * k * j["__perfil"]
    j["a_rms"] *= 1.0 + 0.10 * k * j["__perfil"]
    j["a_peak"] *= 1.0 + 0.10 * k * j["__perfil"]
    return j


def _f3_rolamento(j, k, rng):
    """Impactos de alta frequencia: a_peak dispara, crest vai de 3,2 a ~8.

    Este e o modo que justifica ter recuperado o canal a-Peak do payload PDI.
    O v-RMS sobe apenas 18% -- abaixo de qualquer limiar da ISO 10816-3 -- mas
    o fator de crest mais que dobra. Um monitoramento baseado so em v-RMS,
    como o da Sprint 2, nao veria nada.
    """
    p = j["__perfil"]
    j["a_peak"] *= 1.0 + 1.9 * k * p
    j["a_rms"] *= 1.0 + 0.28 * k * p
    j["v_rms"] *= 1.0 + 0.18 * k * p
    # erraticidade: o RMS passa a oscilar amostra a amostra
    j["v_rms"] *= 1.0 + 0.10 * k * p * rng.standard_normal(len(j))
    j["temp_c"] += 4.0 * k * p  # atrito no rolamento degradado
    return j


def _f4_sensor_travado(j, k, rng):
    """Congela todos os canais no valor da primeira amostra da janela.

    Nao ha "intensidade" fisica aqui -- ou o sensor travou ou nao travou --,
    entao a severidade controla apenas QUANDO ele trava dentro da janela.
    """
    inicio = int(len(j) * (1.0 - k) * 0.5)
    for c in CANAIS:
        j.loc[j.index[inicio:], c] = j[c].iloc[inicio]
    return j


def _f5_deriva_sensor(j, k, rng):
    """Sensor JA derivado: ganho errado, praticamente constante na janela.

    A primeira versao deste injetor aplicava uma rampa de +40% ao longo dos
    90 s da janela. Estava errado por dois motivos, e o segundo so apareceu ao
    inspecionar a atribuicao dos alertas:

    1. Deriva de calibracao real acontece em semanas, nao em um minuto e meio.
       Dentro de uma janela de 90 s o ganho de um sensor derivado e
       essencialmente CONSTANTE -- so esta errado.
    2. A rampa rapida mexia nas estatisticas de repeticao do sinal quantizado,
       e o detector passava a acusar a falha pela feature ``frac_repetida``
       (z = 9,8, a maior de todas) em vez da magnitude do desvio. Ou seja,
       acertava por uma pista que nao existe num sensor realmente derivado.

    Agora o ganho entra como degrau, com apenas 2% de variacao residual ao
    longo da janela. E o modo mais dificil do catalogo justamente por isso: os
    valores continuam plausiveis isoladamente (6,5 -> 9,1 mm/s ainda e zona C
    da ISO 10816-3) e nada na dinamica do sinal denuncia o problema. O que
    resta como evidencia e a divergencia em relacao ao sensor gemeo montado no
    mesmo conjunto, que na condicao normal acompanha com correlacao 0,99.
    """
    ganho = 1.0 + 0.40 * k * (1.0 + 0.02 * j["__perfil"])
    j["v_rms"] *= ganho
    j["a_rms"] *= ganho
    j["a_peak"] *= ganho
    return j


def _f6_parada_nao_programada(j, k, rng):
    """Perda abrupta de acionamento, mantendo a carcaca quente.

    A severidade controla QUANTO do acionamento se perde, o que cobre desde um
    acoplamento patinando ate a parada total:

        incipiente (k=0,35) -> o eixo cai a ~65% da rotacao (correia frouxa);
        moderada   (k=0,70) -> cai a ~30% (acoplamento rompendo);
        severa     (k=1,00) -> parada completa, v-RMS ~0,05 mm/s.

    Na severidade maxima esta e a assinatura mais interessante do catalogo: os
    valores absolutos ficam IDENTICOS aos de um motor normalmente desligado. A
    anomalia so existe porque o equipamento estava em regime no instante
    anterior -- contexto que apenas as features de janela movel carregam.
    """
    corte = int(len(j) * 0.15)
    n = len(j) - corte
    residual = 1.0 - k  # fracao do acionamento que sobrevive

    piso = rng.uniform(0.03, 0.06, n)
    j.loc[j.index[corte:], "v_rms"] = (
        j["v_rms"].iloc[corte:].to_numpy() * residual + piso * k
    )
    j.loc[j.index[corte:], "a_rms"] = j["a_rms"].iloc[corte:].to_numpy() * residual
    j.loc[j.index[corte:], "a_peak"] = j["a_peak"].iloc[corte:].to_numpy() * residual
    # Sem ventilacao forcada a carcaca nao esfria: ela ate sobe, o mesmo
    # "heat soak" observado no historico real depois da parada das 14:02.
    j.loc[j.index[corte:], "temp_c"] += np.linspace(0.0, 3.0 * k, n)
    return j


INJETORES = {
    "F1_DESBALANCEAMENTO": _f1_desbalanceamento,
    "F2_SOBREAQUECIMENTO": _f2_sobreaquecimento,
    "F3_ROLAMENTO": _f3_rolamento,
    "F4_SENSOR_TRAVADO": _f4_sensor_travado,
    "F5_DERIVA_SENSOR": _f5_deriva_sensor,
    "F6_PARADA_NAO_PROGRAMADA": _f6_parada_nao_programada,
}


# ─────────────────────────────────────────────────────────────────────────────
# MONTAGEM DA BANCADA
# ─────────────────────────────────────────────────────────────────────────────

#: Resolucao nativa de cada canal, deduzida do payload PDI: v-RMS, a-RMS e
#: a-Peak sao inteiros de 16 bits divididos por 100; a temperatura e um byte
#: inteiro em graus Celsius.
RESOLUCAO = {"v_rms": 0.01, "a_rms": 0.01, "a_peak": 0.01, "temp_c": 1.0}


def requantizar(df: pd.DataFrame) -> pd.DataFrame:
    """Devolve os canais perturbados a resolucao real do sensor.

    Passo indispensavel, descoberto ao inspecionar a atribuicao dos alertas.
    Multiplicar um canal por um fator continuo (que e o que os injetores fazem)
    produz valores com infinitas casas decimais. O sensor real entrega multiplos
    exatos de 0,01 mm/s, entao leituras iguais consecutivas acontecem o tempo
    todo -- e a feature ``frac_repetida`` mede exatamente isso.

    Sem requantizar, a injecao zerava ``frac_repetida`` e o detector passava a
    acusar as falhas F2 e F5 pela PERDA DE QUANTIZACAO, nao pela fisica da
    degradacao: acertava pelo motivo errado, e as metricas ficavam infladas por
    uma pista que nao existe em dado real.
    """
    df = df.copy()
    for canal, passo in RESOLUCAO.items():
        df[canal] = (df[canal] / passo).round() * passo
    return df


#: Duracao de cada episodio de falha injetado (s).
DURACAO_EPISODIO_S = 90.0

#: Espacamento entre episodios (s). Maior que a duracao, para sobrar contexto
#: saudavel entre eles e para a janela movel de 60 s se recuperar.
PERIODO_EPISODIO_S = 180.0

#: Zona cinza (s) apos o fim de cada episodio. As features de janela movel ainda
#: carregam amostras contaminadas, entao o rotulo ali e ambiguo: nem normal nem
#: anomalo. Esses pontos sao EXCLUIDOS das metricas, nunca contados como erro.
ZONA_CINZA_S = 60.0

#: Numero de posicionamentos independentes dos episodios dentro da particao de
#: teste. Cada repeticao desloca a grade de episodios, gerando carriers
#: saudaveis diferentes para o mesmo modo de falha.
N_REPETICOES = 3


def _marcar_episodios(
    g: pd.DataFrame, regime_alvo: str, deslocamento_s: float
) -> np.ndarray:
    """Marca as amostras que receberao a falha, dentro do regime alvo.

    Devolve um vetor booleano posicional. Os episodios sao colocados numa grade
    regular deslocada por ``deslocamento_s``, apenas sobre trechos contiguos do
    regime alvo com duracao suficiente.
    """
    seg = (g["ts"] - g["ts"].iloc[0]).dt.total_seconds().to_numpy()
    alvo = (g["regime"] == regime_alvo).to_numpy()
    marca = np.zeros(len(g), dtype=bool)

    for ini, fim in _blocos_contiguos(alvo):
        t0, t1 = seg[ini], seg[fim]
        if t1 - t0 < DURACAO_EPISODIO_S:
            continue
        inicio = t0 + (deslocamento_s % PERIODO_EPISODIO_S)
        while inicio + DURACAO_EPISODIO_S <= t1:
            dentro = (seg >= inicio) & (seg < inicio + DURACAO_EPISODIO_S)
            if dentro.sum() >= 20:
                marca |= dentro
            inicio += PERIODO_EPISODIO_S
    return marca


def construir_bancada(
    df_teste: pd.DataFrame, semente: int = SEMENTE
) -> pd.DataFrame:
    """Gera o conjunto de validacao com falhas injetadas.

    Recebe APENAS a particao de teste -- dado saudavel que o modelo nunca viu --
    e devolve, para cada combinacao (modo de falha x severidade x repeticao),
    uma copia integral da serie com episodios de falha inseridos ao longo dela.

    Pontos metodologicos que sustentam a validade da avaliacao:

    * **Serie continua, nao janelas soltas.** A falha e inserida no meio de uma
      corrida em andamento e a serie e mantida inteira. Se recortassemos janelas
      isoladas de 2 min, o detector de regime marcaria as bordas de cada recorte
      como TRANSIENTE e as janelas moveis comecariam sem historico -- artefatos
      do recorte, nao do equipamento.
    * **Perturbacao nos canais brutos.** As 16 features sao recalculadas do zero
      a partir dos canais ja perturbados. Alterar a feature diretamente seria
      trapaca: criaria incoerencias entre feature e sinal que qualquer detector
      acharia trivialmente.
    * **Regime recalculado.** Sem isso a falha F6 (parada nao programada)
      continuaria rotulada como OPERACAO com o motor ja imovel.
    * **Zona cinza excluida.** Nos 60 s seguintes ao fim de um episodio as
      janelas moveis ainda carregam amostras contaminadas. Esses pontos recebem
      ``anomalia = -1`` e sao descartados das metricas, em vez de virarem falso
      positivo artificial.
    * **Controle negativo.** A particao de teste sem nenhuma perturbacao entra
      no conjunto como cenario NORMAL, dando a taxa de falso positivo medida
      exatamente sobre a mesma base.

    Returns
    -------
    pd.DataFrame
        Colunas do ETL mais ``falha``, ``severidade``, ``repeticao``,
        ``cenario``, ``episodio`` e ``anomalia`` (1 = falha, 0 = normal,
        -1 = zona cinza a excluir).
    """
    rng = np.random.default_rng(semente)
    cenarios = []

    # ── Cenario de controle: a serie saudavel, intocada ──────────────────────
    controle = df_teste.copy()
    controle["falha"] = "NORMAL"
    controle["severidade"] = "nenhuma"
    controle["repeticao"] = 0
    controle["cenario"] = "NORMAL"
    controle["episodio"] = -1
    controle["anomalia"] = 0
    cenarios.append(controle)

    # ── Cenarios de falha ────────────────────────────────────────────────────
    for modo, meta in CATALOGO.items():
        for nome_sev, k in SEVERIDADES.items():
            for rep in range(N_REPETICOES):
                copia = []
                for _, g in df_teste.groupby(["ativo", "origem"], sort=False):
                    g = g.sort_values("ts").reset_index(drop=True).copy()
                    marca = _marcar_episodios(
                        g,
                        meta["regime_alvo"],
                        deslocamento_s=rep * PERIODO_EPISODIO_S / N_REPETICOES,
                    )
                    g["anomalia"] = 0
                    g["episodio"] = -1

                    seg = (g["ts"] - g["ts"].iloc[0]).dt.total_seconds().to_numpy()
                    for n_ep, (ini, fim) in enumerate(_blocos_contiguos(marca)):
                        trecho = g.loc[ini:fim].copy()
                        trecho["__perfil"] = _perfil(meta["perfil"], len(trecho), rng)
                        trecho = INJETORES[modo](trecho, k, rng)
                        g.loc[ini:fim, CANAIS] = trecho[CANAIS].to_numpy()
                        g.loc[ini:fim, "anomalia"] = 1
                        g.loc[ini:fim, "episodio"] = n_ep

                        # zona cinza logo apos o episodio
                        cinza = (seg > seg[fim]) & (
                            seg <= seg[fim] + ZONA_CINZA_S
                        )
                        g.loc[cinza & (g["anomalia"] == 0).to_numpy(), "anomalia"] = -1

                    copia.append(g)

                cen = pd.concat(copia, ignore_index=True)
                cen["falha"] = modo
                cen["severidade"] = nome_sev
                cen["repeticao"] = rep
                cen["cenario"] = f"{modo}|{nome_sev}|r{rep}"
                cenarios.append(cen)

    bancada = pd.concat(cenarios, ignore_index=True)

    # Limites fisicos do transdutor.
    bancada["v_rms"] = bancada["v_rms"].clip(0.0, 50.0)
    bancada["a_rms"] = bancada["a_rms"].clip(0.0, 16.0)
    bancada["a_peak"] = bancada["a_peak"].clip(0.0, 50.0)
    bancada["temp_c"] = bancada["temp_c"].clip(-20.0, 125.0)
    bancada = requantizar(bancada)

    # Recalcula regime e features. Cada cenario e uma serie independente, entao
    # ele entra na chave de agrupamento usada pelo ETL.
    bancada["origem"] = bancada["origem"] + "|" + bancada["cenario"]
    bancada = detectar_regime(bancada)
    bancada = engenharia_features(bancada)
    bancada["origem"] = bancada["origem"].str.split("|").str[0]
    return bancada


def particao_avaliacao(bancada: pd.DataFrame) -> pd.DataFrame:
    """Extrai de :func:`construir_bancada` o conjunto usado nas metricas.

    Cada cenario de falha e uma copia integral da serie de teste, entao as
    amostras saudaveis de dentro dos cenarios de falha sao replicas exatas das
    do cenario de controle -- contar as 54 copias inflaria a classe negativa em
    54 vezes e tornaria qualquer PR-AUC otimista e sem sentido.

    A particao de avaliacao usa, portanto:

        negativos -> apenas o cenario NORMAL (controle, sem perturbacao);
        positivos -> apenas as amostras efetivamente injetadas (anomalia = 1);
        descartados -> zona cinza (anomalia = -1) e replicas saudaveis.

    As replicas continuam no dataframe completo porque sao necessarias para os
    graficos de serie temporal, em que o episodio precisa aparecer no contexto.
    """
    negativos = bancada[(bancada.cenario == "NORMAL") & (bancada.anomalia == 0)]
    positivos = bancada[(bancada.cenario != "NORMAL") & (bancada.anomalia == 1)]
    return pd.concat([negativos, positivos], ignore_index=True)


def resumo_bancada(bancada: pd.DataFrame) -> pd.DataFrame:
    """Tabela-resumo da bancada, para o relatorio e os notebooks."""
    alvo = bancada[bancada.anomalia == 1].copy()
    alvo["ep_id"] = (
        alvo["cenario"] + "|" + alvo["ativo"] + "|" + alvo["episodio"].astype(str)
    )
    return (
        alvo.groupby(["falha", "severidade"])
        .agg(
            episodios=("ep_id", "nunique"),
            amostras=("ts", "size"),
            v_rms_med=("v_rms", "mean"),
            v_rms_max=("v_rms", "max"),
            temp_max=("temp_c", "max"),
            crest_med=("crest", "mean"),
        )
        .round(2)
        .reset_index()
    )
