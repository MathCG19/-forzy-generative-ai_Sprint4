---
id: DOC-PRC-05
titulo: Procedimento para parada não programada e falha de partida do motor monofásico
tipo: procedimento
ativos: [MOTOR-01, MOTOR-02]
versao: "1.0"
origem: Procedimento compilado pela equipe com base em boas práticas de manutenção de motores monofásicos. Deve ser validado pelo responsável técnico de manutenção elétrica da Forzy antes do uso em campo.
simulado: false
---

# Procedimento para parada não programada e falha de partida

## Como a parada não programada aparece nos dados

Uma parada não programada deixa o motor com v-RMS em torno de 0,05 mm/s, exatamente como um motor desligado normalmente. Isoladamente, os valores parecem normais. Sinais que ajudam a reconhecê-la:

- Transição abrupta de OPERACAO para PARADO, sem a desaceleração gradual de uma parada comandada.
- Temperatura que continua subindo após a parada, por falta de ventilação.
- Score elevado durante a transição, que depois cai quando as amostras passam a ser comparadas com o baseline de motor parado. Esse é um ponto cego conhecido do detector (ver DOC-MOD-01).

A confirmação depende de informação de processo: o motor deveria estar ligado naquele horário? Essa informação não está disponível nos dados atuais da plataforma.

## Verificações iniciais, sem intervenção

1. Confirmar com a operação se a parada foi comandada.
2. Verificar se houve atuação de proteção: disjuntor-motor, relé térmico ou fusíveis. Não rearmar repetidamente uma proteção que atuou.
3. Verificar se houve queda de energia na planta.

## Diagnóstico elétrico

Somente por profissional habilitado em eletricidade, com o circuito desenergizado e bloqueado, conforme DOC-SEG-01:

1. Verificar a tensão de alimentação na entrada do motor (com equipamento e procedimento adequados).
2. Verificar o capacitor de partida e/ou o capacitor permanente: capacitância, estufamento, vazamento.
3. Verificar a chave centrífuga, quando existir: contatos e mecanismo.
4. Medir a resistência de isolamento dos enrolamentos.
5. Verificar conexões no terminal de ligação.

## Diagnóstico mecânico

Com o motor desligado e bloqueado:

1. Girar o eixo à mão: travamento indica problema em rolamento ou na carga acionada.
2. Verificar o acoplamento: rompimento do elemento elástico ou do acoplamento desconecta o motor da carga.
3. Verificar se a carga acionada está travada.

## Falha na partida (motor zumbe mas não gira)

Sintoma típico de motor monofásico com capacitor de partida defeituoso ou chave centrífuga aberta. Desligar imediatamente: o motor travado consome corrente elevada e aquece rapidamente. Encaminhar para diagnóstico elétrico.

## Mitigação proposta para o monitoramento

Para cobrir o ponto cego, recomenda-se integrar ao monitoramento um sinal de comando do motor (ligado/desligado) ou de corrente elétrica, permitindo distinguir parada comandada de parada não programada, e um monitor de transição de regime que trate mudanças inesperadas de estado como eventos a investigar.
