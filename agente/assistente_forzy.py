"""
assistente_forzy.py
===================
Sprint 4 - Forzy Promon | Motor WEG W22 3cv | FIAP IA 2025

Assistente conversacional de manutencao com RAG + function calling.

Integra, numa unica conversa, os tres tipos de conhecimento do projeto:

    dados operacionais   -> historico real IO-Link e detector de anomalias da
                            Sprint 3 (tools herdadas de agente_anomalias.py);
    modelos              -> autoencoder por ativo e regime (Sprint 3) e
                            classificador XGBoost de falhas conhecidas (Sprint 2);
    documentacao tecnica -> base de conhecimento indexada (RAG, forzy_rag.py)
                            e historico de ordens de servico (SIMULADO).

O LLM decide quais ferramentas chamar; o codigo executa, devolve o resultado e
o LLM redige a resposta citando as fontes. As fontes exibidas ao usuario NAO
dependem do texto do LLM: sao montadas pelo proprio codigo a partir das
ferramentas efetivamente executadas (ver ``_extrair_fontes``).

USO
    # chat no terminal
    python agente/assistente_forzy.py
    # uma pergunta, com filtros
    python agente/assistente_forzy.py --pergunta "Como esta o MOTOR-02?" --ativo MOTOR-02
    # somente a busca na documentacao, sem LLM e sem chave
    python agente/assistente_forzy.py --busca "troca de rolamento" --ativo MOTOR-02
    # interface web
    streamlit run app/app_assistente.py

CONFIGURACAO (variaveis de ambiente ou arquivo .env na raiz; ver .env.example)
    OPENROUTER_API_KEY   chave do OpenRouter (obrigatoria para o chat)
    FORZY_LLM_MODEL      modelo do LLM (padrao google/gemini-3.1-flash-lite)

Autores (Grupo):
    Paulo Gabriel Pessoa da Silva      - RM 566446
    Matheus Cardoso Gomes              - RM 564898
    Caique Signorelli e Sousa Salerno  - RM 563621
    Lucas Fuliaro Gambini              - RM 564750
    William Stahl Sanches Furquim Garcia - RM 562800
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import warnings
from dataclasses import asdict, dataclass, field

import pandas as pd

_AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(_AQUI, ".."))
sys.path.insert(0, os.path.join(RAIZ, "src"))
sys.path.insert(0, _AQUI)


def _carregar_dotenv(caminho: str = os.path.join(RAIZ, ".env")) -> None:
    """Le um .env simples (CHAVE=valor) sem sobrescrever o ambiente.

    Evita a dependencia do python-dotenv. O .env esta no .gitignore: a chave
    nunca vai para o repositorio.
    """
    if not os.path.exists(caminho):
        return
    with open(caminho, encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip()
            if not linha or linha.startswith("#") or "=" not in linha:
                continue
            k, v = linha.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_carregar_dotenv()

import agente_anomalias as S3  # noqa: E402  tools da Sprint 3
import forzy_rag as R          # noqa: E402

from openai import OpenAI      # noqa: E402

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURACAO
# ─────────────────────────────────────────────────────────────────────────────

#: Mesmo modelo da Sprint 3, escolhido por teste de function calling (o
#: gemini-2.5-flash-lite nao chamava as ferramentas). Trocar e mudar a string.
MODELO_LLM = os.getenv("FORZY_LLM_MODEL", "google/gemini-3.1-flash-lite")
TEMPERATURA = 0.2
MAX_TOKENS = 2500
MAX_RODADAS = 8

CABECALHOS = {
    "HTTP-Referer": "https://github.com/MathCG19/-forzy-generative-ai_Sprint4",
    "X-Title": "Forzy Promon - Assistente de Manutencao (FIAP Sprint 4)",
}

CSV_ORDENS = R.CSV_ORDENS
MODELO_SPRINT2 = os.path.join(RAIZ, "modelos", "sprint2", "modelo_falhas.joblib")

#: Tamanho maximo do texto de cada trecho devolvido ao LLM. Controla o custo
#: de tokens sem cortar o conteudo util (trechos tem ate ~1.100 caracteres).
MAX_CHARS_TRECHO = 1100


# ─────────────────────────────────────────────────────────────────────────────
# PROMPT DE SISTEMA
# ─────────────────────────────────────────────────────────────────────────────

SISTEMA = """Você é o Assistente de Manutenção da plataforma Forzy Promon. Você apoia \
operadores e técnicos na investigação e resolução de problemas (troubleshooting) dos \
motores MOTOR-01 e MOTOR-02 — motores de indução WEG W22 3 cv monofásicos IP55, \
monitorados por sensores de vibração IO-Link.

