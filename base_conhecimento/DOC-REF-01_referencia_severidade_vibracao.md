---
id: DOC-REF-01
titulo: Referência de severidade de vibração (ISO 10816 / ISO 20816) e sua aplicação aos motores Forzy
tipo: norma_referencia
ativos: [GERAL]
versao: "1.0"
origem: Resumo elaborado pela equipe. Os limites devem ser conferidos na edição vigente das normas ISO 10816 / ISO 20816 pelo responsável técnico de confiabilidade.
simulado: false
---

# Referência de severidade de vibração

## O que as normas definem

As normas ISO 10816 e sua sucessora ISO 20816 classificam a severidade da vibração de máquinas rotativas, medida como velocidade RMS (mm/s) na carcaça, em quatro zonas:

- Zona A: máquinas recém-comissionadas.
- Zona B: aceitável para operação contínua de longo prazo.
- Zona C: insatisfatória para operação contínua; operação por período limitado até uma intervenção.
- Zona D: severa o suficiente para causar dano à máquina.

Os limites entre zonas dependem da classe da máquina (potência), do tipo de fundação (rígida ou flexível) e da parte da norma aplicável. A ISO 10816-1 foi substituída pela ISO 20816-1 (2016), e a ISO 10816-3 pela ISO 20816-3 (2022). Os valores abaixo são os da ISO 10816-1, ainda a referência mais difundida em campo.

## Limites da ISO 10816-1 por classe de máquina

Valores de referência de v-RMS (mm/s) para as fronteiras entre zonas:

| Classe | Descrição resumida | A/B | B/C | C/D |
|---|---|---|---|---|
| Classe I | Máquinas pequenas, até 15 kW | 0,71 | 1,8 | 4,5 |
| Classe II | Máquinas médias, 15 a 75 kW | 1,12 | 2,8 | 7,1 |
| Classe III | Máquinas grandes, fundação rígida | 1,8 | 4,5 | 11,2 |
| Classe IV | Máquinas grandes, fundação flexível | 2,8 | 7,1 | 18 |

## Aplicação aos motores Forzy e cuidado na interpretação

Os motores monitorados têm 3 cv (cerca de 2,2 kW), o que os enquadraria na Classe I. No entanto, em regime saudável eles operam com v-RMS de 6,50 ± 0,95 mm/s, valor que cairia na zona D se a tabela da Classe I fosse aplicada literalmente.

Essa aparente contradição indica que os limites absolutos da norma não são diretamente transferíveis para esta instalação. Prováveis razões: o ponto e a forma de montagem do sensor, a base de fixação do conjunto e a carga acionada. Por isso o projeto adota dois critérios complementares:

1. Critério principal: o desvio em relação ao baseline do próprio ativo, no regime em que ele se encontra (score de anomalia). Ele compara o motor com o comportamento que o próprio motor teve quando estava saudável.
2. Critério auxiliar: as zonas da norma, usadas como referência de tendência. Na calibração da bancada de falhas da Sprint 3, a equipe adotou como referência os limites A/B até 7,1 mm/s, C até 18 mm/s e D acima disso. O desbalanceamento severo simulado leva o v-RMS a cerca de 14,5 mm/s.

Um aumento persistente do v-RMS acima do patamar histórico do ativo deve ser investigado mesmo que o score ainda esteja abaixo do limiar. A decisão sobre limites absolutos de aceitação para estes motores cabe ao responsável técnico de confiabilidade da Forzy, após medição com instrumento de referência no ponto de mancal.

## Regras práticas de interpretação

- Compare sempre valores do mesmo regime. Vibração de motor parado (cerca de 0,05 mm/s) não deve ser comparada com vibração em operação (cerca de 6,5 mm/s).
- Uma tendência de alta ao longo de dias ou semanas é mais informativa que um valor isolado.
- Variações bruscas no v-RMS sem mudança de carga podem indicar problema de fixação do sensor, e não do motor.
