"""
forzy_modelos.py
================
Sprint 3 - Forzy Promon | Motor WEG W22 3cv | FIAP IA 2025

Baseline operacional e modelos de deteccao de anomalias.

Arquitetura
-----------
Os tres detectores compartilham a mesma estrutura -- e essa estrutura E o
baseline operacional pedido no entregavel 4:

    UM MODELO POR ATIVO E POR REGIME OPERACIONAL, treinado SO com dado
    saudavel -- seis modelos ao todo (2 motores x 3 regimes).

Motivo: as distribuicoes de PARADO e OPERACAO nao se sobrepoem em nada. Um
motor parado tem v-RMS de 0,049 mm/s; em regime, 6,50 mm/s. Um unico modelo
global teria que aceitar as duas populacoes, e entao aceitaria tambem tudo que
existe entre elas -- justamente onde vivem as falhas de perda de acionamento.
Pior: como o historico tem 52% de amostras com o motor desligado, um detector
global classificaria "motor desligado" como o comportamento mais normal que
existe e dispararia alarme toda vez que o motor fosse ligado.

O regime TRANSIENTE (partida e parada por inercia) e pontuado mas nao gera
alarme, seguindo a pratica corrente em monitoramento de condicao: nao se avalia
a saude de uma maquina durante a aceleracao.

Normalizacao dos scores
-----------------------
Cada modelo produz um score numa escala propria (distancia de Mahalanobis, path
length da floresta, erro de reconstrucao). Para compara-los -- e para dar ao
agente conversacional um numero interpretavel -- todos sao convertidos para a
mesma escala relativa ao proprio baseline saudavel:

    score_norm = (score_bruto - p50_saudavel) / (p_limiar_saudavel - p50_saudavel)

Assim ``score_norm = 1,0`` cai exatamente no ponto de operacao escolhido -- o
percentil PERCENTIL_LIMIAR do comportamento normal daquele ativo naquele regime
--, qualquer que seja o modelo. Acima de 1 e desvio.

Os percentis nao sao medidos no proprio dado de ajuste: vem de uma calibracao
cruzada em dobras contiguas no tempo (ver N_DOBRAS_CALIBRACAO), sem a qual o
limiar sai otimista ou pessimista por um fator grande.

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
from sklearn.covariance import MinCovDet
from sklearn.ensemble import IsolationForest

from forzy_etl import FEATURES

SEMENTE = 42

#: Regimes que recebem um modelo proprio. TRANSIENTE tambem e modelado: uma
#: perda parcial de acionamento derruba o v-RMS para a faixa de transiente, e
#: sem um modelo ali essa falha simplesmente nao seria pontuada.
REGIMES_MODELADOS = ("PARADO", "TRANSIENTE", "OPERACAO")

#: Regimes em que um alarme e efetivamente emitido em producao. Durante a
#: partida e a parada por inercia a assinatura de vibracao varia legitimamente
#: em uma ordem de grandeza; a pratica corrente em monitoramento de condicao e
#: suprimir o alarme e apenas registrar o score.
REGIMES_ALARMAVEIS = ("PARADO", "OPERACAO")

#: Piso do desvio usado na padronizacao, como fracao do desvio GLOBAL daquela
#: feature. Dentro de um unico regime varias features sao quase constantes
#: (a-RMS com o motor parado tem desvio de 0,001 g); dividir por esse desvio
#: transformaria ruido de quantizacao em z-scores de centenas e faria o score
#: explodir para a casa dos milhoes.
PISO_ESCALA = 0.05

#: Limite do z-score apos a padronizacao. Preserva a ordenacao das anomalias --
#: o que importa para PR-AUC e para o ranking -- sem deixar uma unica feature
#: saturada dominar o score inteiro.
LIMITE_Z = 10.0

#: Numero de dobras da CALIBRACAO CRUZADA dos limiares.
#:
#: O limiar de alarme e um percentil alto do score em condicao normal, e
#: estima-lo bem foi a parte mais dificil deste trabalho. Duas abordagens
#: obvias falham, as duas medidas neste conjunto:
#:
#:   * Separacao cronologica simples (ultimos 20% do treino): em OPERACAO isso
#:     cai numa fatia de 2 min 42 s de uma unica corrida, com desvio de v-RMS de
#:     0,052 mm/s contra 0,741 do restante -- 14 vezes mais estreita. O limiar
#:     sai altissimo e o detector para de alarmar (recall macro 0,12).
#:   * Separacao aleatoria: os pontos de calibracao ficam intercalados no tempo
#:     com os de ajuste, praticamente identicos a eles. O modelo os reconstroi
#:     bem demais, o limiar sai baixo e o falso positivo real chega a 28%.
#:
#: A calibracao cruzada resolve as duas: o treino de cada regime e dividido em
#: 5 dobras CONTIGUAS no tempo; cada dobra e pontuada por um modelo ajustado sem
#: ela; os scores fora-da-dobra sao entao reunidos. O resultado e uma amostra de
#: scores que e ao mesmo tempo fora da amostra (como na separacao cronologica) e
#: representativa de todo o periodo (como na aleatoria).
N_DOBRAS_CALIBRACAO = 5

#: Percentil do score saudavel que define o PONTO DE OPERACAO. O score e
#: normalizado para que 1,0 caia exatamente neste percentil, de modo que
#: "score >= 1" signifique sempre "fora do ponto de operacao", qualquer que
#: seja o modelo.
#:
#: O valor 99 foi escolhido A PRIORI, pelo custo relativo dos dois erros, e
#: depois verificado: ele entrega 0,55% de falso positivo real contra 1%
#: nominal -- calibracao boa, com folga do lado seguro.
#:
#: Tambem medimos o percentil 95, que pareceria a escolha natural para uma
#: aplicacao em que perder uma falha custa mais que uma inspecao a toa. Ele NAO
#: se sustenta neste conjunto: entrega 13,9% de falso positivo real contra 5%
#: nominal, um fator de 2,8. O motivo e informativo por si so -- a distribuicao
#: de scores saudaveis fora-da-dobra tem cauda pesada mas corpo estreito, e o
#: corpo e justamente onde o percentil 95 cai. Com apenas ~19 min de regime
#: estacionario por motor, a faixa central do normal esta subamostrada, e a
#: extrapolacao para percentis medianos e menos confiavel que para os extremos.
#:
#: Quem quiser mais sensibilidade nao deve mexer aqui as cegas: a curva de
#: operacao (secao 7 do relatorio) mostra o recall disponivel em cada nivel de
#: falso positivo, medido e nao extrapolado.
PERCENTIL_LIMIAR = 99

#: Faixas de severidade em unidades de ``score_norm``, onde 1,0 e o ponto de
#: operacao definido por :data:`PERCENTIL_LIMIAR`.
FAIXAS_SEVERIDADE = [
    (1.0, "NORMAL"),
    (2.0, "ATENCAO"),
    (4.0, "ALERTA"),
    (np.inf, "CRITICO"),
]


# ─────────────────────────────────────────────────────────────────────────────
# DIVISAO TREINO / TESTE
# ─────────────────────────────────────────────────────────────────────────────

def dividir_cronologico(
    df: pd.DataFrame, frac_treino: float = 0.70, por_bloco: bool = True
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Divide o historico saudavel em treino e teste respeitando o tempo.

    Parameters
    ----------
    por_bloco : bool
        Se ``True`` (padrao), o corte de 70/30 e aplicado DENTRO de cada bloco
        contiguo de regime. Se ``False``, e um unico corte cronologico global.

    Por que o corte por bloco e o padrao
    ------------------------------------
    O historico contem apenas dois trechos de regime estacionario por ativo: um
    de 2,5 min e outro de 15,7 min. Um corte global mandaria todo o final da
    corrida longa para o teste -- justamente o trecho em que o motor ja aqueceu
    e o v-RMS assentou de 7,0 para 6,4 mm/s. O modelo nunca teria visto essa
    condicao termica e marcaria como anomalia uma deriva perfeitamente normal:
    seria um falso positivo causado por cobertura insuficiente do treino, nao
    por falha do detector.

    Cortar dentro de cada bloco preserva a ordem cronologica localmente e
    garante que os dois estados termicos aparecam nas duas particoes. A versao
    com ``por_bloco=False`` e avaliada como analise de sensibilidade na secao 7
    do relatorio, e a diferenca entre as duas e discutida abertamente.
    """
    chave = ["ativo", "origem", "bloco"] if por_bloco else ["ativo", "origem"]
    treino, teste = [], []
    for _, g in df.groupby(chave, sort=False):
        g = g.sort_values("ts")
        corte = int(len(g) * frac_treino)
        treino.append(g.iloc[:corte])
        teste.append(g.iloc[corte:])
    return (
        pd.concat(treino, ignore_index=True),
        pd.concat(teste, ignore_index=True),
    )


