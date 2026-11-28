---
id: DOC-OPR-02
titulo: Relatório das coletas da API Forzy de 25 e 26/08/2026 (verificação independente)
tipo: relatorio_operacional
ativos: [MOTOR-01, MOTOR-02]
data_inicio: 2026-08-25
data_fim: 2026-08-26
versao: "1.0"
origem: Gerado pela equipe a partir do export real da API REST da plataforma Forzy (forzy_data.xlsx).
simulado: false
---

# Relatório das coletas da API Forzy de agosto de 2026

## Período e volume

Entre 25/08/2026, 23:38 (UTC), e 26/08/2026, 15:20 (UTC), foram feitas 52 tentativas de coleta por motor pela API REST da plataforma, com amostragem esparsa. Foram 51 coletas bem-sucedidas por motor, 102 no total. Uma tentativa por motor, às 12:51 (UTC) de 26/08, falhou por erro de resolução de nome do endereço de acesso à API, ou seja, indisponibilidade do serviço de acesso, e não do sensor.

## Valores observados

| Ativo | Coletas válidas | v-RMS [mm/s] | a-RMS [g] | Temperatura [°C] | Regime |
|---|---|---|---|---|---|
| MOTOR-01 | 51 | 0,04 a 0,05 | 0,00 | 32 a 33 | PARADO em todas |
| MOTOR-02 | 51 | 0,04 a 0,06 | 0,00 | 33 a 34 | PARADO em todas |

A API não devolve o canal a-Peak, então o fator de crest não pode ser calculado com esses dados.

## Avaliação pelo detector

O detector treinado com os dados de 19/05/2026 foi aplicado às 102 coletas. Todas foram classificadas como NORMAL, com score máximo de 0,006 contra o limiar de 1,0. É uma verificação independente, por um caminho de aquisição diferente e três meses depois, de que o baseline descreve o equipamento e não apenas o arquivo de maio.

## Limitação

Todas as coletas de agosto foram feitas com os motores parados. A verificação independente cobre apenas o regime PARADO e não diz nada sobre o comportamento em operação nesse período.
