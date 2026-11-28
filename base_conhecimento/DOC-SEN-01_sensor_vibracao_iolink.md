---
id: DOC-SEN-01
titulo: Sensor de vibração IO-Link, canais e decodificação do payload PDI
tipo: ficha_tecnica
ativos: [MOTOR-01, MOTOR-02]
versao: "1.0"
origem: Engenharia reversa do export do IO-Link Master realizada na Sprint 3 e validada contra as colunas convertidas do próprio arquivo.
simulado: false
---

# Sensor de vibração IO-Link e payload PDI

## Arquitetura de aquisição

Cada motor tem um sensor de vibração com interface IO-Link, ligado a uma porta do IO-Link Master. O master publica os dados de processo (Process Data In, PDI) de cada porta. A Forzy disponibiliza esses dados por dois caminhos diferentes:

1. Export histórico do IO-Link Master em CSV, com o array PDI cru de 16 bytes e três colunas já convertidas (velocidade, aceleração e temperatura) por porta.
2. API REST da plataforma Forzy, que devolve um JSON com "Velocidade", "Aceleração" e "Temperatura" por motor.

## Mapa de decodificação do payload PDI (16 bytes)

| Bytes | Conversão | Grandeza | Conferência com o export |
|---|---|---|---|
| 0 e 1 | inteiro big-endian ÷ 100 | v-RMS [mm/s] | coincide com a coluna Velocidade em 78,3% das leituras |
| 4 e 5 | inteiro big-endian ÷ 100 | a-RMS [g] | coincide com a coluna Aceleração em 93,7% |
| 8 e 9 | inteiro big-endian ÷ 100 | a-Peak [g] | não existe coluna correspondente no export |
| 13 | inteiro | Temperatura [°C] | coincide com a coluna Temperatura em 99,6% |

As diferenças de conferência vêm do instante de amostragem: a coluna convertida e o array cru nem sempre são capturados no mesmo ciclo.

## O canal a-Peak e o fator de crest

O canal a-Peak não é exportado pela plataforma, mas está presente no payload. Com ele é possível calcular o fator de crest (a-Peak ÷ a-RMS), que mede quão impulsivo é o sinal de vibração. Em máquina rotativa sadia o crest fica entre 3 e 4; nos motores da Forzy a mediana é 3,38 no MOTOR-01 e 3,17 no MOTOR-02.

O crest é o indicador precoce clássico de defeito de rolamento: um defeito localizado na pista gera impactos curtos de alta energia que elevam o pico muito antes de alterar o valor RMS. Recomenda-se que a plataforma passe a persistir o canal a-Peak na ingestão.

## Taxas de atualização e efeito latch

- v-RMS e a-RMS são atualizados a cada 0,6 s, aproximadamente.
- O a-Peak é "latched": o sensor só fecha a janela de pico a cada 9 s, aproximadamente. Entre atualizações e logo após a partida, o canal reporta zero.
- Com o eixo em movimento (a-RMS acima de 0,05 g), um a-Peak igual a zero é tratado como ausente e preenchido para frente por no máximo 30 s. Com o motor parado, a-Peak zero é leitura correta.

## Quantização

O sensor entrega múltiplos exatos de 0,01 mm/s para v-RMS e graus inteiros para temperatura. Em regime, o v-RMS saudável repete o valor anterior em cerca de 58% das leituras por efeito dessa quantização. Um sensor travado repete em 100% das leituras. A fração de leituras repetidas (feature frac_repetida) é o que permite ao detector identificar um sensor congelado.

## Amostragem irregular

O histórico tem amostragem irregular: mediana de 0,60 s entre leituras, percentil 90 de 2,8 s e lacunas de até 228 s. Por isso todas as janelas móveis do pipeline são definidas em tempo (60 s e 300 s), e não em número de amostras.

## Limitações da instrumentação atual

- O sensor entrega apenas valores agregados (RMS, pico e temperatura). Não há espectro de frequência, então modos de falha que se distinguem por frequência característica, como defeito de pista interna contra pista externa de rolamento, não podem ser diferenciados.
- Não há medição de corrente elétrica, tensão, rotação nem consumo de energia.
- A temperatura é a da carcaça no ponto de montagem do sensor, e não a temperatura do enrolamento.
- As coletas da API (agosto de 2026) têm amostragem esparsa e não incluem o a-Peak.