# ─────────────────────────────────────────────────────────────────────────────
# AUTOENCODER (PyTorch)
# ─────────────────────────────────────────────────────────────────────────────

def _construir_autoencoder(n_entrada: int, semente: int):
    """Autoencoder denso 16 -> 8 -> 4 -> 8 -> 16.

    O gargalo de 4 neuronios forca a rede a aprender uma representacao compacta
    do funcionamento normal. Com 4 dimensoes latentes para 16 features, ela so
    consegue reconstruir bem o que for redundante -- e o comportamento saudavel
    e altamente redundante (v-RMS, a-RMS e a-Peak sao quase colineares em
    regime, com correlacao acima de 0,98). Um padrao que quebre essa redundancia
    nao cabe no gargalo e sai com erro de reconstrucao alto.

    A rede e pequena de proposito: ha entre 1.100 e 2.100 amostras saudaveis
    de treino por ativo e regime. Uma rede maior decoraria o conjunto e
    reconstruiria bem ate as
    anomalias, que e o modo de falha classico de autoencoder para deteccao.
    """
    import torch
    from torch import nn

    torch.manual_seed(semente)
    return nn.Sequential(
        nn.Linear(n_entrada, 8),
        nn.ReLU(),
        nn.Linear(8, 4),
        nn.ReLU(),
        nn.Linear(4, 8),
        nn.ReLU(),
        nn.Linear(8, n_entrada),
    )


