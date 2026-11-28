---
id: DOC-PRC-04
titulo: Procedimento de troubleshooting da instrumentação (sensor travado, deriva de calibração e perda de dados)
tipo: procedimento
ativos: [MOTOR-01, MOTOR-02]
versao: "1.0"
origem: Procedimento compilado pela equipe a partir das características do sensor IO-Link documentadas na Sprint 3. Deve ser validado pelo responsável técnico de instrumentação da Forzy antes do uso em campo.
simulado: false
---

# Procedimento de troubleshooting da instrumentação

## Por que a instrumentação vem primeiro

Antes de concluir que o motor tem um problema, é preciso confirmar que o instrumento está medindo corretamente. Um sensor travado mantém valores dentro da faixa nominal e esconde qualquer falha real do motor. Uma deriva de calibração produz valores plausíveis, porém errados.

## Sensor travado (leituras que pararam de variar)

Sinais nos dados:
- frac_repetida próxima de 1,0 em regime OPERACAO (o normal é cerca de 0,58).
- v_roll_std e a_roll_std iguais a zero.
- Valores idênticos por vários minutos, mesmo com o motor em operação.

Verificações:
1. Confirmar na plataforma se os carimbos de tempo continuam avançando. Se pararam, é perda de comunicação, não sensor travado.
2. Verificar o LED de status da porta correspondente no IO-Link Master (porta 1 para o MOTOR-01, porta 2 para o MOTOR-02).
3. Inspecionar o cabo e o conector M12 do sensor: oxidação, umidade, cabo esmagado ou mal encaixado.
4. Comparar com medição de instrumento portátil no mesmo ponto.
5. Se o problema persistir, desconectar e reconectar o sensor na porta (com autorização do responsável) para forçar nova inicialização IO-Link.
6. Substituir o sensor se ele continuar congelado com comunicação íntegra.

## Deriva de calibração

Sinais nos dados:
- Aumento de magnitude em degrau, sem mudança de dinâmica e sem mudança na temperatura.
- Divergência entre os dois motores quando operam nas mesmas condições (em operação normal os sinais dos dois sensores acompanham com correlação alta).

Verificações:
1. Verificar a fixação mecânica do sensor: base solta, parafuso frouxo ou adesivo degradado reduzem o acoplamento e alteram a leitura.
2. Medir com instrumento portátil de referência no mesmo ponto e comparar.
3. Se a diferença for maior que 10% (critério sugerido pela equipe, a validar com o responsável de instrumentação), reinstalar o sensor e repetir a comparação; persistindo, substituir.

## Perda de dados ou lacunas

- Lacunas de até 228 s já existem no histórico saudável e são toleradas pelo pipeline, porque as janelas móveis são definidas em tempo.
- Lacunas maiores, repetidas, indicam problema de comunicação entre o IO-Link Master e a plataforma.
- Verificar alimentação do IO-Link Master, cabo de rede e status da coleta na plataforma Forzy.

## Canal a-Peak zerado

Com o motor em operação, o a-Peak pode reportar zero por até cerca de 9 s após a partida e entre atualizações, porque o canal é latched. Isso é comportamento normal do sensor e não deve gerar ordem de serviço.

## Registro

Toda intervenção na instrumentação deve ser registrada em ordem de serviço com o tipo INSTRUMENTACAO. Após reinstalação ou troca do sensor, recomenda-se coletar novamente pelo menos 30 minutos em regime para confirmar que o baseline do ativo continua válido.
