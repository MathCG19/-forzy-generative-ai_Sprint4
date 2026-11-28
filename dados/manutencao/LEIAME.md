# Histórico de manutenção — DADOS SIMULADOS

`ordens_servico_SIMULADO.csv` contém 16 ordens de serviço **criadas pela equipe**
para demonstrar a consulta ao histórico de manutenção. A Forzy não forneceu
registros reais de manutenção ou de falhas.

As datas foram escolhidas para serem coerentes com os dados reais (sensores
instalados em 03/02/2026, coleta do histórico IO-Link em 19/05/2026), mas
sintomas, diagnósticos, peças e horas de parada são fictícios. Toda resposta
do assistente que usa estes registros os identifica como simulados.

| Coluna | Descrição |
|---|---|
| os_id | identificador (OS-AAAA-NNN), usado como citação |
| ativo | MOTOR-01 ou MOTOR-02 |
| data_abertura, data_conclusao | AAAA-MM-DD; conclusão vazia = em aberto |
| tipo | PREVENTIVA, CORRETIVA, PREDITIVA, INSPECAO, INSTRUMENTACAO |
| sistema | rolamentos, refrigeracao, eletrico, acoplamento, instrumentacao, geral |
| sintoma, diagnostico, acao_executada, pecas | texto livre |
| horas_parada | horas de indisponibilidade |
| executante | função (não há nomes de pessoas) |
| status | ABERTA ou CONCLUIDA |
| simulado | sempre "sim" |