def _treinar_autoencoder(
    X: np.ndarray, semente: int, epocas: int = 400, paciencia: int = 40
):
    """Treina o autoencoder com early stopping sobre 20% do dado saudavel."""
    import torch
    from torch import nn

    torch.manual_seed(semente)
    rng = np.random.default_rng(semente)

    idx = rng.permutation(len(X))
    n_val = max(1, int(0.2 * len(X)))
    Xv = torch.tensor(X[idx[:n_val]], dtype=torch.float32)
    Xt = torch.tensor(X[idx[n_val:]], dtype=torch.float32)

    modelo = _construir_autoencoder(X.shape[1], semente)
    otim = torch.optim.Adam(modelo.parameters(), lr=1e-3, weight_decay=1e-5)
    criterio = nn.MSELoss()

    melhor, melhor_estado, sem_melhora = np.inf, None, 0
    historico = []
    lote = 128

    for _ in range(epocas):
        modelo.train()
        ordem = torch.randperm(len(Xt))
        for i in range(0, len(Xt), lote):
            b = Xt[ordem[i : i + lote]]
            otim.zero_grad()
            perda = criterio(modelo(b), b)
            perda.backward()
            otim.step()

        modelo.eval()
        with torch.no_grad():
            perda_val = criterio(modelo(Xv), Xv).item()
            perda_tr = criterio(modelo(Xt), Xt).item()
        historico.append((perda_tr, perda_val))

        if perda_val < melhor - 1e-6:
            melhor, sem_melhora = perda_val, 0
            melhor_estado = {k: v.clone() for k, v in modelo.state_dict().items()}
        else:
            sem_melhora += 1
            if sem_melhora >= paciencia:
                break

    if melhor_estado is not None:
        modelo.load_state_dict(melhor_estado)
    modelo.eval()
    return modelo, historico


