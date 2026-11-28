---
id: DOC-PRC-02
titulo: Procedimento de troubleshooting para temperatura elevada da carcaça (sobreaquecimento e sobrecarga)
tipo: procedimento
ativos: [MOTOR-01, MOTOR-02]
versao: "1.0"
origem: Procedimento compilado pela equipe com base em boas práticas de manutenção de motores de indução monofásicos. Deve ser validado pelo responsável técnico de manutenção da Forzy antes do uso em campo.
simulado: false
---

# Procedimento de troubleshooting para temperatura elevada

## Quando aplicar

Aplicar quando o detector indicar temp_slope, temp_roll_mean ou temp_c entre as features dominantes, ou quando a temperatura da carcaça em OPERACAO subir em taxa claramente superior a 0,38 °C/min, que é a taxa normal medida sob carga.

## Antes de concluir que há sobreaquecimento

- Aquecimento após a parada é normal. Com o eixo parado, a ventilação IC411 deixa de funcionar e a carcaça continua aquecendo por até cerca de 8 minutos (no histórico, de 38 para 46 °C). Esse comportamento não exige ação.
- Em operação, o MOTOR-02 é de 4 a 5 °C mais quente que o MOTOR-01: 4,4 °C pela média do histórico em OPERACAO e 5 °C pela mediana do baseline do detector. Compare cada motor com o seu próprio baseline.
- A temperatura medida é a da carcaça no ponto do sensor, não a do enrolamento. O enrolamento está sempre mais quente que a carcaça.

## Verificações remotas

1. Confirmar o regime e a duração da corrida: corridas longas aquecem a carcaça gradualmente até estabilizar.
2. Verificar se a vibração mudou junto. Temperatura subindo com vibração estável sugere causa térmica ou elétrica; temperatura e vibração subindo juntas sugerem atrito mecânico (rolamento, desalinhamento).
3. Consultar o histórico de manutenção do ativo: limpezas recentes, desarmes do relé térmico, troca de capacitor.

## Inspeção em campo

Com o motor em operação, apenas inspeção visual e medição sem contato:

- Medir a temperatura da carcaça com termômetro infravermelho em vários pontos e comparar com o sensor.
- Verificar se as aletas da carcaça e a entrada de ar da tampa defletora estão livres de pó, óleo ou material acumulado.
- Verificar a temperatura ambiente e a proximidade de fontes de calor.
- Medições elétricas (corrente, tensão) só podem ser feitas por profissional habilitado em eletricidade, conforme DOC-SEG-01.

Com o motor desligado e bloqueado (ver DOC-SEG-01):

1. Limpar aletas, tampa defletora e ventilador.
2. Verificar se o ventilador está íntegro e fixo no eixo.
3. Verificar se a carga acionada gira livre, sem travamento ou atrito excessivo.
4. Inspeção do capacitor e da chave centrífuga, quando aplicável, por eletricista habilitado.

## Causas prováveis

| Sinal | Causa provável | Ação |
|---|---|---|
| Aletas ou tampa obstruídas | Refrigeração IC411 deficiente | Limpeza e retorno |
| Corrente acima da nominal (medida por eletricista) | Sobrecarga mecânica | Verificar a carga acionada e o processo |
| Partida lenta, ruído na partida | Capacitor ou chave centrífuga | Substituição por eletricista habilitado |
| Desarmes repetidos do relé térmico | Sobrecarga ou ajuste incorreto da proteção | Avaliação elétrica |
| Temperatura e vibração subindo juntas | Atrito mecânico | Seguir DOC-PRC-03 e DOC-PRC-01 |

## Critério de urgência

- Taxa de aquecimento várias vezes acima da normal, com severidade ALERTA ou CRITICO: acionar o responsável técnico e avaliar desligamento controlado. O isolamento classe F tolera temperaturas elevadas no enrolamento, mas a operação contínua em sobretemperatura reduz a vida útil do isolamento.
- Nunca reduzir ou desabilitar proteções térmicas para manter o motor em operação.
