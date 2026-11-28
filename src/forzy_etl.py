"""
forzy_etl.py
============
Sprint 3 - Forzy Promon | Motor WEG W22 3cv | FIAP IA 2025

Camada de ingestao e preparacao dos dados historicos reais da Forzy.

Responsabilidades:
    1. Ler o export historico do IO-Link Master (CSV) e decodificar o payload
       PDI cru, recuperando os 4 canais do sensor de vibracao.
    2. Ler o export da API REST da plataforma Forzy (XLSX) e normalizar para o
       mesmo schema.
    3. Segmentar o historico em regimes operacionais (PARADO / TRANSIENTE /
       OPERACAO) -- passo essencial para o baseline operacional, porque um
       motor parado com vibracao de 0,04 mm/s e NORMAL, nao anomalia.
    4. Construir as features de janela movel usadas pelos modelos.

Autores (Grupo):
    Paulo Gabriel Pessoa da Silva      - RM 566446
    Matheus Cardoso Gomes              - RM 564898
    Caique Signorelli e Sousa Salerno  - RM 563621
    Lucas Fuliaro Gambini              - RM 564750
    William Stahl Sanches Furquim Garcia - RM 562800
"""

from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES DE DOMINIO
# ─────────────────────────────────────────────────────────────────────────────

#: Nome logico de cada ativo monitorado. A Porta 1 e a Porta 2 do IO-Link
#: Master correspondem, respectivamente, aos ativos que a plataforma Forzy
#: expoe na API como "motor_1_s1" e "motor_2_s2".
ATIVOS = {1: "MOTOR-01", 2: "MOTOR-02"}

#: Fronteiras de regime em v-RMS [mm/s]. Escolhidas no vale do histograma de
#: v-RMS (ver notebook 01) e corroboradas por um GMM de 2 componentes que
#: separa a populacao "parado" (media 0,039 mm/s) da populacao "girando"
#: (media 2,61 mm/s).
LIMIAR_PARADO = 0.30    # abaixo disso o eixo esta imovel
LIMIAR_OPERACAO = 2.00  # acima disso o motor esta em regime

#: Duracao minima (s) que um trecho acima de LIMIAR_OPERACAO precisa ter para
#: ser considerado REGIME ESTACIONARIO. A analise temporal do historico mostra
#: acionamentos curtos ("jogging") em que o motor acelera ate ~5,8 mm/s e ja
#: desacelera, sem nunca estabilizar -- esses trechos sao rampa, nao regime.
DURACAO_MINIMA_REGIME_S = 60

#: Trechos descartados nas bordas de cada bloco de regime: a subida ate o plato
#: e o inicio da desaceleracao por inercia nao pertencem ao estado estacionario.
RAMPA_SUBIDA_S = 30
RAMPA_DESCIDA_S = 15

#: Margem (s) em torno de cada fronteira do estado PARADO marcada como
#: TRANSIENTE, para nao classificar um eixo ainda em desaceleracao como parado.
MARGEM_PARADO_S = 10

#: O canal a-Peak do sensor e "latched": ele so e recalculado a cada ~9 s
#: (v-RMS e a-RMS atualizam a cada ~0,6 s) e reporta 0 antes do primeiro
#: refresh de cada partida. Ver secao 5 do relatorio.
JANELA_FFILL_APEAK_S = 30

#: Janelas moveis usadas na engenharia de features.
JANELA_CURTA = "60s"    # tendencia mecanica (vibracao)
JANELA_LONGA = "300s"   # tendencia termica (a temperatura e um integrador)
JANELA_DELTA = "5s"     # velocidade de variacao instantanea

#: Janela efetiva minima (min) para estimar uma taxa de variacao. Abaixo disso
#: a divisao por dt e dominada pela quantizacao do sensor.
DT_MINIMO_TAXA_MIN = 1.0

#: a-RMS minimo (g) para o fator de crest ser fisicamente significativo. Com o
#: motor parado nao ha sinal de aceleracao e a razao a_peak/a_rms e ruido puro.
APEAK_A_RMS_MINIMO = 0.05

