# Base de conhecimento do assistente

Arquivos com prefixo `_` (como este) não são indexados.

Cada documento é um Markdown com frontmatter YAML:

```yaml
---
id: DOC-PRC-03                 # identificador citado nas respostas
titulo: Procedimento de inspeção e substituição de rolamentos
tipo: procedimento             # ficha_tecnica | procedimento | norma_referencia |
                               # guia_modelo | seguranca | relatorio_operacional
ativos: [MOTOR-01, MOTOR-02]   # ou [GERAL]
data_inicio: 2026-05-19        # opcional; só para registros datados
data_fim: 2026-05-19           # opcional
versao: "1.0"
origem: de onde veio o conteúdo e quem deve validá-lo
simulado: false
---
```

Cada seção `## Título` vira um trecho recuperável, citado como `[ID §Título]`.
Ao adicionar ou alterar um documento, o índice é reconstruído automaticamente
na próxima consulta (o manifesto guarda um hash das fontes), ou manualmente com
`python src/forzy_rag.py --indexar`.

## Origem do conteúdo

A Forzy não forneceu manuais nem histórico de manutenção. Os documentos foram
compilados pela equipe a partir dos relatórios das Sprints 2 e 3, dos dados
reais e de boas práticas de manutenção. Cada um declara a sua origem no campo
`origem` e deve ser validado pelo responsável técnico antes de uso em campo.
O histórico de ordens de serviço (`dados/manutencao/ordens_servico_SIMULADO.csv`)
é **simulado**.
