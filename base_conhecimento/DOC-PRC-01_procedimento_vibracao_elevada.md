---
id: DOC-PRC-01
titulo: Procedimento de troubleshooting para vibração elevada (desbalanceamento, desalinhamento e folga)
tipo: procedimento
ativos: [MOTOR-01, MOTOR-02]
versao: "1.0"
origem: Procedimento compilado pela equipe com base em boas práticas de manutenção de motores de indução. Deve ser validado pelo responsável técnico de manutenção da Forzy antes do uso em campo.
simulado: false
---

# Procedimento de troubleshooting para vibração elevada

## Quando aplicar

Aplicar quando o detector indicar severidade ALERTA ou CRITICO com v_rms, v_roll_mean, v_roll_max ou v_roll_std entre as features dominantes, ou quando o v-RMS em regime OPERACAO ficar persistentemente acima do patamar histórico do ativo (cerca de 6,5 mm/s).

## Verificações remotas antes de ir a campo

1. Confirmar o regime: a avaliação só é conclusiva em OPERACAO. Em TRANSIENTE o alarme é suprimido.
2. Confirmar que o sensor não está travado nem com deriva: a fração de leituras repetidas deve estar perto de 0,58 em regime, e não em 1,0.
3. Verificar a tendência: o aumento é progressivo (degradação mecânica) ou um degrau (mudança de carga, fixação do sensor, intervenção recente)?
4. Consultar o histórico de manutenção do ativo para intervenções recentes no acoplamento, na base ou no ventilador.
5. Observar o fator de crest: crest em queda com v-RMS em alta sugere desbalanceamento; crest em alta sugere rolamento (ver DOC-PRC-03).

## Inspeção em campo, com o motor em operação

Somente inspeção visual e auditiva, à distância segura, sem remover proteções:

- Ruído anormal, batidas ou variação cíclica de ruído.
- Movimentação visível da base ou do motor sobre a base.
- Estado da proteção do acoplamento.
- Medição de vibração com instrumento portátil no mancal dianteiro e traseiro, nas direções horizontal, vertical e axial, para comparar com o sensor fixo.

## Inspeção em campo, com o motor desligado e bloqueado

Antes de qualquer intervenção, seguir o bloqueio e etiquetagem descrito em DOC-SEG-01. Somente pessoal autorizado.

1. Verificar o aperto dos parafusos de fixação do motor na base e da base no piso (pé manco).
2. Verificar o alinhamento do acoplamento com relógio comparador ou alinhador a laser.
3. Inspecionar o ventilador externo e a tampa defletora: pás quebradas, sujeira acumulada ou contato com a tampa.
4. Verificar folga radial e axial do eixo à mão.
5. Verificar a fixação do sensor de vibração na carcaça.

## Diagnóstico provável pelo padrão

| Padrão observado | Causa provável | Ação |
|---|---|---|
| v-RMS alto e estável, crest baixo, predominância radial | Desbalanceamento | Limpeza do ventilador e do rotor; balanceamento dinâmico por serviço especializado |
| v-RMS alto com componente axial elevada | Desalinhamento do acoplamento | Realinhar o acoplamento dentro da tolerância do fabricante do acoplamento |
| v-RMS errático, varia com aperto | Folga mecânica ou pé manco | Reapertar, corrigir calços da base |
| Aumento súbito após intervenção | Montagem incorreta | Rever a última ordem de serviço |
| Somente o sensor fixo indica aumento | Fixação ou deriva do sensor | Seguir DOC-PRC-04 |

## Critério de retorno à operação

Após a intervenção, operar o motor por pelo menos 10 minutos contínuos em regime e confirmar que o score voltou abaixo de 1,0 e que o v-RMS voltou ao patamar histórico do ativo. Registrar a intervenção em ordem de serviço, incluindo a causa encontrada; esse registro alimenta o conjunto rotulado para o classificador de falhas.
