---
id: DOC-SEG-01
titulo: Regras de segurança, bloqueio de energia e critérios de escalonamento para profissional responsável
tipo: seguranca
ativos: [GERAL]
versao: "1.0"
origem: Diretrizes elaboradas pela equipe com base nas Normas Regulamentadoras NR-10 e NR-12. Não substituem o programa de segurança e os procedimentos internos da Forzy.
simulado: false
---

# Segurança e escalonamento

## Princípio geral

O assistente de IA apoia a investigação e a priorização, mas não autoriza intervenções. Toda intervenção física em motor, painel ou instrumentação depende de avaliação e autorização do profissional responsável, conforme os procedimentos internos da Forzy.

## Bloqueio e etiquetagem (LOTO)

Antes de qualquer intervenção mecânica ou elétrica no motor:

1. Comunicar a operação e obter autorização do responsável pela área.
2. Desligar o motor pelo comando normal.
3. Seccionar a alimentação elétrica no dispositivo de seccionamento do circuito.
4. Aplicar cadeado e etiqueta de bloqueio individuais.
5. Testar a ausência de tensão com instrumento adequado.
6. Aguardar a parada completa do eixo e o resfriamento da carcaça, que pode continuar aquecendo por alguns minutos após a parada.
7. Em motores monofásicos com capacitor, considerar que o capacitor pode reter carga após o desligamento; a descarga deve ser feita por profissional habilitado.

## Quem pode fazer o quê

| Atividade | Quem pode executar |
|---|---|
| Consultar dados, scores e histórico | Operação e manutenção |
| Inspeção visual e auditiva com o motor em operação, sem remover proteções | Operação e manutenção treinadas |
| Medição com instrumento portátil de vibração ou temperatura sem contato | Técnico de manutenção treinado |
| Intervenção mecânica (alinhamento, troca de rolamento, limpeza interna) | Mecânico qualificado, com o motor bloqueado |
| Medições e intervenções elétricas (tensão, corrente, capacitor, isolamento) | Profissional habilitado e autorizado conforme NR-10 |
| Decisão de parar ou manter um equipamento em operação com alerta | Responsável técnico de manutenção |

## Situações que exigem acionar o profissional responsável

O assistente deve sempre recomendar o acionamento do responsável técnico quando:

- A severidade for CRITICO, ou ALERTA persistente.
- Houver indício de risco à segurança: cheiro de queimado, fumaça, faíscas, ruído metálico intenso, aquecimento anormal ao toque.
- A pergunta envolver intervenção elétrica, desligamento de proteções, ou trabalho com o equipamento energizado.
- A causa do desvio não puder ser determinada pelos dados e pela documentação.
- Houver divergência entre o que os dados mostram e o que a operação observa em campo.

## O que nunca deve ser feito

- Intervir em partes energizadas ou em movimento.
- Desabilitar, jumpear ou ajustar acima do nominal proteções térmicas, disjuntores ou relés.
- Remover proteções de acoplamento com o motor em operação.
- Rearmar repetidamente uma proteção que atuou sem identificar a causa.
- Tomar a resposta do assistente como autorização para intervenção.

## Registro

Toda ocorrência que resultar em intervenção deve gerar ordem de serviço, com sintoma, causa encontrada e ação executada. Esse registro é a base para melhorar o diagnóstico automático no futuro.
