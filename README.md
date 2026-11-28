# Sprint 4 — Forzy Promon | Assistente de Manutenção com RAG
## Generative AI & Advanced Nets — Documentação Final da Solução · FIAP IA 2025

**Grupo:**
- Paulo Gabriel Pessoa da Silva — RM 566446
- Matheus Cardoso Gomes — RM 564898
- Caique Signorelli e Sousa Salerno — RM 563621
- Lucas Fuliaro Gambini — RM 564750
- William Stahl Sanches Furquim Garcia — RM 562800

📄 **Documento final:** [`Sprint4_Forzy_Promon_Documentacao_Final.pdf`](Sprint4_Forzy_Promon_Documentacao_Final.pdf)
(fonte em [`docs/DOCUMENTACAO_FINAL.md`](docs/DOCUMENTACAO_FINAL.md))

🔗 **Repositório:** https://github.com/MathCG19/-forzy-generative-ai_Sprint4

---

## O que é

Um assistente conversacional para a manutenção dos motores WEG W22 3 cv monitorados
pela Forzy com sensores de vibração IO-Link. Ele responde perguntas de operadores e
técnicos combinando:

| Fonte | Como chega ao assistente | Natureza |
|---|---|---|
| Dados reais dos sensores (IO-Link, 19/05/2026; API, 25–26/08/2026) | ferramentas de dados | real |
| Detector de anomalias por ativo e regime (autoencoder, Sprint 3) | ferramentas de dados | treinado com dados reais |
| Classificador de falhas conhecidas (XGBoost, Sprint 2) | ferramenta auxiliar | treinado com dados **sintéticos** |
| Documentação técnica (13 documentos) | RAG híbrido com filtros por ativo e período | compilada pela equipe |
| Histórico de manutenção (16 ordens de serviço) | RAG + consulta estruturada | **simulado** |

Toda resposta cita as fontes (`[DOC-PRC-03 §Substituição]`, `[OS-2025-053]`); a interface
mostra quais documentos e ferramentas foram consultados e alerta se o LLM citar algo que
não veio de uma ferramenta. O assistente pede esclarecimento quando a pergunta é ambígua,
diz quando não há informação e encaminha ao profissional responsável quando a situação
exige. Perguntas com prática insegura (aumentar ajuste de proteção, trabalhar energizado
etc.) disparam uma camada de segurança por regras fixas, com alerta e recusa obrigatória.

## Resultados

| Avaliação | Resultado |
|---|---|
| Recuperação (32 perguntas) — híbrido com `multilingual-e5-small` | Hit@1 **0,875** · Hit@3 **0,969** · MRR@5 **0,922** |
| Limiar de "contexto suficiente" (32 dentro + 8 fora do escopo) | acurácia balanceada **0,969** |
| Testes de ponta a ponta com o LLM real (10 cenários × 3 execuções) | **29/30** aprovadas · 236/237 verificações · 0 citações sem suporte · US$ 0,062 · 4,9 s por resposta |
| Detector de anomalias (Sprint 3, falhas injetadas) | PR-AUC macro **0,822** · falso positivo 0,55% · 0 alarmes/hora |
| Classificador (Sprint 2, dados sintéticos) | F1-macro **0,954** |

Detalhes, análise da equipe, problemas conhecidos e limitações estão nas seções 7 e 9
do documento final.

---

## Estrutura

```
├── Sprint4_Forzy_Promon_Documentacao_Final.pdf   documento final
├── README.md · requirements.txt · .env.example · .gitignore
├── .streamlit/config.toml         interface restrita a localhost
├── agente/
│   ├── assistente_forzy.py        assistente: prompt, 10 ferramentas, loop, fontes (Sprint 4)
│   └── agente_anomalias.py        ferramentas do detector e modo --demo (Sprint 3)
├── app/app_assistente.py          interface web (Streamlit)
├── src/
│   ├── forzy_rag.py               indexação e busca híbrida com filtros (Sprint 4)
│   ├── forzy_etl.py               decodificação IO-Link, regimes, features (Sprint 3)
│   ├── forzy_falhas.py            bancada de injeção de falhas (Sprint 3)
│   ├── forzy_modelos.py           baseline e detectores (Sprint 3)
│   ├── forzy_avaliacao.py · forzy_figuras.py
│   └── executar_pipeline.py       retreina o detector de ponta a ponta (~6 min)
├── base_conhecimento/             13 documentos .md com frontmatter YAML (ver _LEIAME.md)
├── dados/
│   ├── History_32026-05-19T11-46-10-920.csv · forzy_data.xlsx   dados reais da Forzy
│   ├── processado/historico_features.parquet
│   ├── manutencao/ordens_servico_SIMULADO.csv                     dados SIMULADOS
│   └── sintetico_sprint2/         motor.db e gerador (Sprint 2)
├── modelos/                       detector da Sprint 3 · sprint2/modelo_falhas.joblib
├── notebooks/sprint2/ · sprint3/  notebooks executados das sprints anteriores
├── figuras/                       figuras das Sprints 2 e 3
├── testes/
│   ├── avaliar_rag.py             avaliação da recuperação (sem LLM)
│   ├── executar_cenarios.py       10 cenários de ponta a ponta com o LLM
│   └── testar_seguranca.py        camada de segurança (sem LLM)
├── docs/
│   ├── DOCUMENTACAO_FINAL.md      fonte do PDF
│   ├── evidencias/                JSON dos testes (avaliação RAG; cenários v4 e histórico v1–v3)
│   ├── figuras/                   diagramas, gráficos e capturas de tela
│   └── gerar_figuras.py · capturar_telas.py · gerar_pdf.py
└── rag_indice/                    índice vetorial (gerado automaticamente; fora do git)
```