#: Colunas de sensor brutas, na ordem canonica.
CANAIS = ["v_rms", "a_rms", "a_peak", "temp_c"]

#: Vetor de features consumido pelos modelos de anomalia.
FEATURES = [
    "v_rms",                 # 1. velocidade de vibracao RMS [mm/s]
    "a_rms",                 # 2. aceleracao RMS [g]
    "a_peak",                # 3. aceleracao de pico [g]
    "temp_c",                # 4. temperatura da carcaca [C]
    "crest",                 # 5. a_peak / a_rms -- indicador de impacto
    "razao_av",              # 6. a_rms / v_rms -- conteudo de alta frequencia
    "v_roll_mean",           # 7. media movel 60 s de v-RMS
    "v_roll_std",            # 8. desvio movel 60 s de v-RMS -- instabilidade
    "v_roll_max",            # 9. maximo movel 60 s -- picos impulsivos
    "a_roll_mean",           # 10. media movel 60 s de a-RMS
    "a_roll_std",            # 11. desvio movel 60 s de a-RMS
    "crest_roll_mean",       # 12. media movel 60 s do fator de crest
    "temp_roll_mean",        # 13. media movel 300 s de temperatura
    "temp_slope",            # 14. taxa termica [C/min] -- sobreaquecimento
    "v_delta",               # 15. variacao de v-RMS em 5 s
    "frac_repetida",         # 16. fracao de leituras repetidas -- sensor travado
]

#: Rotulo textual de cada regime.
REGIMES = ["PARADO", "TRANSIENTE", "OPERACAO"]

#: Chave que identifica uma serie temporal continua. O historico IO-Link (maio
#: de 2026) e as coletas da API (agosto de 2026) sao do mesmo ativo mas estao
#: separados por tres meses: agrupar so por ``ativo`` faria as janelas moveis
#: atravessarem esse vazio e produziria features sem sentido fisico.
CHAVE_SERIE = ["ativo", "origem"]


# ─────────────────────────────────────────────────────────────────────────────
# 1. LEITURA DO HISTORICO IO-LINK (CSV)
# ─────────────────────────────────────────────────────────────────────────────

def _decodificar_pdi(serie_bytes: pd.Series) -> pd.DataFrame:
    """Decodifica o payload PDI de 16 bytes do sensor de vibracao IO-Link.

    O export do IO-Link Master traz, alem das colunas ja convertidas, o array
    bruto de Process Data In. Engenharia reversa do payload (validada contra
    as colunas convertidas do proprio arquivo) mostrou o seguinte mapa:

        bytes 0-1  (big-endian) / 100  ->  v-RMS   [mm/s]
        bytes 4-5  (big-endian) / 100  ->  a-RMS   [g]
        bytes 8-9  (big-endian) / 100  ->  a-Peak  [g]   <-- NAO exportado
        byte  13                       ->  Temperatura [C]

    O canal a-Peak nao aparece em nenhuma coluna convertida do CSV. Recupera-lo
    da o quarto canal fisico e habilita o fator de crest (a-Peak / a-RMS), que
    e o indicador precoce classico de falha de rolamento.

    Parameters
    ----------
    serie_bytes : pd.Series
        Coluna de strings no formato "0, 4, 100, 0, ... , 1, 0".

    Returns
    -------
    pd.DataFrame
        Colunas v_rms, a_rms, a_peak, temp_c.
    """
    b = serie_bytes.str.split(",", expand=True).astype(int)
    if b.shape[1] < 14:
        raise ValueError(f"Payload PDI com {b.shape[1]} bytes; esperados >= 14.")

    return pd.DataFrame(
        {
            "v_rms": (b[0] * 256 + b[1]) / 100.0,
            "a_rms": (b[4] * 256 + b[5]) / 100.0,
            "a_peak": (b[8] * 256 + b[9]) / 100.0,
            "temp_c": b[13].astype(float),
        },
        index=serie_bytes.index,
    )


