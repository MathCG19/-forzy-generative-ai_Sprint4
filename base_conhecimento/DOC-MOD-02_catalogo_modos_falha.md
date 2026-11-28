---
id: DOC-MOD-02
titulo: Catálogo de modos de falha, assinaturas nos sensores e correspondência com os modelos
tipo: guia_modelo
ativos: [GERAL]
versao: "1.0"
origem: Catálogo da bancada de injeção de falhas (Sprint 3) e classes do classificador supervisionado (Sprint 2).
simulado: false
---

# Catálogo de modos de falha

## Como usar este catálogo

O detector de anomalias informa quais sensores carregaram o desvio. Este catálogo associa cada padrão de sensores a um modo de falha provável e ao procedimento de troubleshooting correspondente. A associação é uma hipótese de diagnóstico, não uma confirmação: a causa só é confirmada por inspeção.

## F1 — Desbalanceamento do rotor

- Assinatura: massa excêntrica no rotor gera força centrífuga na frequência de 1x a rotação. A energia se concentra em baixa frequência: o v-RMS sobe muito, o a-RMS sobe pouco e o fator de crest cai, porque o sinal fica mais senoidal.
- Features dominantes no detector: v_roll_std, v_rms e v_roll_max.
- Evolução típica: progressiva. Há tempo para programar a intervenção.
- Causas comuns: acúmulo de sujeira ou material no ventilador ou no rotor, desgaste assimétrico, perda de massa de balanceamento, ventilador danificado.
- Procedimento: DOC-PRC-01 (vibração elevada).
- Classificador da Sprint 2: corresponde à classe 1, Desbalanceamento.

## F2 — Sobreaquecimento ou sobrecarga

- Assinatura: a temperatura da carcaça sobe acima da taxa normal de 0,38 °C/min medida em operação; a vibração quase não muda.
- Features dominantes: temp_slope, temp_roll_mean e temp_c.
- Evolução típica: progressiva.
- Causas comuns: refrigeração IC411 obstruída (aletas sujas, tampa defletora bloqueada, ventilador danificado), sobrecarga mecânica da carga acionada, tensão de alimentação fora da faixa, falha de capacitor em motor monofásico, temperatura ambiente elevada.
- Procedimento: DOC-PRC-02 (temperatura elevada).
- Classificador da Sprint 2: corresponde à classe 2, Superaquecimento.

## F3 — Degradação de rolamento

- Assinatura: o defeito localizado na pista gera impactos periódicos de alta frequência. O a-Peak dispara antes do a-RMS, o fator de crest sobe de cerca de 3,2 para 6 a 9 e a vibração fica errática. No início, o v-RMS sobe pouco, o que torna este o modo mais difícil de perceber por limiar de valor.
- Features dominantes: v_delta, crest e frac_repetida.
- Evolução típica: progressiva, com aceleração no estágio final.
- Causas comuns: fim de vida útil, contaminação, carga excessiva no eixo, desalinhamento, passagem de corrente pelos mancais.
- Procedimento: DOC-PRC-03 (rolamentos).
- Classificador da Sprint 2: corresponde parcialmente à classe 3, Falha Mecânica.

## F4 — Sensor travado

- Assinatura: o instrumento congela na última leitura válida. Os valores continuam dentro da faixa nominal, mas a variabilidade natural desaparece. A fração de leituras repetidas vai de cerca de 58% para 100%.
- Features dominantes: frac_repetida (com v_roll_std e a_roll_std próximos de zero).
- Evolução típica: degrau. Exige verificação imediata, porque enquanto o sensor estiver travado nenhuma outra falha do motor será detectada.
- Causas comuns: falha do sensor, perda de comunicação IO-Link com o master mantendo o último valor, conector ou cabo danificado.
- Procedimento: DOC-PRC-04 (instrumentação).
- Classificador da Sprint 2: não representa este modo. Diante de um sensor travado em valores nominais, ele responderia Normal.

## F5 — Deriva de calibração do sensor

- Assinatura: o ganho do sensor deriva e as leituras saem infladas em até 40%. Os valores continuam plausíveis isoladamente e nada na dinâmica do sinal denuncia o problema.
- Features dominantes: v_roll_std e magnitude de vibração.
- Evolução típica: sutil. É o modo com menor taxa de detecção (75% dos episódios na avaliação da Sprint 3).
- Causas comuns: perda de acoplamento mecânico entre sensor e carcaça (base solta, adesivo degradado), envelhecimento do elemento piezoelétrico.
- Procedimento: DOC-PRC-04 (instrumentação). A confirmação exige comparação com instrumento portátil de referência.
- Classificador da Sprint 2: não representa este modo.

## F6 — Parada não programada (perda de acionamento)

- Assinatura: o motor deveria estar em regime e para abruptamente. Os valores resultantes, com v-RMS em torno de 0,05 mm/s, são idênticos aos de um motor normalmente desligado. Só o contexto revela a anomalia; a temperatura continua subindo após a parada por falta de ventilação.
- Features dominantes: temp_slope e v_rms abaixo do normal.
- Evolução típica: degrau. O score sobe durante a transição e depois cai, porque as amostras migram para o regime PARADO. Ponto cego documentado do detector.
- Causas comuns: atuação de proteção térmica ou do disjuntor, queda de alimentação, falha do capacitor ou da chave centrífuga, rompimento do acoplamento.
- Procedimento: DOC-PRC-05 (parada não programada).
- Classificador da Sprint 2: não representa este modo.

## Desempenho do detector por modo (bancada da Sprint 3)

Na severidade severa, com regra de persistência de 3 amostras, todos os seis modos foram detectados: F1, F2, F3, F4 e F6 em 100% dos episódios e F5 em 75%. A latência mediana ficou entre 13,0 e 29,4 segundos, em episódios de 90 segundos. Esses números vêm de falhas injetadas sobre dados reais saudáveis e representam um limite superior otimista para falhas reais.