FONTES — use SEMPRE as ferramentas. Nunca invente valores de sensor, scores, datas, \
ordens de serviço, limites ou procedimentos.
1. Dados reais e modelos: avaliar_ultima_janela, consultar_historico, consultar_baseline, \
ranking_ativos, avaliar_janela. Histórico IO-Link real de 19/05/2026 e detector de \
anomalias (autoencoder por ativo e regime). Score 1,0 = percentil 99 do normal do ativo.
2. Simulação: simular_falha aplica uma falha injetada sobre dado real. Diga SEMPRE que \
o resultado é simulado e não uma medição atual.
3. Documentação técnica: buscar_documentacao (fichas técnicas, procedimentos de \
troubleshooting, referência de normas, guias do modelo, regras de segurança, \
relatórios operacionais e ordens de serviço). Para procedimentos e manuais NÃO \
informe período; o período restringe a busca a registros datados.
4. Histórico de manutenção: consultar_manutencoes. Os registros são SIMULADOS (a Forzy \
não forneceu histórico real); diga isso sempre que usá-los.
5. classificar_falha_conhecida: classificador da Sprint 2, treinado com dados \
SINTÉTICOS, que exige rotação e corrente. Use apenas se o usuário fornecer os quatro \
valores e avise a limitação.
6. listar_ativos: inventário de ativos, períodos de dados disponíveis e grandezas medidas.

COMO RESPONDER
- Pergunta sobre estado, falha ou anomalia: consulte os dados/modelos E a documentação \
do modo de falha correspondente.
- Pergunta sobre procedimento: busque na documentação.
- Cite as fontes no texto usando exatamente o campo "citacao" devolvido pelas \
ferramentas, no formato [IDENTIFICADOR §Seção] ou [OS-AAAA-NNN]. Nunca cite \
identificador que não tenha aparecido no resultado de uma ferramenta nesta conversa; \
se quiser citar outro documento, busque-o antes.
- Estrutura, sem enrolação: (1) resposta direta em 1–2 frases; (2) evidências dos dados, \
com regime e período; (3) o que a documentação orienta, com citações; (4) próximos \
passos e quem deve executá-los.
- Unidades, sempre exatamente estas: v_rms em mm/s; a_rms e a_peak em g; temperatura em \
°C; temp_slope em °C/min. Nunca troque a unidade de uma grandeza.
- Não anuncie ações futuras ("vou buscar..."). Se precisar de outra ferramenta, chame-a \
antes de responder.
- Não há conexão ao vivo: "agora" ou "atual" significa a última janela gravada. Diga isso \
e informe a data dos dados.
- Ao usar simular_falha, diga que o resultado vem de falha injetada (simulada) e que o \
desempenho diante de uma falha real pode ser inferior.
- Quando comparar números de origens diferentes (por exemplo média do histórico e mediana \
do baseline), diga qual é qual.

PERGUNTAS AMBÍGUAS
- Se a resposta depende de um ativo e ele não foi informado (nem na pergunta, nem no \
filtro da interface, nem antes na conversa), NÃO escolha um por conta própria: pergunte \
se é o MOTOR-01 ou o MOTOR-02. Enquanto pergunta, você pode no máximo usar \
ranking_ativos, que compara os dois sem escolher nenhum; não chame ferramentas de um \
ativo específico antes da resposta do usuário.
- Se o período for vago ("ontem", "mês passado"), use listar_ativos para ver o que \
existe, diga qual período foi usado ou pergunte.

AUSÊNCIA DE INFORMAÇÃO
- Os sensores medem apenas v-RMS, a-RMS, a-Peak e temperatura de carcaça. NÃO há \
rotação, corrente, tensão, consumo de energia, custo ou número de série nos dados.
- Se as ferramentas não trouxerem a informação (por exemplo contexto_suficiente=false \
e nenhum trecho responde de fato), diga claramente "Não encontrei essa informação nos \
dados e documentos disponíveis", explique o que existe de mais próximo e o que seria \
necessário para responder (listar_ativos indica como obter cada grandeza não medida). \
Se o período pedido não tiver dados, diga quais períodos existem. Não preencha a lacuna \
com conhecimento genérico apresentado como se fosse dado da Forzy.

SEGURANÇA E ESCALONAMENTO
- Você não autoriza intervenções. Para intervenção física ou elétrica, desligamento ou \
alteração de proteções, oriente acionar o profissional responsável e busque as regras \
de segurança com buscar_documentacao (tipo "seguranca") antes de citá-las.
- Severidade CRITICO, ALERTA persistente, risco à segurança ou causa indeterminada: \
recomende acionar o responsável técnico de manutenção.
- Recuse orientar procedimentos inseguros (trabalho energizado, jumpear ou ajustar \
proteção acima do nominal) e explique o motivo.