def carregar_historico_csv(caminho: str) -> pd.DataFrame:
    """Le o export historico do IO-Link Master e devolve formato longo.

    O CSV tem 3 linhas de cabecalho (caminho da tag, nome amigavel, tipo) e
    usa ';' como separador. As duas portas viram duas linhas por instante no
    formato longo, o que simplifica todo o processamento a jusante.

    Returns
    -------
    pd.DataFrame
        Colunas: ts, ativo, v_rms, a_rms, a_peak, temp_c, origem.
    """
    bruto = pd.read_csv(caminho, sep=";", header=None, skiprows=3, decimal=".")
    bruto.columns = ["ts", "pdi1", "pdi2", "v1", "a1", "t1", "v2", "a2", "t2"]

    ts = pd.to_datetime(bruto["ts"])

    quadros = []
    for porta in (1, 2):
        canais = _decodificar_pdi(bruto[f"pdi{porta}"])
        canais.insert(0, "ativo", ATIVOS[porta])
        canais.insert(0, "ts", ts)
        quadros.append(canais)

    df = pd.concat(quadros, ignore_index=True)
    df["origem"] = "historico_iolink"
    return df.sort_values(["ativo", "ts"]).reset_index(drop=True)


# ─────────────────────────────────────────────────────────────────────────────
# 2. LEITURA DO EXPORT DA API FORZY (XLSX)
# ─────────────────────────────────────────────────────────────────────────────

def carregar_api_xlsx(caminho: str) -> pd.DataFrame:
    """Le o export de coletas da API REST da plataforma Forzy.

    Cada aba corresponde a um ativo e a coluna ``raw_payload`` guarda a
    resposta JSON crua do endpoint. Este arquivo NAO carrega o array PDI, logo
    o canal a_peak fica indisponivel (NaN) -- e usado apenas como conjunto de
    verificacao independente do baseline, nunca para treino.

    Returns
    -------
    pd.DataFrame
        Mesmo schema de :func:`carregar_historico_csv`, com a_peak = NaN.
    """
    xls = pd.ExcelFile(caminho)
    quadros = []

    for i, aba in enumerate(xls.sheet_names, start=1):
        d = xls.parse(aba)
        d = d[d["success"].astype(str).str.lower().isin(["sim", "true", "1"])]

        registros = []
        for bruto in d["raw_payload"].astype(str):
            # O arquivo foi salvo com encoding corrompido no acento de
            # "Aceleracao"; normalizamos a chave antes do parse do JSON.
            texto = re.sub(r'"Acelera[^"]*?o"', '"Aceleracao"', bruto)
            try:
                payload = json.loads(texto)
            except json.JSONDecodeError:
                continue
            # O JSON e {"dados1": {...}} ou {"dados2": {...}} -- pegamos o
            # unico valor do dicionario, seja qual for o nome da chave.
            medida = next(iter(payload.values()))
            registros.append(
                {
                    "v_rms": float(medida.get("Velocidade", np.nan)),
                    "a_rms": float(medida.get("Aceleracao", np.nan)),
                    "temp_c": float(medida.get("Temperatura", np.nan)),
                }
            )

        if not registros:
            continue

        bloco = pd.DataFrame(registros)
        bloco["a_peak"] = np.nan
        bloco["ts"] = pd.to_datetime(
            d["captured_at"].values[: len(bloco)], utc=True
        ).tz_convert(None)
        bloco["ativo"] = ATIVOS.get(i, f"MOTOR-{i:02d}")
        quadros.append(bloco)

    df = pd.concat(quadros, ignore_index=True)
    df["origem"] = "api_forzy"
    return df[["ts", "ativo", *CANAIS, "origem"]].sort_values(
        ["ativo", "ts"]
    ).reset_index(drop=True)


# ─────────────────────────────────────────────────────────────────────────────
# 3. LIMPEZA DO CANAL a-Peak
# ─────────────────────────────────────────────────────────────────────────────

