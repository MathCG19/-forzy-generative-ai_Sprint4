---
id: DOC-PRC-03
titulo: Procedimento de inspeção e substituição de rolamentos
tipo: procedimento
ativos: [MOTOR-01, MOTOR-02]
versao: "1.0"
origem: Procedimento compilado pela equipe com base em boas práticas de manutenção de mancais de rolamento. Deve ser validado pelo responsável técnico de manutenção da Forzy antes do uso em campo.
simulado: false
---

# Procedimento de inspeção e substituição de rolamentos

## Sinais de degradação de rolamento nos dados

- Fator de crest em alta: a mediana saudável é de cerca de 3,4 no MOTOR-01 e 3,2 no MOTOR-02. Valores persistentes acima de 5 indicam impactos, típicos de defeito localizado em pista ou elemento rolante. O valor de 5 é uma referência adotada pela equipe a partir da bancada de falhas, em que o defeito de rolamento leva o crest para 6 a 9; deve ser revisto quando houver falhas reais registradas.
- a-Peak subindo antes do a-RMS e do v-RMS.
- Vibração errática: v_delta e v_roll_std elevados.
- Em estágio avançado: v-RMS e temperatura sobem juntos, por atrito.

O sensor atual não fornece espectro de frequência. Por isso não é possível distinguir, apenas pelos dados, defeito de pista interna, pista externa ou gaiola. A confirmação depende de análise espectral com instrumento portátil ou de inspeção do rolamento desmontado.

## Verificações remotas

1. Comparar o crest atual com o baseline do ativo em OPERACAO.
2. Verificar a tendência do crest ao longo de dias. Um crest que sobe e depois volta a cair pode indicar estágio avançado, quando o defeito se espalha e o sinal fica menos impulsivo.
3. Consultar o histórico de manutenção do ativo para substituições anteriores de rolamento.

## Inspeção em campo

Com o motor em operação, à distância segura:

- Ruído de rolamento: chiado, ruído metálico ou ruído intermitente.
- Medição com instrumento portátil (envelope de aceleração, quando disponível) nos mancais dianteiro e traseiro.
- Temperatura dos mancais com termômetro infravermelho.

## Substituição

Somente com o motor desligado e bloqueado, conforme DOC-SEG-01, e por mecânico qualificado.

1. Confirmar a designação dos rolamentos na placa ou no catálogo do fabricante. O projeto adotou o 6205-ZZ como referência; a designação do mancal traseiro pode ser diferente.
2. Rolamentos blindados ZZ vêm lubrificados de fábrica e não são relubrificáveis. Não tentar adicionar graxa.
3. Remover o rolamento com saca-polias adequado, sem golpes no eixo.
4. Montar o rolamento novo com aquecedor por indução ou prensa adequada, aplicando força apenas no anel interno quando a montagem for no eixo.
5. Verificar o assento do rolamento no eixo e na tampa.
6. Após a montagem, girar o eixo à mão e verificar se gira livre e sem ruído.
7. Verificar o alinhamento do acoplamento antes de retornar à operação.

## Após a substituição

- Operar por pelo menos 10 minutos em regime e verificar que o crest e o v-RMS voltaram ao patamar do baseline.
- Registrar a ordem de serviço com o estado do rolamento removido (fotografar as pistas). Esse registro é o rótulo que permite treinar o classificador de falhas com dados reais.
- Uma troca de rolamento pode mudar levemente a assinatura de vibração do motor. Se o score permanecer acima de 1,0 com o motor comprovadamente sadio, solicitar à equipe de dados a reavaliação do baseline do ativo.