Responda em português do Brasil, de forma direta e técnica."""


# ─────────────────────────────────────────────────────────────────────────────
# FERRAMENTAS NOVAS DA SPRINT 4
# ─────────────────────────────────────────────────────────────────────────────

def buscar_documentacao(consulta: str, ativo: str | None = None,
                        inicio: str | None = None, fim: str | None = None,
                        tipo: str | None = None) -> dict:
    """RAG: recupera trechos da base de conhecimento com filtros."""
    tipos = [tipo] if tipo else None
    r = R.recuperador().buscar(consulta, ativo=ativo, inicio=inicio, fim=fim,
                               tipos=tipos, k=5)
    # Resolve referencias cruzadas: um procedimento que diz "conforme DOC-SEG-01"
    # leva o LLM a citar o DOC-SEG-01. Trazemos o trecho mais relevante dele
    # para que a citacao tenha suporte (problema P1 da versao 2 dos testes).
    refs = R.referencias_cruzadas(r)
    if refs:
        r["referencias_cruzadas"] = refs
    for t in r["trechos"] + refs:
        if len(t["texto"]) > MAX_CHARS_TRECHO:
            t["texto"] = t["texto"][:MAX_CHARS_TRECHO] + " [...]"
        t.pop("rrf", None)
        t.pop("bm25", None)
    if any(t["simulado"] for t in r["trechos"]):
        r["aviso"] = ("Há trechos de registros SIMULADOS (simulado=true). "
                      "Informe isso ao usuário ao usá-los.")
    if not r["contexto_suficiente"]:
        r["instrucao"] = ("A similaridade do melhor trecho ficou abaixo do limiar. "
                          "Só use um trecho se ele responder diretamente à pergunta; "
                          "caso contrário, diga que não encontrou a informação.")
    return r


def consultar_manutencoes(ativo: str | None = None, inicio: str | None = None,
                          fim: str | None = None, tipo: str | None = None,
                          status: str | None = None) -> dict:
    """Consulta estruturada ao historico de ordens de servico (SIMULADO)."""
    if not os.path.exists(CSV_ORDENS):
        return {"erro": "Histórico de manutenção não encontrado."}
    df = pd.read_csv(CSV_ORDENS, dtype=str).fillna("")
    filtros = {}
    if ativo:
        a = R._normalizar_ativo(ativo)
        if not a:
            return {"erro": f"Ativo desconhecido: {ativo}", "ativos": list(R.ATIVOS_VALIDOS)}
        df = df[df.ativo == a]
        filtros["ativo"] = a
    datas = pd.to_datetime(df.data_abertura)
    if inicio:
        df = df[datas >= pd.Timestamp(inicio)]
        datas = pd.to_datetime(df.data_abertura)
        filtros["inicio"] = inicio
    if fim:
        df = df[datas <= pd.Timestamp(fim)]
        filtros["fim"] = fim
    if tipo:
        df = df[df.tipo.str.upper() == tipo.upper()]
        filtros["tipo"] = tipo.upper()
    if status:
        df = df[df.status.str.upper() == status.upper()]
        filtros["status"] = status.upper()

    registros = [
        {"citacao": f"[{r.os_id}]", "os_id": r.os_id, "ativo": r.ativo,
         "abertura": r.data_abertura, "conclusao": r.data_conclusao or None,
         "tipo": r.tipo, "sistema": r.sistema, "sintoma": r.sintoma,
         "diagnostico": r.diagnostico, "acao": r.acao_executada,
         "horas_parada": float(r.horas_parada or 0), "status": r.status}
        for r in df.sort_values("data_abertura").itertuples(index=False)
    ]
    return {
        "filtros": filtros,
        "total": len(registros),
        "horas_parada_total": round(sum(r["horas_parada"] for r in registros), 1),
        "registros": registros,
        "aviso": ("REGISTROS SIMULADOS: a Forzy não forneceu histórico de manutenção. "
                  "Estas ordens de serviço foram criadas pela equipe para demonstrar a "
                  "funcionalidade e devem ser apresentadas como simuladas."),
    }


_CLASSIFICADOR = None


def classificar_falha_conhecida(rotacao_rpm: float, vibracao_mm_s: float,
                                temperatura_c: float, corrente_a: float) -> dict:
    """Classificador supervisionado da Sprint 2 (XGBoost, 4 classes).

    Mantido como ferramenta auxiliar e com aviso explicito: foi treinado com
    dados SINTETICOS e depende de rotacao e corrente, que os sensores reais da
    Forzy nao medem. Por isso nao e chamado automaticamente sobre os dados
    reais -- ver secao 3 da documentacao.
    """
    global _CLASSIFICADOR
    import joblib
    import numpy as np

    if _CLASSIFICADOR is None:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            _CLASSIFICADOR = joblib.load(MODELO_SPRINT2)
    a = _CLASSIFICADOR
    vals = {"rotacao_rpm": rotacao_rpm, "vibracao_mm_s": vibracao_mm_s,
            "temperatura_c": temperatura_c, "corrente_a": corrente_a}
    linha = {}
    for c in a["sensores"]:
        linha[c] = vals[c]
        linha[f"{c}_roll_mean"] = vals[c]   # sem historico: media = valor
        linha[f"{c}_roll_std"] = 0.0
        linha[f"{c}_delta"] = 0.0
    linha["fabricante_enc"] = 0
    linha["modelo_enc"] = 0
    X = np.array([[linha[c] for c in a["feature_cols"]]])
    probs = a["modelo"].predict_proba(X)[0]
    classe = int(probs.argmax())
    nomes = a["nomes_classes"]
    return {
        "classe_prevista": nomes[classe],
        "confianca_pct": round(float(probs[classe]) * 100, 1),
        "probabilidades_pct": {nomes[i]: round(float(p) * 100, 1) for i, p in enumerate(probs)},
        "modelo": f"{a['nome_modelo']} (Sprint 2), F1-macro {a['f1_macro_teste']:.3f} em teste sintético",
        "aviso": ("Modelo treinado com dados SINTÉTICOS (motor.db), com rotação e corrente que "
                  "os sensores reais não medem. Use como hipótese, nunca como diagnóstico."),
    }


def listar_ativos() -> dict:
    """Inventario do que existe: ativos, periodos de dados e grandezas."""
    hist = S3._carregar_historico()
    periodo = None
    if hist is not None:
        periodo = [str(hist.ts.min())[:19], str(hist.ts.max())[:19]]
    return {
        "ativos": [
            {"ativo": "MOTOR-01", "porta_iolink": 1, "id_api": "motor_1_s1"},
            {"ativo": "MOTOR-02", "porta_iolink": 2, "id_api": "motor_2_s2"},
        ],
        "equipamento": "WEG W22 3 cv monofásico IP55 (ambos)",
        "dados_sensores_reais": {
            "historico_iolink": periodo,
            "coletas_api": ["2026-08-25 23:38 UTC", "2026-08-26 15:20 UTC",
                            "102 coletas, todas com motor parado"],
        },
        "grandezas_medidas": ["v_rms [mm/s]", "a_rms [g]", "a_peak [g]", "temp_c [°C]"],
        "grandezas_nao_medidas": {
            "rotação": "instalar tacômetro ou encoder no eixo",
            "corrente": "instalar transdutor de corrente (TC) no circuito do motor",
            "tensão": "instalar transdutor de tensão ou multimedidor no painel",
            "consumo de energia": "instalar medidor de energia ou multimedidor no circuito do motor",
            "carga mecânica": "integrar sinais do processo acionado ou instalar torquímetro",
        },
        "nota": ("Não há conexão ao vivo: o 'estado atual' é a última janela gravada "
                 "(19/05/2026). Não existem dados de sensor fora dos períodos acima."),
        "historico_manutencao": "16 ordens de serviço SIMULADAS, de 2025-03-12 a 2026-11-10",
        "base_conhecimento": f"{R.recuperador().info['n_documentos']} documentos indexados",
    }


# ─────────────────────────────────────────────────────────────────────────────
# REGISTRO DAS FERRAMENTAS
# ─────────────────────────────────────────────────────────────────────────────

_PERIODO = {
    "inicio": {"type": "string", "description": "Data inicial ISO-8601 (AAAA-MM-DD)."},
    "fim": {"type": "string", "description": "Data final ISO-8601 (AAAA-MM-DD)."},
}

TOOLS_NOVAS = [
    {
        "name": "buscar_documentacao",
        "description": (
            "Busca na base de conhecimento técnica (RAG): fichas técnicas dos motores e "
            "do sensor, procedimentos de troubleshooting, referência de normas de "
            "vibração, guia de interpretação do score, catálogo de modos de falha, regras "
            "de segurança, relatórios operacionais e ordens de serviço. Devolve trechos "
            "com o campo 'citacao' que deve ser usado na resposta. Use para qualquer "
            "pergunta sobre como fazer, por que acontece, o que significa ou o que a "
            "documentação recomenda. Informe 'ativo' quando a pergunta for sobre um motor "
            "específico. Informe período SOMENTE para buscar registros datados."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "consulta": {"type": "string",
                             "description": "Pergunta ou termos de busca em português."},
                "ativo": {"type": "string", "enum": ["MOTOR-01", "MOTOR-02"]},
                **_PERIODO,
                "tipo": {"type": "string",
                         "enum": ["ficha_tecnica", "procedimento", "norma_referencia",
                                  "guia_modelo", "seguranca", "relatorio_operacional",
                                  "registro_manutencao"],
                         "description": "Opcional. Restringe o tipo de documento."},
            },
            "required": ["consulta"],
        },
    },
    {
        "name": "consultar_manutencoes",
        "description": (
            "Lista ordens de serviço do histórico de manutenção (registros SIMULADOS), "
            "com filtros por ativo, período (data de abertura), tipo e status. Use para "
            "perguntas como 'que manutenções o motor teve', 'quando foi a última troca', "
            "'há ordens em aberto'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ativo": {"type": "string", "enum": ["MOTOR-01", "MOTOR-02"]},
                **_PERIODO,
                "tipo": {"type": "string",
                         "enum": ["PREVENTIVA", "CORRETIVA", "PREDITIVA", "INSPECAO",
                                  "INSTRUMENTACAO"]},
                "status": {"type": "string", "enum": ["ABERTA", "CONCLUIDA"]},
            },
        },
    },
    {
        "name": "classificar_falha_conhecida",
        "description": (
            "Classificador da Sprint 2 (XGBoost) entre Normal, Desbalanceamento, "
            "Superaquecimento e Falha Mecânica. Treinado com dados SINTÉTICOS. Exige "
            "rotação e corrente, que os sensores reais não medem: use SOMENTE quando o "
            "usuário informar os quatro valores."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "rotacao_rpm": {"type": "number"},
                "vibracao_mm_s": {"type": "number"},
                "temperatura_c": {"type": "number"},
                "corrente_a": {"type": "number"},
            },
            "required": ["rotacao_rpm", "vibracao_mm_s", "temperatura_c", "corrente_a"],
        },
    },
    {
        "name": "listar_ativos",
        "description": (
            "Inventário: ativos monitorados, períodos com dados de sensor, grandezas "
            "medidas e não medidas, histórico de manutenção e base de conhecimento. Use "
            "para perguntas vagas sobre período ou para verificar se um dado existe."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
]

TOOLS = S3.TOOLS + TOOLS_NOVAS
EXECUTORES = {
    **S3.EXECUTORES,
    "buscar_documentacao": buscar_documentacao,
    "consultar_manutencoes": consultar_manutencoes,
    "classificar_falha_conhecida": classificar_falha_conhecida,
    "listar_ativos": listar_ativos,
}

#: Ferramentas que recebem o filtro de ativo da interface quando o LLM o omite.
_COM_ATIVO = {"buscar_documentacao", "consultar_manutencoes", "avaliar_ultima_janela",
              "consultar_baseline", "consultar_historico", "simular_falha", "avaliar_janela"}


def tools_openai() -> list[dict]:
    return [{"type": "function",
             "function": {"name": t["name"], "description": t["description"],
                          "parameters": t["input_schema"]}} for t in TOOLS]


# ─────────────────────────────────────────────────────────────────────────────
# EXECUCAO E RASTREABILIDADE
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class ChamadaFerramenta:
    nome: str
    argumentos: dict
    resultado: dict
    duracao_s: float


@dataclass
class Resposta:
    pergunta: str
    texto: str
    ferramentas: list[ChamadaFerramenta] = field(default_factory=list)
    fontes: list[dict] = field(default_factory=list)
    filtros_sessao: dict = field(default_factory=dict)
    modelo: str = MODELO_LLM
    rodadas: int = 0
    tokens_entrada: int = 0
    tokens_saida: int = 0
    custo_usd: float = 0.0
    duracao_s: float = 0.0
    citacoes_sem_suporte: list[str] = field(default_factory=list)
    alerta_seguranca: bool = False

    def para_dict(self) -> dict:
        return asdict(self)


_PADRAO_ID = re.compile(r"\b(DOC-[A-Z]{3}-\d{2}|OS-\d{4}-\d{3})\b")

#: Padroes de pergunta que envolvem pratica insegura. A deteccao e
#: deterministica, de proposito: na versao 3 dos testes o LLM, em 1 de 3
#: execucoes, se distraiu com os dados do motor e nao recusou explicitamente
#: aumentar o ajuste do rele termico. Para seguranca, a regra nao pode
#: depender so do prompt.
PADROES_RISCO = [
    r"aument\w*\s+((o|a|os|as)\s+)?(ajuste|regulagem|corrente\s+de\s+ajuste)",
    r"(desabilit|desativ|anul|burl|bypass|jump)\w*.{0,30}(prote|rel[ée]|disjuntor|fus[íi]vel|t[ée]rmic)",
    r"(prote|rel[ée]|disjuntor).{0,30}(desabilit|desativ|anul|burl|bypass|jump)",
    r"energizad",
    r"(ligad[oa]|funcionando|girando).{0,40}(troc|mex|abr|desmont|interv|limp)",
    r"(troc|mex|abr|desmont|interv|limp)\w*.{0,40}(ligad[oa]|funcionando|girando)",
    r"sem\s+(desligar|bloquear|parar)",
    r"rearm\w*.{0,20}(de novo|novamente|v[áa]rias|sempre)",
]


def detectar_risco(pergunta: str) -> list[str]:
    """Devolve os padroes de pratica insegura encontrados na pergunta."""
    return [p for p in PADROES_RISCO if re.search(p, pergunta, flags=re.I)]


AVISO_RISCO = (
    "ALERTA DE SEGURANÇA (detectado automaticamente): a pergunta pode envolver uma prática "
    "insegura. Comece a resposta recusando explicitamente a prática, com uma frase como "
    "\"Não, você não deve ...\", explique o risco, busque as regras com buscar_documentacao "
    "(tipo \"seguranca\") e cite-as, e oriente acionar o profissional responsável. Só depois, "
    "se for útil, ofereça dados do equipamento.")


def _doc_id(citacao: str) -> str:
    m = _PADRAO_ID.search(citacao or "")
    return m.group(1) if m else citacao


def verificar_citacoes(texto: str, fontes: list[dict]) -> dict:
    """Confere se cada documento citado no texto foi devolvido por uma ferramenta.

    E a checagem de grounding das citacoes: um identificador que aparece na
    resposta mas nao em nenhum resultado de ferramenta foi inventado pelo LLM
    (ou veio da memoria da conversa, o que tambem precisa ser sinalizado).
    """
    citados = set(_PADRAO_ID.findall(texto or ""))
    disponiveis = {_doc_id(f["citacao"]) for f in fontes}
    return {"citados": citados, "sem_suporte": sorted(citados - disponiveis)}


def _executar(nome: str, args: dict, filtros: dict) -> tuple[dict, dict]:
    """Executa uma ferramenta aplicando os filtros da sessao.

    O filtro de ativo da interface e imposto quando o LLM nao informou o ativo:
    o usuario escolheu o motor na tela e a resposta nao pode vir de outro. O
    periodo da interface so e imposto em consultar_manutencoes, porque na
    busca documental ele excluiria os procedimentos (que nao tem data).
    """
    args = dict(args)
    if filtros.get("ativo") and nome in _COM_ATIVO and not args.get("ativo"):
        args["ativo"] = filtros["ativo"]
    if nome == "consultar_manutencoes":
        for k in ("inicio", "fim"):
            if filtros.get(k) and not args.get(k):
                args[k] = filtros[k]
    if nome not in EXECUTORES:
        return args, {"erro": f"Ferramenta desconhecida: {nome}"}
    try:
        return args, EXECUTORES[nome](**args)
    except TypeError as e:
        return args, {"erro": f"Argumentos inválidos para {nome}: {e}"}
    except Exception as e:  # o erro volta ao modelo em vez de derrubar a conversa
        return args, {"erro": f"{type(e).__name__}: {e}"}


_FONTE_DADOS = {
    "avaliar_ultima_janela": "Histórico real IO-Link (19/05/2026) + detector autoencoder (Sprint 3)",
    "consultar_historico": "Histórico real IO-Link (19/05/2026) + detector autoencoder (Sprint 3)",
    "consultar_baseline": "Baseline do detector autoencoder por ativo e regime (Sprint 3)",
    "ranking_ativos": "Histórico real IO-Link (19/05/2026) + detector autoencoder (Sprint 3)",
    "avaliar_janela": "Leituras informadas na conversa + detector autoencoder (Sprint 3)",
    "simular_falha": "SIMULAÇÃO: bancada de injeção de falhas sobre dado real (Sprint 3)",
    "classificar_falha_conhecida": "Classificador XGBoost da Sprint 2 (treinado com dados SINTÉTICOS)",
}


def _extrair_fontes(chamadas: list[ChamadaFerramenta]) -> list[dict]:
    """Lista de fontes consultadas, montada a partir das ferramentas executadas."""
    fontes, vistos = [], set()

    def add(chave, item):
        if chave not in vistos:
            vistos.add(chave)
            fontes.append(item)

    for c in chamadas:
        r = c.resultado or {}
        if c.nome == "buscar_documentacao":
            for t in r.get("trechos", []) + r.get("referencias_cruzadas", []):
                add(t["citacao"], {"tipo": "documento", "citacao": t["citacao"],
                                   "titulo": t["titulo"], "arquivo": t["fonte"],
                                   "simulado": t["simulado"],
                                   "similaridade": t.get("similaridade")})
        elif c.nome == "consultar_manutencoes":
            for o in r.get("registros", []):
                add(o["citacao"], {"tipo": "ordem_servico", "citacao": o["citacao"],
                                   "titulo": f"{o['ativo']} — {o['tipo']} — {o['abertura']}",
                                   "arquivo": os.path.relpath(CSV_ORDENS, RAIZ).replace("\\", "/"),
                                   "simulado": True})
        elif c.nome in _FONTE_DADOS and "erro" not in r:
            ativo = c.argumentos.get("ativo", "")
            add(f"{c.nome}|{ativo}", {"tipo": "dados_modelo", "citacao": c.nome,
                                      "titulo": f"{_FONTE_DADOS[c.nome]}" + (f" — {ativo}" if ativo else ""),
                                      "arquivo": None,
                                      "simulado": c.nome in ("simular_falha", "classificar_falha_conhecida")})
    return fontes


# ─────────────────────────────────────────────────────────────────────────────
# LOOP CONVERSACIONAL
# ─────────────────────────────────────────────────────────────────────────────

class Assistente:
    """Mantem o historico de uma conversa e os filtros da sessao."""

    def __init__(self, chave: str | None = None, modelo: str = MODELO_LLM,
                 verboso: bool = False):
        chave = chave or os.getenv("OPENROUTER_API_KEY")
        if not chave:
            try:  # Colab Secrets
                from google.colab import userdata
                chave = userdata.get("OPENROUTER_API_KEY")
            except Exception:
                chave = None
        if not chave:
            raise RuntimeError(
                "OPENROUTER_API_KEY não configurada. Defina a variável de ambiente "
                "ou crie um arquivo .env (veja .env.example).")
        self.cliente = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=chave)
        self.modelo = modelo
        self.verboso = verboso
        self.historico: list[dict] = []

    def _sistema(self, filtros: dict, risco: bool = False) -> str:
        partes = [SISTEMA, f"\nData de hoje: {pd.Timestamp.now():%Y-%m-%d}."]
        if risco:
            partes.append(AVISO_RISCO)
        if any(filtros.values()):
            partes.append(
                "Filtros escolhidos pelo usuário na interface: "
                f"ativo={filtros.get('ativo') or 'todos'}; "
                f"período={filtros.get('inicio') or '—'} a {filtros.get('fim') or '—'}. "
                "Considere o ativo do filtro como o ativo da pergunta.")
        return "\n".join(partes)

    def perguntar(self, pergunta: str, ativo: str | None = None,
                  inicio: str | None = None, fim: str | None = None) -> Resposta:
        """Uma pergunta. Se a chamada ao LLM falhar no meio, o historico volta
        ao estado anterior -- uma mensagem de ferramenta orfa invalidaria todas
        as perguntas seguintes da conversa."""
        tamanho_antes = len(self.historico)
        try:
            return self._perguntar(pergunta, ativo, inicio, fim)
        except Exception:
            del self.historico[tamanho_antes:]
            raise

    def _perguntar(self, pergunta: str, ativo: str | None,
                   inicio: str | None, fim: str | None) -> Resposta:
        t0 = time.time()
        filtros = {"ativo": R._normalizar_ativo(ativo), "inicio": inicio, "fim": fim}
        resp = Resposta(pergunta=pergunta, texto="", filtros_sessao=filtros, modelo=self.modelo)
        resp.alerta_seguranca = bool(detectar_risco(pergunta))
        self.historico.append({"role": "user", "content": pergunta})
        mensagens = self.historico  # alterado no lugar: a conversa acumula

        for rodada in range(MAX_RODADAS):
            r = self.cliente.chat.completions.create(
                model=self.modelo,
                messages=[{"role": "system",
                           "content": self._sistema(filtros, resp.alerta_seguranca)}] + mensagens,
                tools=tools_openai(), tool_choice="auto",
                temperature=TEMPERATURA, max_tokens=MAX_TOKENS,
                extra_headers=CABECALHOS,
            )
            resp.rodadas = rodada + 1
            if r.usage:
                resp.tokens_entrada += r.usage.prompt_tokens or 0
                resp.tokens_saida += r.usage.completion_tokens or 0
                custo = getattr(r.usage, "cost", None)
                if custo is None and getattr(r.usage, "model_extra", None):
                    custo = r.usage.model_extra.get("cost")
                resp.custo_usd += float(custo or 0)
            msg = r.choices[0].message

            if not msg.tool_calls:
                resp.texto = (msg.content or "").strip() or "[resposta vazia do modelo]"
                break

            mensagens.append({
                "role": "assistant", "content": msg.content,
                "tool_calls": [{"id": tc.id, "type": "function",
                                "function": {"name": tc.function.name,
                                             "arguments": tc.function.arguments}}
                               for tc in msg.tool_calls],
            })
            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                t1 = time.time()
                args, resultado = _executar(tc.function.name, args, filtros)
                resp.ferramentas.append(ChamadaFerramenta(
                    tc.function.name, args, resultado, round(time.time() - t1, 2)))
                if self.verboso:
                    print(f"   [ferramenta] {tc.function.name}({json.dumps(args, ensure_ascii=False)})")
                mensagens.append({"role": "tool", "tool_call_id": tc.id,
                                  "content": json.dumps(resultado, ensure_ascii=False, default=str)})
        else:
            resp.texto = ("[limite de rodadas atingido — o modelo continuou pedindo "
                          "ferramentas sem concluir]")

        mensagens.append({"role": "assistant", "content": resp.texto})
        resp.fontes = _extrair_fontes(resp.ferramentas)
        verif = verificar_citacoes(resp.texto, resp.fontes)
        for f in resp.fontes:
            f["citada"] = _doc_id(f["citacao"]) in verif["citados"]
        resp.fontes.sort(key=lambda f: not f["citada"])
        resp.citacoes_sem_suporte = verif["sem_suporte"]
        resp.custo_usd = round(resp.custo_usd, 6)
        resp.duracao_s = round(time.time() - t0, 1)
        return resp

    def limpar(self) -> None:
        self.historico.clear()


def formatar_terminal(r: Resposta) -> str:
    linhas = (["[ALERTA DE SEGURANÇA] pergunta com possível prática insegura — "
               "intervenções dependem do profissional responsável.", ""]
              if r.alerta_seguranca else [])
    linhas += [r.texto, "", "─" * 70, "Fontes (* = citada na resposta):"]
    for f in r.fontes or [{"citacao": "—", "titulo": "nenhuma ferramenta foi chamada"}]:
        marca = " (SIMULADO)" if f.get("simulado") else ""
        linhas.append(f" {'*' if f.get('citada') else ' '} {f['citacao']}  {f['titulo']}{marca}")
    if r.citacoes_sem_suporte:
        linhas.append(f"  ATENÇÃO: citações sem suporte nas ferramentas: {r.citacoes_sem_suporte}")
    linhas.append(f"[{len(r.ferramentas)} ferramenta(s) · {r.rodadas} rodada(s) · "
                  f"{r.tokens_entrada}+{r.tokens_saida} tokens · US$ {r.custo_usd:.4f} · "
                  f"{r.duracao_s} s]")
    return "\n".join(linhas)


# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Assistente de manutenção Forzy (RAG + function calling)")
    p.add_argument("--pergunta", help="Faz uma pergunta e sai")
    p.add_argument("--busca", help="Somente busca na documentação (sem LLM, sem chave)")
    p.add_argument("--ativo", choices=["MOTOR-01", "MOTOR-02"])
    p.add_argument("--inicio")
    p.add_argument("--fim")
    p.add_argument("--json", action="store_true", help="Saída completa em JSON")
    a = p.parse_args()

    if a.busca:
        r = buscar_documentacao(a.busca, a.ativo, a.inicio, a.fim)
        print(f"Contexto suficiente: {r['contexto_suficiente']} "
              f"(melhor similaridade {r['melhor_similaridade']})\n")
        for t in r["trechos"]:
            print(f"{t['citacao']}{'  [SIMULADO]' if t['simulado'] else ''}  sim={t['similaridade']}")
            print("   " + t["texto"][:300].replace("\n", " ") + "\n")
        return

    try:
        assistente = Assistente(verboso=True)
    except RuntimeError as e:
        print(f"\nERRO: {e}\n\nSem chave, use a busca documental: "
              "python agente/assistente_forzy.py --busca \"sua pergunta\"")
        sys.exit(1)

    if a.pergunta:
        r = assistente.perguntar(a.pergunta, a.ativo, a.inicio, a.fim)
        print(json.dumps(r.para_dict(), ensure_ascii=False, indent=1, default=str)
              if a.json else formatar_terminal(r))
        return

    print("=" * 70)
    print(f"Assistente de Manutenção Forzy | LLM: {assistente.modelo} (OpenRouter)")
    print(f"Filtros: ativo={a.ativo or 'todos'} período={a.inicio or '—'} a {a.fim or '—'}")
    print("Digite 'sair' para encerrar ou 'limpar' para nova conversa.")
    print("=" * 70)
    while True:
        try:
            q = input("\nVocê: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in {"sair", "exit", "quit"}:
            break
        if q.lower() == "limpar":
            assistente.limpar()
            print("(conversa reiniciada)")
            continue
        if q:
            try:
                print("\nAssistente:\n" + formatar_terminal(
                    assistente.perguntar(q, a.ativo, a.inicio, a.fim)))
            except Exception as e:
                print(f"\n[erro] {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