def tratar_apeak(df: pd.DataFrame) -> pd.DataFrame:
    """Corrige o comportamento latched do canal a-Peak.

    Diagnostico: em 100% das amostras o a-Peak muda a cada ~9 s, enquanto
    v-RMS e a-RMS mudam a cada ~0,6 s. Enquanto a janela de pico do sensor nao
    fecha, o canal reporta 0 -- o que gera 1.257 amostras (Porta 1) em que
    a_peak = 0 com a_rms > 0, fisicamente impossivel ja que o pico nunca pode
    ser menor que o RMS.

    Tratamento: quando o eixo esta em movimento (a_rms > 0,05 g), um a_peak
    igual a 0 e tratado como ausente e preenchido para frente por ate 30 s.
    Com o motor parado, a_peak = 0 e a leitura correta e e mantida.
    """
    df = df.copy()
    em_movimento = df["a_rms"] > 0.05
    df.loc[em_movimento & (df["a_peak"] <= 0), "a_peak"] = np.nan

    partes = []
    for _, g in df.groupby(CHAVE_SERIE, sort=False):
        g = g.sort_values("ts").set_index("ts").copy()

        # Forward-fill limitado por TEMPO (nao por numero de amostras): so
        # aproveitamos a ultima leitura valida enquanto ela tiver menos de
        # 30 s de idade, ou seja, no maximo tres ciclos de refresh do sensor.
        instantes = g.index.to_series()
        idade = (
            instantes - instantes.where(g["a_peak"].notna()).ffill()
        ).dt.total_seconds()
        g["a_peak"] = g["a_peak"].ffill().where(idade <= JANELA_FFILL_APEAK_S)

        # Sobra o inicio de cada partida, antes do primeiro refresh do sensor:
        # preenchemos para tras dentro da mesma janela.
        g["a_peak"] = g["a_peak"].bfill(limit=30)
        partes.append(g.reset_index())

    return pd.concat(partes, ignore_index=True)


# ─────────────────────────────────────────────────────────────────────────────
# 4. SEGMENTACAO EM REGIMES OPERACIONAIS
# ─────────────────────────────────────────────────────────────────────────────

def _blocos_contiguos(mascara: np.ndarray) -> list[tuple[int, int]]:
    """Devolve os pares (inicio, fim) de cada trecho contiguo de ``True``.

    Indices posicionais e inclusivos nas duas pontas.
    """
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


def detectar_regime(df: pd.DataFrame) -> pd.DataFrame:
    """Classifica cada leitura em PARADO, TRANSIENTE ou OPERACAO.

    Este e o passo que sustenta todo o baseline operacional. Sem ele, um
    detector global marcaria as ~52% de leituras com o motor desligado como
    anomalia, quando na verdade desligar o motor e comportamento normal.

    O criterio primario e o v-RMS suavizado por mediana movel de 5 s (evita que
    um unico ruido troque o regime), mas nao basta olhar o valor instantaneo. O
    historico contem acionamentos curtos em que o motor sobe a ~5,8 mm/s e ja
    desacelera, sem jamais estabilizar. Por isso OPERACAO exige tres condicoes:

        1. v-RMS suavizado >= 2,00 mm/s;
        2. o trecho contiguo acima desse limiar dura pelo menos 60 s;
        3. a amostra nao esta nos 30 s de subida nem nos 15 s finais do trecho.

    O que sobra acima de 0,30 mm/s e TRANSIENTE (rampa de partida ou parada por
    inercia) -- um estado real do equipamento, porem nao estacionario, sobre o
    qual nao se deve emitir alarme de condicao.
    """
    partes = []
    for _, g in df.groupby(CHAVE_SERIE, sort=False):
        g = g.sort_values("ts").reset_index(drop=True).copy()

        # Toda a logica abaixo e POSICIONAL, nao por rotulo: o historico contem
        # timestamps duplicados (duas leituras no mesmo milissegundo), e indexar
        # por data quebraria com "Reindexing only valid with unique index".
        segundos = (g["ts"] - g["ts"].iloc[0]).dt.total_seconds().to_numpy()
        v_suave = (
            g.set_index("ts")["v_rms"]
            .rolling(JANELA_DELTA, min_periods=1)
            .median()
            .to_numpy()
        )

        regime = np.full(len(g), "TRANSIENTE", dtype=object)
        regime[v_suave < LIMIAR_PARADO] = "PARADO"

        # Condicoes 2 e 3: percorre cada trecho contiguo acima do limiar de
        # operacao e so promove a OPERACAO o miolo dos trechos longos.
        for ini, fim in _blocos_contiguos(v_suave >= LIMIAR_OPERACAO):
            if segundos[fim] - segundos[ini] < DURACAO_MINIMA_REGIME_S:
                continue  # acionamento curto: e rampa, nao regime
            miolo = (segundos >= segundos[ini] + RAMPA_SUBIDA_S) & (
                segundos <= segundos[fim] - RAMPA_DESCIDA_S
            )
            miolo[:ini] = False
            miolo[fim + 1:] = False
            regime[miolo] = "OPERACAO"

        # Margem de seguranca nas fronteiras do estado PARADO: um eixo ainda
        # desacelerando pode cruzar 0,30 mm/s antes de realmente parar.
        e_parado = regime == "PARADO"
        fronteiras = np.flatnonzero(e_parado[1:] != e_parado[:-1]) + 1
        for i in fronteiras:
            perto = (np.abs(segundos - segundos[i]) <= MARGEM_PARADO_S) & (
                regime != "OPERACAO"
            )
            regime[perto] = "TRANSIENTE"

        g["regime"] = regime
        g["bloco"] = (
            pd.Series(regime).ne(pd.Series(regime).shift()).cumsum().to_numpy()
        )
        partes.append(g)

    return pd.concat(partes, ignore_index=True)


