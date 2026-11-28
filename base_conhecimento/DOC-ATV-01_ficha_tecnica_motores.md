---
id: DOC-ATV-01
titulo: Ficha técnica dos ativos MOTOR-01 e MOTOR-02 (WEG W22 3 cv monofásico IP55)
tipo: ficha_tecnica
ativos: [MOTOR-01, MOTOR-02]
versao: "1.0"
origem: Compilado pela equipe a partir dos relatórios das Sprints 2 e 3 e de informações públicas da linha WEG W22. Não substitui o manual nem a placa de identificação do fabricante.
simulado: false
---

# Ficha técnica dos ativos MOTOR-01 e MOTOR-02

## Identificação dos ativos

A plataforma Forzy monitora dois motores elétricos de indução idênticos, identificados como MOTOR-01 e MOTOR-02. Cada motor tem um sensor de vibração IO-Link ligado a uma porta do IO-Link Master.

| Ativo | Porta do IO-Link Master | Identificador na API Forzy | Coluna no export histórico |
|---|---|---|---|
| MOTOR-01 | Porta 1 | motor_1_s1 (payload "dados1") | IOLM/Port 1 |
| MOTOR-02 | Porta 2 | motor_2_s2 (payload "dados2") | IOLM/Port 2 |

Sempre que uma pergunta citar "o motor" sem dizer qual, é preciso confirmar o ativo: os dois motores têm assinaturas de vibração e de temperatura diferentes e cada um tem o seu próprio baseline.

## Características construtivas de referência

Os valores abaixo foram adotados pelo projeto como referência e devem ser conferidos na placa de identificação de cada motor antes de qualquer intervenção.

- Fabricante e linha: WEG, linha W22, motor de indução monofásico.
- Potência nominal: 3 cv (aproximadamente 2,2 kW).
- Rotação nominal de referência: cerca de 1.740 rpm (4 polos, 60 Hz), valor usado no conjunto sintético da Sprint 2.
- Grau de proteção: IP55, protegido contra poeira e jatos de água.
- Método de refrigeração: IC411, totalmente fechado com ventilador externo acoplado ao próprio eixo. Com o eixo parado não há ventilação forçada.
- Classe de isolamento: F.
- Mancais: rolamentos de esferas blindados (ZZ). Nas carcaças dessa faixa de potência, a WEG usa tipicamente 6205-ZZ e 6206-ZZ, conforme a carcaça e a posição (dianteira ou traseira). O projeto adotou o 6205 como referência nas Sprints 2 e 3; a designação exata de cada mancal deve ser confirmada na placa ou na ficha técnica do código do produto.
- Partida: a linha W22 monofásica tem versões com capacitor de partida, com capacitor permanente ou com os dois. Nos modelos com capacitor de partida existe um dispositivo de desconexão (chave centrífuga). O tipo exato e o valor do capacitor devem ser verificados na placa.

## Grandezas monitoradas

O sensor instalado em cada motor fornece quatro canais. Rotação e corrente elétrica NÃO são medidas pela instrumentação atual.

| Canal | Grandeza | Unidade | Resolução |
|---|---|---|---|
| v_rms | Velocidade de vibração RMS | mm/s | 0,01 mm/s |
| a_rms | Aceleração de vibração RMS | g | 0,01 g |
| a_peak | Aceleração de pico (recuperada do payload PDI) | g | 0,01 g |
| temp_c | Temperatura da carcaça no ponto do sensor | °C | 1 °C |

Consumo de energia, corrente, tensão, rotação, horas de operação acumuladas e carga mecânica não estão disponíveis nos dados da Forzy.

## Comportamento operacional observado

Os valores a seguir foram medidos no histórico real de 19/05/2026 (3 h 57 min, 14.366 leituras) e descrevem o comportamento saudável dos dois motores.

- Regime PARADO: v-RMS em torno de 0,05 mm/s e a-RMS igual a zero. É o estado de motor desligado e é normal.
- Regime OPERACAO (os dois motores juntos): v-RMS de 6,50 ± 0,95 mm/s, a-RMS de 0,48 ± 0,07 g e fator de crest de 3,22 ± 0,82.
- O MOTOR-02 é o motor mais quente. Em OPERACAO, no histórico completo, sua temperatura média é 4,4 °C maior que a do MOTOR-01 (36,6 contra 32,2 °C) e o v-RMS médio é 0,18 mm/s maior (6,59 contra 6,41 mm/s). No baseline do detector, calculado só com as amostras de treino, as medianas de temperatura em operação são 31 °C (MOTOR-01) e 36 °C (MOTOR-02), uma diferença de 5 °C. Média e mediana descrevem a mesma característica do ativo, que já está incorporada ao baseline de cada motor.
- Durante uma corrida longa, o platô de vibração cai de cerca de 7,0 para 6,4 mm/s enquanto a carcaça aquece de 32 para 38 °C. É efeito da redução da viscosidade do lubrificante e não indica degradação.
- A taxa normal de aquecimento da carcaça sob carga é de aproximadamente 0,38 °C/min.

## Comportamento térmico após a parada

Depois que o motor desliga, a temperatura da carcaça continua subindo por alguns minutos. No histórico, após a corrida longa, a carcaça passou de 38 para 46 °C e atingiu o pico cerca de 8 minutos após a parada. Isso acontece porque a ventilação IC411 depende da rotação do eixo: parado o eixo, o calor acumulado nos enrolamentos continua migrando para a carcaça sem resfriamento forçado. Esse aquecimento pós-parada é esperado e não deve ser tratado como sobreaquecimento.

## Pontos de atenção do ativo

- Aletas da carcaça e tampa defletora do ventilador obstruídas reduzem a troca térmica e elevam a temperatura em regime.
- Falhas no capacitor ou na chave centrífuga se manifestam como partida lenta, ruído na partida e aquecimento.
- Rolamentos blindados ZZ são lubrificados de fábrica e não são relubrificáveis; ao fim da vida útil devem ser substituídos.
- A base de fixação do sensor de vibração precisa estar firme. Uma base solta altera as leituras de vibração sem que haja problema no motor.