def _erro_reconstrucao(modelo, X: np.ndarray) -> np.ndarray:
    """Erro quadratico POR FEATURE -- e dele que sai a atribuicao do alerta."""
    import torch

    with torch.no_grad():
        Xt = torch.tensor(X, dtype=torch.float32)
        return ((modelo(Xt) - Xt) ** 2).numpy()


def agregar_erro(erros: np.ndarray) -> np.ndarray:
    """Reduz o erro por feature a um score escalar: media MAIS maximo.

    O erro quadratico medio -- a agregacao classica de autoencoder -- dilui um
    desvio concentrado. O sensor travado (modo F4) desloca UMA feature das 16,
    a ``frac_repetida``, cujo erro de reconstrucao chega a 132 vezes o normal;
    diluido em 16 termos, isso mal move a media, e o recall desse modo fica em
    0,01 no ponto de operacao de 1% de falso positivo.

    Somar o maximo recupera exatamente esse caso, sem perder o anterior: a
    media continua respondendo a desvios difusos, espalhados por muitos canais
    (desbalanceamento, sobreaquecimento), e o maximo responde a desvios
    concentrados num unico canal (falha de instrumentacao). Medido em falso
    positivo equiparado de 1%, o recall do modo F4 sobe de 0,01 para 0,42 e o
    recall macro de 0,493 para 0,604.

    A soma nao precisa de pesos porque o resultado e normalizado logo depois
    pelos percentis do proprio score em condicao saudavel.
    """
    return erros.mean(axis=1) + erros.max(axis=1)


# ─────────────────────────────────────────────────────────────────────────────
# DETECTOR
# ─────────────────────────────────────────────────────────────────────────────