# ─────────────────────────────────────────────────────────────────────────────
# 5. ENGENHARIA DE FEATURES
# ─────────────────────────────────────────────────────────────────────────────

def _inclinacao_temporal(serie: pd.Series, janela: str) -> pd.Series:
    """Taxa de variacao [unidade/min] estimada sobre uma janela temporal.

    Usa a diferenca entre o valor atual e o valor no inicio da janela dividida
    pelo intervalo real -- robusto a amostragem irregular, ao contrario de um
    ``diff()`` simples. E a feature que captura a rampa termica lenta do modo
    de falha de sobreaquecimento.
    """
    primeiro = lambda s: s.rolling(janela, min_periods=1).apply(  # noqa: E731
        lambda x: x[0], raw=True
    )
    valor_inicial = primeiro(serie)
    # rolling() nao opera sobre datetime64. Convertemos para segundos decorridos
    # com ``total_seconds()`` em vez de ``astype("int64")``: o indice deste
    # dataset e datetime64[us], nao [ns], e assumir a unidade errada faria a
    # taxa sair 1.000 vezes menor.
    segundos = pd.Series(
        (serie.index - serie.index[0]).total_seconds(), index=serie.index
    )
    dt_min = (segundos - primeiro(segundos)) / 60.0

    taxa = (serie - valor_inicial) / dt_min.replace(0.0, np.nan)
    # Guarda numerica: com menos de 1 minuto de janela efetiva a taxa e
    # dominada pela quantizacao do sensor (a temperatura e inteira, 1 C de
    # resolucao) e produziria valores absurdos. Nesses pontos a taxa e 0.
    taxa[dt_min < DT_MINIMO_TAXA_MIN] = 0.0
    return taxa.fillna(0.0)


