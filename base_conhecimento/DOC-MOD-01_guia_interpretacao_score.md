---
id: DOC-MOD-01
titulo: Guia de interpretação do score de anomalia, das severidades e dos regimes operacionais
tipo: guia_modelo
ativos: [GERAL]
versao: "1.0"
origem: Documentação do detector de anomalias desenvolvido na Sprint 3 (autoencoder por ativo e regime).
simulado: false
---

# Guia de interpretação do score de anomalia

## O que o detector faz

O detector de anomalias não classifica falhas conhecidas. Ele aprendeu o comportamento normal de cada motor em cada regime operacional e mede o quanto uma leitura se afasta desse normal. É um conjunto de seis autoencoders (rede 16-8-4-8-16, em PyTorch), um para cada combinação de ativo (MOTOR-01, MOTOR-02) e regime (PARADO, TRANSIENTE, OPERACAO), treinados apenas com dados saudáveis.

## Como ler o score

O score é normalizado para que 1,0 corresponda exatamente ao percentil 99 do comportamento saudável daquele motor naquele regime. Esse percentil foi estimado com validação cruzada de 5 dobras contíguas no tempo.

- Score abaixo de 1,0: comportamento compatível com o histórico saudável.
- Score entre 1,0 e 2,0: desvio leve.
- Score entre 2,0 e 4,0: desvio claro.
- Score acima de 4,0: desvio grande.

Um score de 0,3 é normal; 5 é um desvio grande; 50 é um desvio enorme. Valores ligeiramente negativos podem aparecer no regime PARADO e significam comportamento normal.

## Faixas de severidade e ação esperada

As faixas de score são as do detector. As ações são a política proposta pela equipe e devem ser validadas com a Forzy.

| Severidade | Score | Ação recomendada |
|---|---|---|
| NORMAL | menor que 1,0 | Manter o monitoramento de rotina. |
| ATENCAO | de 1,0 a 2,0 | Acompanhar a tendência nas próximas horas e confirmar se o desvio persiste. Verificar a instrumentação. |
| ALERTA | de 2,0 a 4,0 | Programar inspeção pela equipe de manutenção em até 48 horas e consultar o procedimento do modo de falha suspeito. |
| CRITICO | 4,0 ou mais | Acionar imediatamente o responsável técnico de manutenção para avaliar a parada do equipamento. |

Uma regra de persistência de 3 amostras consecutivas acima do limiar é usada para contar alarmes. Um disparo isolado não é tratado como evento.

## Regimes operacionais

- PARADO: v-RMS suavizado abaixo de 0,30 mm/s. Motor desligado.
- OPERACAO: v-RMS suavizado acima de 2,00 mm/s por pelo menos 60 s contínuos, excluindo os 30 s de subida e os 15 s finais de cada trecho.
- TRANSIENTE: partidas, paradas e acionamentos curtos. O score é calculado, mas o alarme é suprimido por projeto, porque durante a partida a vibração varia legitimamente em uma ordem de grandeza.

Para que uma janela seja reconhecida como OPERACAO são necessários pelo menos 120 s de leituras contínuas. Janelas mais curtas tendem a ser classificadas como TRANSIENTE e a avaliação fica inconclusiva.

## Atribuição: quais sensores carregaram o desvio

Para cada alerta, o sistema informa o z-score robusto de cada feature em relação ao baseline do regime. O sinal indica a direção (acima ou abaixo do normal). Leitura das features mais relevantes:

- v_rms, v_roll_mean, v_roll_max: magnitude de vibração. Desbalanceamento, desalinhamento, folga.
- v_roll_std, v_delta: instabilidade e variação rápida da vibração.
- crest, a_peak: impactos de alta frequência. Indicador precoce de rolamento.
- temp_c, temp_roll_mean, temp_slope: condição térmica e taxa de aquecimento. Sobreaquecimento, ventilação obstruída, sobrecarga.
- frac_repetida: fração de leituras idênticas consecutivas. Valor próximo de 1,0 indica sensor travado.

## Limitações conhecidas do detector

- Ponto cego de mudança de regime: quando a própria falha leva o motor a outro regime (por exemplo, uma parada não programada que deixa o motor com vibração de motor desligado), o detector passa a comparar com o baseline do novo regime, onde esses valores são normais. O score baixo, nesse caso, não significa que está tudo bem.
- O detector aponta que algo está fora do padrão e quais sensores carregaram o desvio, mas não diz qual é a causa. O diagnóstico depende de inspeção e dos procedimentos de troubleshooting.
- O baseline foi treinado com cerca de 19 minutos de operação em regime por motor, num único dia. Condições térmicas ou de carga não vistas no treino podem gerar falsos alarmes.
- O desempenho foi validado com falhas injetadas (simuladas), não com falhas reais observadas.
