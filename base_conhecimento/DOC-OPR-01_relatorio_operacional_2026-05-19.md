---
id: DOC-OPR-01
titulo: Relatório operacional de 19/05/2026, histórico IO-Link dos dois motores
tipo: relatorio_operacional
ativos: [MOTOR-01, MOTOR-02]
data_inicio: 2026-05-19
data_fim: 2026-05-19
versao: "1.0"
origem: Gerado pela equipe a partir do export real do IO-Link Master (History_32026-05-19T11-46-10-920.csv), segmentado pelo pipeline da Sprint 3.
simulado: false
---

# Relatório operacional de 19/05/2026

## Período e volume

O export do IO-Link Master cobre 19/05/2026, das 11:46 às 15:43 (3 h 57 min), com 14.366 leituras, 7.183 por motor. A amostragem é irregular: mediana de 0,60 s entre leituras e lacunas de até 228 s. Não há nenhum evento de falha registrado no período; os dois motores estavam saudáveis.

## Episódios de acionamento

O segmentador de regimes identificou cinco episódios fora do estado PARADO em cada motor, com horários praticamente simultâneos nos dois ativos:

| Início aproximado | Duração em regime OPERACAO | Observação |
|---|---|---|
| 11:48 | menos de 1 min | Acionamento curto, motor sobe e desacelera sem estabilizar |
| 12:16 | nenhuma | Acionamento curto, apenas transiente |
| 12:21 | menos de 1 min | Acionamento curto |
| 13:12 | cerca de 2,5 min (13:13 às 13:15) | Primeira corrida em regime estacionário |
| 13:44 | cerca de 15,7 min (13:45 às 14:00) | Corrida longa, principal trecho de regime |

Somando os trechos estacionários, há cerca de 19 minutos de operação em regime por motor. Esse é o volume de dados de operação em que o baseline foi treinado.

## Resumo por regime

| Ativo | Regime | Leituras | v-RMS médio [mm/s] | Temperatura média [°C] | Faixa de temperatura [°C] |
|---|---|---|---|---|---|
| MOTOR-01 | PARADO | 3.096 | 0,05 | 33,6 | 27 a 46 |
| MOTOR-01 | TRANSIENTE | 1.873 | 1,93 | 28,8 | 27 a 39 |
| MOTOR-01 | OPERACAO | 2.214 | 6,41 | 32,2 | 27 a 38 |
| MOTOR-02 | PARADO | 3.042 | 0,05 | 39,4 | 34 a 47 |
| MOTOR-02 | TRANSIENTE | 1.901 | 2,04 | 35,1 | 33 a 43 |
| MOTOR-02 | OPERACAO | 2.240 | 6,59 | 36,6 | 34 a 41 |

## Eventos térmicos relevantes

- Durante a corrida longa, a carcaça do MOTOR-01 aqueceu de cerca de 32 para 38 °C, uma taxa de aproximadamente 0,38 °C/min.
- Após o fim da corrida longa (14:00), a temperatura do MOTOR-01 continuou subindo até 46 °C, com pico cerca de 8 minutos depois da parada, e só então começou a cair. É o efeito da ventilação IC411, que para junto com o eixo.
- O MOTOR-02 operou mais quente que o MOTOR-01 em todos os regimes: 4,4 °C a mais em média em OPERACAO, 5,8 °C em PARADO e 6,3 °C em TRANSIENTE.

## Avaliação pelo detector de anomalias

Na série de controle saudável, o detector não gerou nenhum alarme por hora em nenhum ativo ou regime, com a regra de persistência de 3 amostras. As leituras isoladas acima do limiar ficaram entre 0,35% e 0,52% em OPERACAO. O ranking de ativos mostra os dois motores praticamente empatados e abaixo do limiar.

## Conclusão do período

Os dois motores operaram normalmente em 19/05/2026. Não houve alarme, falha ou intervenção registrada nos dados. O fator de crest em regime (3,22 ± 0,82) é compatível com máquinas mecanicamente sadias.