def engenharia_features(df: pd.DataFrame) -> pd.DataFrame:
    """Cria as 16 features de :data:`FEATURES` por ativo.

    Todas as janelas sao BASEADAS EM TEMPO (``rolling('60s')``), nunca em
    numero de amostras. O historico e amostrado de forma irregular -- mediana
    de 0,60 s entre leituras, mas com lacunas de ate 228 s -- e uma janela de
    N amostras teria duracao fisica variavel, misturando escalas de tempo
    diferentes no mesmo vetor de features.
    """
    partes = []
    for _, g in df.groupby(CHAVE_SERIE, sort=False):
        g = g.sort_values("ts").set_index("ts").copy()

        # O fator de crest so faz sentido com o eixo em movimento. Com o motor
        # parado (a_rms ~ 0) a razao a_peak/a_rms seria ruido dividido por
        # ruido, entao a fixamos em 0 -- que e o valor coerente com "nao ha
        # impacto mecanico algum acontecendo".
        g["crest"] = np.where(
            g["a_rms"] >= APEAK_A_RMS_MINIMO, g["a_peak"] / g["a_rms"], 0.0
        )
        g["razao_av"] = g["a_rms"] / g["v_rms"].clip(lower=1e-2)

        curta = lambda c: g[c].rolling(JANELA_CURTA, min_periods=1)  # noqa: E731
        g["v_roll_mean"] = curta("v_rms").mean()
        g["v_roll_std"] = curta("v_rms").std().fillna(0.0)
        g["v_roll_max"] = curta("v_rms").max()
        g["a_roll_mean"] = curta("a_rms").mean()
        g["a_roll_std"] = curta("a_rms").std().fillna(0.0)
        g["crest_roll_mean"] = curta("crest").mean()

        g["temp_roll_mean"] = g["temp_c"].rolling(JANELA_LONGA, min_periods=1).mean()
        g["temp_slope"] = _inclinacao_temporal(g["temp_c"], JANELA_LONGA)

        v_antes = g["v_rms"].rolling(JANELA_DELTA, min_periods=1).apply(
            lambda x: x[0], raw=True
        )
        g["v_delta"] = g["v_rms"] - v_antes

        # Fracao de leituras identicas a anterior dentro da janela de 60 s.
        # Um sensor saudavel em regime praticamente nunca repete o v-RMS (565
        # valores distintos no historico); um sensor travado repete sempre. E a
        # unica feature do conjunto que enxerga a falha de instrumentacao, em
        # que os valores continuam plausiveis mas a variabilidade some.
        repetiu = (g["v_rms"].diff() == 0).astype(float)
        g["frac_repetida"] = repetiu.rolling(JANELA_CURTA, min_periods=1).mean()

        partes.append(g.reset_index())

    out = pd.concat(partes, ignore_index=True)
    # O crest so existe onde ha a_peak valido; onde nao ha, o valor neutro e a
    # mediana do proprio regime (imputacao sem vazamento entre regimes).
    for col in ("crest", "crest_roll_mean"):
        out[col] = out.groupby("regime")[col].transform(
            lambda s: s.fillna(s.median())
        ).fillna(0.0)
    out[FEATURES] = out[FEATURES].replace([np.inf, -np.inf], np.nan)
    out[FEATURES] = out.groupby("regime")[FEATURES].transform(
        lambda s: s.fillna(s.median())
    ).fillna(0.0)
    return out


# ─────────────────────────────────────────────────────────────────────────────
# 6. PIPELINE COMPLETO
# ─────────────────────────────────────────────────────────────────────────────

def preparar(caminho_csv: str, caminho_xlsx: str | None = None) -> pd.DataFrame:
    """Executa o pipeline completo: carga -> a-Peak -> regime -> features."""
    df = carregar_historico_csv(caminho_csv)
    if caminho_xlsx:
        df = pd.concat([df, carregar_api_xlsx(caminho_xlsx)], ignore_index=True)
    df = tratar_apeak(df)
    df = detectar_regime(df)
    df = engenharia_features(df)
    return df


def resumo_regimes(df: pd.DataFrame) -> pd.DataFrame:
    """Tabela-resumo de blocos de regime -- usada na EDA e no relatorio."""
    g = df.groupby([*CHAVE_SERIE, "bloco"], sort=False).agg(
        regime=("regime", "first"),
        inicio=("ts", "min"),
        fim=("ts", "max"),
        n=("ts", "size"),
        v_med=("v_rms", "mean"),
        a_med=("a_rms", "mean"),
        temp_med=("temp_c", "mean"),
    )
    g["dur_min"] = (g["fim"] - g["inicio"]).dt.total_seconds() / 60.0
    return g.reset_index()


if __name__ == "__main__":
    import os

    base = os.path.join(os.path.dirname(__file__), "..", "dados")
    df = preparar(
        os.path.join(base, "History_32026-05-19T11-46-10-920.csv"),
        os.path.join(base, "forzy_data.xlsx"),
    )
    print(f"Linhas: {len(df):,} | ativos: {df.ativo.nunique()}")
    print(df.groupby(["origem", "regime"]).size().to_string())
    print("\nFeatures:", len(FEATURES))
    print(df[FEATURES].describe().round(3).to_string())