class DetectorAnomalias:
    """Detector de anomalias por regime operacional.

    Parameters
    ----------
    tipo : {'mahalanobis', 'isolation_forest', 'autoencoder'}
        * ``mahalanobis`` -- baseline estatistico. Distancia de Mahalanobis
          robusta (MinCovDet), que mede o quanto uma leitura se afasta do centro
          da nuvem saudavel LEVANDO EM CONTA as correlacoes entre sensores. E a
          formalizacao multivariada dos "limites estatisticos" e a referencia
          contra a qual o ganho dos modelos de ML precisa ser justificado.
        * ``isolation_forest`` -- ML. Isola pontos por particoes aleatorias:
          quanto menos cortes forem necessarios para separar uma amostra do
          resto, mais anomala ela e. Nao assume distribuicao nenhuma, o que
          importa aqui porque varias features (crest, temp_slope) sao bem
          assimetricas.
        * ``autoencoder`` -- DL. Rede que aprende a reconstruir o normal; o erro
          de reconstrucao e o score. Unico dos tres que da atribuicao nativa por
          sensor, porque o erro e calculado feature a feature.

    por_ativo : bool
        Se ``True`` (padrao), cada ativo ganha o proprio conjunto de modelos --
        um por regime. Os dois motores da bancada tem assinaturas distintas
        (MOTOR-02 opera 4,4 C mais quente e vibra 0,18 mm/s a mais que o MOTOR-01),
        e um modelo unico precisa alargar o envelope do normal para abrigar os
        dois, perdendo sensibilidade.

        Medido em FPR equiparado de 1%, o recall macro do autoencoder sobe de
        0,509 (agrupado) para 0,620 (por ativo) -- 22% de ganho relativo. E o
        que se faz em monitoramento de condicao real: cada maquina tem a sua
        propria linha de base.
    """

    def __init__(self, tipo: str, semente: int = SEMENTE, por_ativo: bool = True):
        if tipo not in ("mahalanobis", "isolation_forest", "autoencoder"):
            raise ValueError(f"Tipo desconhecido: {tipo}")
        self.tipo = tipo
        self.semente = semente
        self.por_ativo = por_ativo
        self.escaladores: dict[str, dict[str, np.ndarray]] = {}
        self.modelos: dict[str, object] = {}
        self.precisoes: dict[str, np.ndarray] = {}
        self.calibracao: dict[str, dict[str, float]] = {}
        self.perfil_saudavel: dict[str, pd.DataFrame] = {}
        self.historico_treino: dict[str, list] = {}

    def _chaves(self, df: pd.DataFrame) -> pd.Series:
        """Chave do modelo de cada amostra: (ativo, regime) ou so o regime."""
        if self.por_ativo:
            return df["ativo"].astype(str) + "|" + df["regime"].astype(str)
        return df["regime"].astype(str)

    @staticmethod
    def _regime_da_chave(chave: str) -> str:
        return chave.split("|")[-1]

    # ── treino ──────────────────────────────────────────────────────────────
    def fit(self, df_treino: pd.DataFrame) -> "DetectorAnomalias":
        """Ajusta um modelo por ativo e regime usando SOMENTE dado saudavel.

        Para cada chave o procedimento tem tres etapas:

            1. escala robusta (mediana e desvio com piso) sobre todo o dado;
            2. calibracao cruzada em 5 dobras contiguas no tempo, que produz os
               percentis p50/p99 do score em condicao normal fora da amostra;
            3. ajuste do modelo definitivo sobre todo o dado da chave.
        """
        # Desvio global de cada feature, usado como piso da escala por regime.
        desvio_global = df_treino[FEATURES].std().replace(0.0, 1.0).to_numpy()

        df_treino = df_treino.assign(__chave=self._chaves(df_treino))
        chaves = [
            k for k in df_treino["__chave"].unique()
            if self._regime_da_chave(k) in REGIMES_MODELADOS
        ]

        for chave in sorted(chaves):
            sub = df_treino[df_treino["__chave"] == chave].sort_values("ts")
            if len(sub) < 80:
                continue

            X = sub[FEATURES].to_numpy(dtype=float)
            self.escaladores[chave] = {
                "centro": np.median(X, axis=0),
                "escala": np.maximum(X.std(axis=0), PISO_ESCALA * desvio_global),
            }
            Z = self._aplicar_escala(X, chave)

            bruto_oof = self._scores_fora_da_dobra(Z)
            nucleo = self._ajustar_nucleo(Z)
            self._guardar_nucleo(chave, nucleo)

            p50, p_lim = np.percentile(bruto_oof, [50, PERCENTIL_LIMIAR])
            self.calibracao[chave] = {
                "p50": float(p50),
                "p_limiar": float(p_lim),
                "percentil_limiar": PERCENTIL_LIMIAR,
                "escala": float(max(p_lim - p50, 1e-9)),
                "n_treino": int(len(X)),
                "n_dobras": N_DOBRAS_CALIBRACAO,
            }

            # Perfil saudavel por feature: mediana e desvio robusto (MAD). E a
            # base da atribuicao "qual sensor causou o alerta".
            mediana = sub[FEATURES].median()
            mad = (sub[FEATURES] - mediana).abs().median() * 1.4826
            piso_mad = pd.Series(PISO_ESCALA * desvio_global, index=FEATURES)
            self.perfil_saudavel[chave] = pd.DataFrame(
                {"mediana": mediana, "desvio": np.maximum(mad, piso_mad)}
            )
        return self

    # ── nucleo: ajustar e pontuar, sem estado ───────────────────────────────
    def _ajustar_nucleo(self, Z: np.ndarray) -> dict:
        """Ajusta o modelo daquele tipo sobre features ja padronizadas."""
        if self.tipo == "mahalanobis":
            mcd = MinCovDet(
                support_fraction=0.85, random_state=self.semente
            ).fit(Z)
            # A covariancia e deficiente de posto: dentro de um regime varias
            # features sao colineares (v_rms e v_roll_mean, por exemplo). Uma
            # crista proporcional ao traco a torna inversivel sem distorcer as
            # direcoes bem determinadas.
            cov = mcd.covariance_
            crista = 1e-4 * np.trace(cov) / cov.shape[0]
            return {
                "centro": mcd.location_,
                "precisao": np.linalg.pinv(cov + crista * np.eye(cov.shape[0])),
            }
        if self.tipo == "isolation_forest":
            return {
                "floresta": IsolationForest(
                    n_estimators=300,
                    max_samples=min(512, len(Z)),
                    contamination=0.01,
                    random_state=self.semente,
                    n_jobs=-1,
                ).fit(Z)
            }
        rede, historico = _treinar_autoencoder(Z, self.semente)
        return {"rede": rede, "historico": historico}

    def _pontuar_nucleo(self, nucleo: dict, Z: np.ndarray) -> np.ndarray:
        """Score bruto, na escala nativa do modelo."""
        if self.tipo == "mahalanobis":
            d = Z - nucleo["centro"]
            return np.einsum("ij,jk,ik->i", d, nucleo["precisao"], d)
        if self.tipo == "isolation_forest":
            return -nucleo["floresta"].score_samples(Z)
        return agregar_erro(_erro_reconstrucao(nucleo["rede"], Z))

    def _guardar_nucleo(self, chave: str, nucleo: dict) -> None:
        if self.tipo == "mahalanobis":
            self.modelos[chave] = nucleo["centro"]
            self.precisoes[chave] = nucleo["precisao"]
        elif self.tipo == "isolation_forest":
            self.modelos[chave] = nucleo["floresta"]
        else:
            self.modelos[chave] = nucleo["rede"]
            self.historico_treino[chave] = nucleo["historico"]

    def _scores_fora_da_dobra(self, Z: np.ndarray) -> np.ndarray:
        """Scores fora-da-dobra com dobras CONTIGUAS no tempo.

        Cada uma das 5 dobras e pontuada por um modelo que nao a viu. Como as
        dobras sao contiguas, o modelo que pontua uma dobra foi ajustado em
        outros trechos temporais -- e nao em vizinhos imediatos, como
        aconteceria com dobras aleatorias. O conjunto resultante e fora da
        amostra e cobre todo o periodo de treino.
        """
        n = len(Z)
        limites = np.linspace(0, n, N_DOBRAS_CALIBRACAO + 1).astype(int)
        scores = np.empty(n, dtype=float)

        for i in range(N_DOBRAS_CALIBRACAO):
            ini, fim = limites[i], limites[i + 1]
            if fim <= ini:
                continue
            fora = np.ones(n, dtype=bool)
            fora[ini:fim] = False
            if fora.sum() < 40:
                scores[ini:fim] = np.nan
                continue
            nucleo = self._ajustar_nucleo(Z[fora])
            scores[ini:fim] = self._pontuar_nucleo(nucleo, Z[ini:fim])

        return scores[np.isfinite(scores)]

    def _aplicar_escala(self, X: np.ndarray, regime: str) -> np.ndarray:
        """Padroniza pela mediana e pelo desvio com piso, e limita o z-score."""
        e = self.escaladores[regime]
        Z = (X - e["centro"]) / e["escala"]
        return np.clip(np.nan_to_num(Z, nan=0.0, posinf=0.0, neginf=0.0),
                       -LIMITE_Z, LIMITE_Z)

    def _nucleo(self, chave: str) -> dict:
        """Remonta o dicionario de nucleo a partir do estado persistido."""
        if self.tipo == "mahalanobis":
            return {"centro": self.modelos[chave], "precisao": self.precisoes[chave]}
        if self.tipo == "isolation_forest":
            return {"floresta": self.modelos[chave]}
        return {"rede": self.modelos[chave]}

    # ── inferencia ──────────────────────────────────────────────────────────
    def score(self, df: pd.DataFrame) -> pd.Series:
        """Score normalizado. 1,0 = percentil 99 do saudavel daquele regime."""
        saida = pd.Series(np.nan, index=df.index, dtype=float)
        chaves = self._chaves(df)
        for regime, modelo in self.modelos.items():
            m = (chaves == regime).to_numpy()
            if not m.any():
                continue
            Z = self._padronizar(df.loc[m], regime)
            bruto = self._pontuar_nucleo(self._nucleo(regime), Z)
            cal = self.calibracao[regime]
            saida.loc[m] = (bruto - cal["p50"]) / cal["escala"]
        return saida

    def _padronizar(self, sub: pd.DataFrame, regime: str) -> np.ndarray:
        return self._aplicar_escala(sub[FEATURES].to_numpy(dtype=float), regime)

    @staticmethod
    def severidade(scores: pd.Series) -> pd.Series:
        """Traduz o score numerico em nivel de severidade para o operador."""
        rotulos = pd.Series("NAO_AVALIADO", index=scores.index, dtype=object)
        for limite, nome in reversed(FAIXAS_SEVERIDADE):
            rotulos[scores < limite] = nome
        rotulos[scores.isna()] = "NAO_AVALIADO"
        return rotulos

    @staticmethod
    def alarmavel(df: pd.DataFrame) -> pd.Series:
        """Marca as amostras em que um alarme pode de fato ser emitido.

        O score existe para os tres regimes, mas durante a partida e a parada
        por inercia a assinatura de vibracao varia legitimamente em uma ordem de
        grandeza. Alarmar ali geraria ruido que o operador aprenderia a ignorar
        -- e um sistema cujo alarme e ignorado nao protege nada.
        """
        return df["regime"].isin(REGIMES_ALARMAVEIS)

    def atribuicao(self, df: pd.DataFrame) -> pd.DataFrame:
        """Contribuicao de cada feature para o desvio, em unidades robustas.

        Devolve o z-score robusto ``(valor - mediana_saudavel) / MAD`` de cada
        feature, calculado contra o baseline do REGIME da propria amostra. E o
        numero que o agente conversacional usa para responder "qual sensor
        causou o alerta" -- e, por ser um z-score assinado, ele diz tambem em
        que direcao o desvio aconteceu.
        """
        saida = pd.DataFrame(np.nan, index=df.index, columns=FEATURES)
        chaves = self._chaves(df)
        for regime, perfil in self.perfil_saudavel.items():
            m = (chaves == regime).to_numpy()
            if not m.any():
                continue
            z = (df.loc[m, FEATURES] - perfil["mediana"]) / perfil["desvio"]
            saida.loc[m, FEATURES] = z.to_numpy()
        return saida.replace([np.inf, -np.inf], np.nan).fillna(0.0)

    def atribuicao_reconstrucao(self, df: pd.DataFrame) -> pd.DataFrame:
        """Erro de reconstrucao por feature -- so para o autoencoder.

        Diferente de :meth:`atribuicao`, que compara com a mediana do baseline,
        aqui a atribuicao vem de dentro do modelo: mede quanto CADA feature
        contribuiu para o erro total. Uma feature pode estar num valor normal
        isoladamente e ainda assim gerar erro alto, se o valor for incoerente
        com as demais -- que e exatamente o caso do sensor travado.
        """
        if self.tipo != "autoencoder":
            raise ValueError("Disponivel apenas para o autoencoder.")
        saida = pd.DataFrame(np.nan, index=df.index, columns=FEATURES)
        chaves = self._chaves(df)
        for regime, modelo in self.modelos.items():
            m = (chaves == regime).to_numpy()
            if not m.any():
                continue
            erros = _erro_reconstrucao(
                modelo, self._padronizar(df.loc[m], regime)
            )
            saida.loc[m, FEATURES] = erros
        return saida.fillna(0.0)

    def explicar(self, df: pd.DataFrame, top_n: int = 3) -> pd.DataFrame:
        """Score + severidade + os ``top_n`` sensores mais desviantes."""
        s = self.score(df)
        z = self.atribuicao(df)
        ordem = np.argsort(-z.abs().to_numpy(), axis=1)[:, :top_n]
        nomes = np.array(FEATURES)

        return pd.DataFrame(
            {
                "ts": df["ts"].to_numpy(),
                "ativo": df["ativo"].to_numpy(),
                "regime": df["regime"].to_numpy(),
                "score": s.to_numpy(),
                "severidade": self.severidade(s).to_numpy(),
                "sensores": [", ".join(nomes[linha]) for linha in ordem],
                "z_principal": [
                    round(float(z.to_numpy()[i, linha[0]]), 2)
                    for i, linha in enumerate(ordem)
                ],
            },
            index=df.index,
        )