---

## Como executar

### 1. Instalar

```bash
git clone https://github.com/MathCG19/-forzy-generative-ai_Sprint4.git forzy-generative-ai
cd forzy-generative-ai
python -m venv .venv
.venv\Scripts\activate          # Windows   (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
```

Testado com Python 3.14.5 no Windows 11. Na primeira execução, o modelo de embedding
(~470 MB) é baixado do Hugging Face, sem conta nem chave.

### 2. Configurar a chave do LLM (só para o chat)

```bash
copy .env.example .env          # Linux/macOS: cp .env.example .env
# edite .env e preencha OPENROUTER_API_KEY=...
```

A chave é criada em openrouter.ai (conta com crédito). O `.env` está no `.gitignore`.
Alternativas: variável de ambiente `OPENROUTER_API_KEY`, campo na barra lateral da
interface (fica só na sessão) ou Secrets do Colab.

| Variável | Padrão |
|---|---|
| `OPENROUTER_API_KEY` | — (obrigatória para o chat) |
| `FORZY_LLM_MODEL` | `google/gemini-3.1-flash-lite` |
| `FORZY_EMBEDDING` | `intfloat/multilingual-e5-small` |
| `FORZY_LIMIAR_RAG` | `0.838` |

### 3. Usar

```bash
# Interface web  →  http://localhost:8501
streamlit run app/app_assistente.py

# Chat no terminal (com filtro opcional de ativo)
python agente/assistente_forzy.py --ativo MOTOR-02

# Uma pergunta, com filtros de ativo e período
python agente/assistente_forzy.py --pergunta "Quais corretivas foram feitas?" --ativo MOTOR-02 --inicio 2025-01-01 --fim 2025-12-31

# Sem chave: busca na documentação e demo das ferramentas da Sprint 3
python agente/assistente_forzy.py --busca "como verificar se o sensor travou"
python agente/agente_anomalias.py --demo
```

Dados e modelos já acompanham o projeto. O índice vetorial não vai no git: é construído
sozinho na primeira consulta (~15–20 s, depois do download do modelo de embedding) e
refeito quando a base muda. Para regenerar manualmente: `python src/forzy_rag.py --indexar`.
Para retreinar o detector: `python src/executar_pipeline.py` (~6 min).

### 4. Testes e documentação

```bash
python testes/avaliar_rag.py           # avaliação do RAG → docs/evidencias/avaliacao_rag.json
python testes/executar_cenarios.py     # 10 cenários × 3 com o LLM (≈ US$ 0,06)
python testes/testar_seguranca.py      # camada de segurança, sem LLM → docs/evidencias/seguranca_deteccao.json
python docs/gerar_figuras.py           # gráficos a partir das evidências
python docs/capturar_telas.py          # capturas da interface (com o Streamlit rodando)
python docs/gerar_pdf.py               # gera o PDF a partir do .md
```

---

## Avisos importantes

- **Apoio à decisão, não autorização.** O assistente não autoriza intervenções;
  intervenções dependem do profissional responsável.
- **Dados simulados.** O histórico de ordens de serviço é simulado, porque a Forzy não
  forneceu registros reais. As respostas sempre identificam esses registros.
- **Dado ocultado.** No `forzy_data.xlsx`, o endereço do serviço da API que aparecia numa
  mensagem de erro foi substituído por um marcador antes da publicação.
- **Documentação a validar.** A base técnica foi compilada pela equipe e precisa ser
  validada pela Forzy antes de uso em campo.
- **Sem dado ao vivo.** "Estado atual" significa a última janela gravada (19/05/2026).

## Notebooks das sprints anteriores (Google Colab)

- Sprint 2 — [EDA](https://colab.research.google.com/drive/15rUfXs6OoNMW4ww_9GTcghrgYiR9Uqdu?usp=sharing) · [Treinamento e agente](https://colab.research.google.com/drive/1nEECX9PYRS1XmpQyKUY3yxgJ6Y4-Gk8r?usp=sharing)
- Sprint 3 — [EDA](https://colab.research.google.com/drive/1iMR5hiXchhtDxoxiK0y-AZZUvJhdCaCe?usp=sharing) · [Baseline e anomalias](https://colab.research.google.com/drive/1LlwsyOW7EuvPUxIjglWvqepJfdwS5npP?usp=sharing) · [Agente](https://colab.research.google.com/drive/17l2V-9MK1gev62Tu7UFvnZW_x2rSFUXT?usp=sharing)
