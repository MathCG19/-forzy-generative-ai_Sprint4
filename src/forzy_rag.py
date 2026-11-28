"""
forzy_rag.py
============
Sprint 4 - Forzy Promon | Motor WEG W22 3cv | FIAP IA 2025

Camada de RAG (Retrieval-Augmented Generation) do assistente de manutencao.

Responsabilidades:
    1. Ler a base de conhecimento (``base_conhecimento/*.md``, com metadados em
       frontmatter YAML) e o historico de ordens de servico (CSV SIMULADO).
    2. Fatiar cada documento em trechos por secao, preservando titulo, secao,
       ativos, periodo e a marcacao de conteudo simulado.
    3. Gerar embeddings com um modelo multilingue local e gravar o indice
       vetorial em ChromaDB persistente (``rag_indice/``).
    4. Recuperar trechos por busca HIBRIDA -- densa (embeddings) + lexica
       (BM25) fundidas por Reciprocal Rank Fusion -- com filtro por ativo,
       periodo e tipo de documento, e sinalizar quando o contexto recuperado
       nao e suficiente para responder.

Por que hibrida
---------------
A base mistura linguagem natural ("o motor esta esquentando") com codigos que
o modelo denso representa mal: "6205-ZZ", "OS-2025-053", "M12", "IC411",
"frac_repetida". A busca lexica acerta esses codigos; a densa acerta parafrases
("mancal" para "rolamento"). A fusao por ranking (RRF) combina as duas sem
precisar calibrar escalas de score diferentes. A secao 5 da documentacao final
traz a comparacao medida entre os tres modos.

Uso
---
    python src/forzy_rag.py --indexar              # (re)constroi o indice
    python src/forzy_rag.py "como trocar rolamento" --ativo MOTOR-02

Autores (Grupo):
    Paulo Gabriel Pessoa da Silva      - RM 566446
    Matheus Cardoso Gomes              - RM 564898
    Caique Signorelli e Sousa Salerno  - RM 563621
    Lucas Fuliaro Gambini              - RM 564750
    William Stahl Sanches Furquim Garcia - RM 562800
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import time
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd
import yaml

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURACAO
# ─────────────────────────────────────────────────────────────────────────────

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DIR_BASE = os.path.join(RAIZ, "base_conhecimento")
CSV_ORDENS = os.path.join(RAIZ, "dados", "manutencao", "ordens_servico_SIMULADO.csv")
DIR_INDICE = os.path.join(RAIZ, "rag_indice")
MANIFESTO = os.path.join(DIR_INDICE, "manifesto.json")
COLECAO = "forzy_base_conhecimento"

#: Modelo de embedding. Escolhido por teste (ver testes/avaliar_rag.py e a
#: secao 5 da documentacao): o e5-small multilingue le ate 512 tokens por
#: trecho, contra 128 do paraphrase-MiniLM, e recupera melhor em portugues.
#: Pode ser trocado pela variavel de ambiente FORZY_EMBEDDING.
MODELO_EMBEDDING = os.getenv("FORZY_EMBEDDING", "intfloat/multilingual-e5-small")

#: Os modelos da familia E5 foram treinados com prefixos que distinguem a
#: pergunta do documento. Sem eles a qualidade da busca cai de forma sensivel.
PREFIXOS = {
    "intfloat/multilingual-e5-small": ("query: ", "passage: "),
    "intfloat/multilingual-e5-base": ("query: ", "passage: "),
}

#: Tamanho maximo de um trecho, em caracteres. Secoes maiores sao divididas
#: por paragrafo, com um paragrafo de sobreposicao entre trechos vizinhos.
TAMANHO_MAX_TRECHO = 1100

#: Constante do Reciprocal Rank Fusion. 60 e o valor do artigo original
#: (Cormack et al., 2009) e o padrao de mercado; o resultado e pouco sensivel.
RRF_K = 60

#: Quantos candidatos cada busca (densa e lexica) traz antes da fusao.
CANDIDATOS = 20

#: Similaridade de cosseno minima do MELHOR trecho denso para considerar que a
#: base tem informacao sobre a pergunta. Calibrado em testes/avaliar_rag.py,
#: com 32 perguntas dentro e 8 fora do escopo: 0,838 maximiza a acuracia
#: balanceada (0,969). A margem e estreita -- o E5 comprime as similaridades
#: numa faixa de 0,77 a 0,90 --, por isso o sinal e SUAVE: os trechos seguem
#: para o LLM marcados como insuficientes, e ele decide se algum responde.
#: Valor especifico do modelo e5-small; trocar o modelo exige recalibrar.
LIMIAR_SUFICIENCIA = float(os.getenv("FORZY_LIMIAR_RAG", "0.838"))

ATIVOS_VALIDOS = ("MOTOR-01", "MOTOR-02")

STOPWORDS = set("""
a o as os um uma uns umas de do da dos das no na nos nas em por para pra com sem
e ou que se ao aos à às é ser foi são está esta estão era como mais menos muito
qual quais quando onde porque por que isso isto esse essa este eu voce você meu
minha seu sua ele ela eles elas ja já nao não sim tem ter há ha pelo pela pelos
pelas sobre entre ate até depois antes tambem também so só mesmo cada
""".split())


# ─────────────────────────────────────────────────────────────────────────────
# ESTRUTURAS
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class Trecho:
    """Unidade de recuperacao: um pedaco de documento com seus metadados."""

    id: str
    doc_id: str
    titulo: str
    secao: str
    tipo: str
    ativos: list[str]
    data_ini: int          # AAAAMMDD; 0 quando o documento nao e datado
    data_fim: int
    simulado: bool
    fonte: str             # arquivo de origem, relativo a raiz do projeto
    texto: str
    meta: dict = field(default_factory=dict)

    @property
    def citacao(self) -> str:
        if self.tipo == "registro_manutencao":
            return f"[{self.doc_id}]"
        return f"[{self.doc_id} §{self.secao}]"

    def texto_indexado(self) -> str:
        """Texto que vai para o embedding: contexto do documento + trecho."""
        return f"{self.titulo}. {self.secao}.\n{self.texto}"


# ─────────────────────────────────────────────────────────────────────────────
# LEITURA E FATIAMENTO
# ─────────────────────────────────────────────────────────────────────────────

def _data_ord(valor) -> int:
    if valor in (None, "", float("nan")) or (isinstance(valor, float) and math.isnan(valor)):
        return 0
    return int(pd.Timestamp(str(valor)).strftime("%Y%m%d"))


def _ler_markdown(caminho: str) -> tuple[dict, str]:
    with open(caminho, encoding="utf-8") as f:
        bruto = f.read()
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", bruto, flags=re.S)
    if not m:
        raise ValueError(f"{caminho}: frontmatter YAML ausente")
    return yaml.safe_load(m.group(1)), m.group(2)


def _dividir_secao(texto: str) -> list[str]:
    """Divide uma secao longa em pedacos <= TAMANHO_MAX_TRECHO.

    A unidade de corte e o paragrafo (bloco separado por linha em branco), o
    que mantem tabelas e listas inteiras. Entre dois pedacos consecutivos
    repete-se o ultimo paragrafo, para nao perder o contexto da fronteira.
    """
    paragrafos = [p.strip() for p in re.split(r"\n\s*\n", texto) if p.strip()]
    pedacos, atual = [], []
    for p in paragrafos:
        if atual and len("\n\n".join(atual + [p])) > TAMANHO_MAX_TRECHO:
            pedacos.append("\n\n".join(atual))
            atual = [atual[-1]] if len(atual[-1]) < TAMANHO_MAX_TRECHO / 2 else []
        atual.append(p)
    if atual:
        pedacos.append("\n\n".join(atual))
    return pedacos


def fatiar_documento(caminho: str) -> list[Trecho]:
    meta, corpo = _ler_markdown(caminho)
    ativos = [str(a).upper() for a in meta.get("ativos", ["GERAL"])]
    fonte = os.path.relpath(caminho, RAIZ).replace("\\", "/")

    # Cada "## Secao" vira uma unidade; o "# Titulo" e descartado do corpo
    # porque ja entra pelo metadado ``titulo``.
    partes = re.split(r"^##\s+(.+)$", corpo, flags=re.M)
    secoes = []
    intro = re.sub(r"^#\s+.+$", "", partes[0], flags=re.M).strip()
    if intro:
        secoes.append(("Introdução", intro))
    for i in range(1, len(partes), 2):
        secoes.append((partes[i].strip(), partes[i + 1].strip()))

    trechos = []
    for secao, texto in secoes:
        for j, pedaco in enumerate(_dividir_secao(texto)):
            sufixo = f"-{j + 1}" if j else ""
            slug = re.sub(r"[^a-z0-9]+", "-", _normalizar(secao))[:40].strip("-")
            trechos.append(Trecho(
                id=f"{meta['id']}::{slug}{sufixo}",
                doc_id=meta["id"],
                titulo=meta["titulo"],
                secao=secao,
                tipo=meta.get("tipo", "documento"),
                ativos=ativos,
                data_ini=_data_ord(meta.get("data_inicio")),
                data_fim=_data_ord(meta.get("data_fim") or meta.get("data_inicio")),
                simulado=bool(meta.get("simulado", False)),
                fonte=fonte,
                texto=pedaco,
                meta={"origem": meta.get("origem", "")},
            ))
    return trechos


def trechos_ordens_servico(caminho: str = CSV_ORDENS) -> list[Trecho]:
    """Cada ordem de servico vira um trecho datado e associado ao seu ativo.

    O arquivo e SIMULADO: a Forzy nao forneceu historico de manutencao. A
    marcacao ``simulado=True`` acompanha o trecho ate a resposta ao usuario.
    """
    if not os.path.exists(caminho):
        return []
    df = pd.read_csv(caminho, dtype=str).fillna("")
    fonte = os.path.relpath(caminho, RAIZ).replace("\\", "/")
    trechos = []
    for r in df.itertuples(index=False):
        texto = (
            f"Ordem de serviço {r.os_id} (REGISTRO SIMULADO) — ativo {r.ativo}. "
            f"Tipo: {r.tipo}. Sistema: {r.sistema}. Aberta em {r.data_abertura}"
            f"{', concluída em ' + r.data_conclusao if r.data_conclusao else ', ainda em aberto'}. "
            f"Status: {r.status}.\n"
            f"Sintoma: {r.sintoma}\nDiagnóstico: {r.diagnostico}\n"
            f"Ação executada: {r.acao_executada}\nPeças: {r.pecas}. "
            f"Horas de parada: {r.horas_parada}. Executante: {r.executante}."
        )
        trechos.append(Trecho(
            id=f"{r.os_id}",
            doc_id=r.os_id,
            titulo=f"Ordem de serviço {r.os_id} — {r.ativo} — {r.tipo.lower()}",
            secao=r.sistema,
            tipo="registro_manutencao",
            ativos=[r.ativo],
            data_ini=_data_ord(r.data_abertura),
            data_fim=_data_ord(r.data_conclusao or r.data_abertura),
            simulado=r.simulado.strip().lower() in ("sim", "true", "1"),
            fonte=fonte,
            texto=texto,
        ))
    return trechos


def carregar_trechos() -> list[Trecho]:
    trechos = []
    for nome in sorted(os.listdir(DIR_BASE)):
        if nome.endswith(".md") and not nome.startswith("_"):
            trechos.extend(fatiar_documento(os.path.join(DIR_BASE, nome)))
    trechos.extend(trechos_ordens_servico())
    return trechos


def _hash_fontes() -> str:
    """Impressao digital da base: se mudar, o indice esta desatualizado."""
    h = hashlib.sha256()
    arquivos = [os.path.join(DIR_BASE, n) for n in sorted(os.listdir(DIR_BASE))
                if n.endswith(".md") and not n.startswith("_")] + [CSV_ORDENS]
    for a in arquivos:
        if os.path.exists(a):
            with open(a, "rb") as f:
                h.update(f.read())
    h.update(MODELO_EMBEDDING.encode())
    h.update(str(TAMANHO_MAX_TRECHO).encode())
    return h.hexdigest()[:16]


# ─────────────────────────────────────────────────────────────────────────────
# EMBEDDINGS
# ─────────────────────────────────────────────────────────────────────────────

_MODELOS: dict = {}


def modelo_embedding(nome: str | None = None):
    nome = nome or MODELO_EMBEDDING
    if nome not in _MODELOS:
        os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
        from sentence_transformers import SentenceTransformer

        m = SentenceTransformer(nome)
        # O paraphrase-MiniLM vem configurado com 128 tokens; trechos maiores
        # seriam truncados em silencio. 256 cobre os trechos desta base.
        m.max_seq_length = max(m.max_seq_length, 256)
        _MODELOS[nome] = m
    return _MODELOS[nome]


def embutir(textos: list[str], tipo: str, nome: str | None = None) -> np.ndarray:
    """Embeddings normalizados (norma 1), prontos para similaridade de cosseno."""
    nome = nome or MODELO_EMBEDDING
    pq, pd_ = PREFIXOS.get(nome, ("", ""))
    prefixo = pq if tipo == "consulta" else pd_
    return modelo_embedding(nome).encode(
        [prefixo + t for t in textos], normalize_embeddings=True,
        batch_size=32, show_progress_bar=False,
    )


# ─────────────────────────────────────────────────────────────────────────────
# BUSCA LEXICA (BM25)
# ─────────────────────────────────────────────────────────────────────────────

def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sem_acento if not unicodedata.combining(c)).lower()


def tokenizar(texto: str) -> list[str]:
    """Tokenizacao para o BM25: sem acento, sem stopword, radical de 6 letras.

    O truncamento em 6 caracteres e um "stemmer" grosseiro, mas eficaz em
    portugues: "rolamento"/"rolamentos" -> "rolame"; "vibração"/"vibrações"
    -> "vibrac". Codigos com digitos ("6205", "os-2025-053") sao mantidos
    inteiros, porque e justamente neles que a busca lexica faz diferenca.
    """
    tokens = []
    for t in re.findall(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", _normalizar(texto)):
        if t in _STOP_NORM or len(t) < 2:
            continue
        tokens.append(t if any(c.isdigit() for c in t) else t[:6])
    return tokens


_STOP_NORM = {_normalizar(s) for s in STOPWORDS}


class BM25:
    def __init__(self, documentos: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = [Counter(d) for d in documentos]
        self.tam = np.array([len(d) for d in documentos], dtype=float)
        self.media = float(self.tam.mean()) if len(self.tam) else 0.0
        n = len(documentos)
        df = Counter(t for d in documentos for t in set(d))
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def pontuar(self, consulta: list[str]) -> np.ndarray:
        s = np.zeros(len(self.docs))
        for i, d in enumerate(self.docs):
            for t in consulta:
                if t in d:
                    tf = d[t]
                    s[i] += self.idf[t] * tf * (self.k1 + 1) / (
                        tf + self.k1 * (1 - self.b + self.b * self.tam[i] / self.media))
        return s


# ─────────────────────────────────────────────────────────────────────────────
# INDEXACAO
# ─────────────────────────────────────────────────────────────────────────────

def _cliente_chroma():
    import chromadb
    from chromadb.config import Settings

    return chromadb.PersistentClient(
        path=DIR_INDICE, settings=Settings(anonymized_telemetry=False))


def _metadados_chroma(t: Trecho) -> dict:
    """Chroma so aceita escalares em metadado; listas viram flags booleanas."""
    return {
        "doc_id": t.doc_id, "titulo": t.titulo, "secao": t.secao, "tipo": t.tipo,
        "motor_01": "MOTOR-01" in t.ativos, "motor_02": "MOTOR-02" in t.ativos,
        "geral": "GERAL" in t.ativos,
        "datado": t.data_ini > 0, "data_ini": t.data_ini, "data_fim": t.data_fim,
        "simulado": t.simulado, "fonte": t.fonte,
    }


def construir_indice(verboso: bool = True) -> dict:
    """Le a base, gera embeddings e grava o indice ChromaDB + manifesto."""
    t0 = time.time()
    trechos = carregar_trechos()
    os.makedirs(DIR_INDICE, exist_ok=True)

    vetores = embutir([t.texto_indexado() for t in trechos], "documento")

    cliente = _cliente_chroma()
    try:
        cliente.delete_collection(COLECAO)
    except Exception:
        pass
    col = cliente.create_collection(COLECAO, metadata={"hnsw:space": "cosine"})
    col.add(
        ids=[t.id for t in trechos],
        embeddings=vetores.tolist(),
        documents=[t.texto for t in trechos],
        metadatas=[_metadados_chroma(t) for t in trechos],
    )

    info = {
        "modelo_embedding": MODELO_EMBEDDING,
        "dimensao": int(vetores.shape[1]),
        "n_trechos": len(trechos),
        "n_documentos": len({t.doc_id for t in trechos}),
        "hash_fontes": _hash_fontes(),
        "construido_em": pd.Timestamp.now().isoformat(timespec="seconds"),
        "tamanho_max_trecho": TAMANHO_MAX_TRECHO,
        "trechos": [asdict(t) for t in trechos],
    }
    with open(MANIFESTO, "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=1)

    if verboso:
        tipos = Counter(t.tipo for t in trechos)
        print(f"Indice construido em {time.time() - t0:.1f} s")
        print(f"  modelo ......... {MODELO_EMBEDDING} (dim {vetores.shape[1]})")
        print(f"  documentos ..... {info['n_documentos']}")
        print(f"  trechos ........ {len(trechos)}  {dict(tipos)}")
        print(f"  destino ........ {os.path.relpath(DIR_INDICE, RAIZ)}/")
    return {k: v for k, v in info.items() if k != "trechos"}


# ─────────────────────────────────────────────────────────────────────────────
# RECUPERACAO
# ─────────────────────────────────────────────────────────────────────────────

def _normalizar_ativo(ativo: str | None) -> str | None:
    if not ativo:
        return None
    a = str(ativo).upper().replace(" ", "").replace("_", "-")
    m = re.search(r"(\d+)", a)
    if m and "MOTOR" in a:
        a = f"MOTOR-{int(m.group(1)):02d}"
    return a if a in ATIVOS_VALIDOS else None


def _filtro_python(t: dict, ativo, ini, fim, tipos, incluir_nao_datados) -> bool:
    if ativo and not (ativo in t["ativos"] or "GERAL" in t["ativos"]):
        return False
    if tipos and t["tipo"] not in tipos:
        return False
    if ini or fim:
        if t["data_ini"] == 0:
            return incluir_nao_datados
        if fim and t["data_ini"] > fim:
            return False
        if ini and t["data_fim"] < ini:
            return False
    return True


def _filtro_chroma(ativo, ini, fim, tipos, incluir_nao_datados) -> dict | None:
    """Traduz os filtros para a sintaxe ``where`` do ChromaDB."""
    clausulas = []
    if ativo:
        chave = "motor_01" if ativo == "MOTOR-01" else "motor_02"
        clausulas.append({"$or": [{chave: True}, {"geral": True}]})
    if tipos:
        clausulas.append({"tipo": {"$in": list(tipos)}})
    if ini or fim:
        periodo = [{"datado": True}]
        if fim:
            periodo.append({"data_ini": {"$lte": fim}})
        if ini:
            periodo.append({"data_fim": {"$gte": ini}})
        cond = {"$and": periodo}
        clausulas.append({"$or": [cond, {"datado": False}]} if incluir_nao_datados else cond)
    if not clausulas:
        return None
    return clausulas[0] if len(clausulas) == 1 else {"$and": clausulas}


class Recuperador:
    """Busca hibrida sobre o indice persistido por :func:`construir_indice`."""

    def __init__(self):
        if not os.path.exists(MANIFESTO):
            print("Indice RAG nao encontrado; construindo agora (uma vez)...")
            construir_indice()
        with open(MANIFESTO, encoding="utf-8") as f:
            info = json.load(f)
        if info["hash_fontes"] != _hash_fontes():
            print("Base de conhecimento mudou desde a ultima indexacao; reindexando...")
            construir_indice()
            with open(MANIFESTO, encoding="utf-8") as f:
                info = json.load(f)
        self.info = {k: v for k, v in info.items() if k != "trechos"}
        self.trechos = info["trechos"]
        self.por_id = {t["id"]: t for t in self.trechos}
        self.bm25 = BM25([tokenizar(f"{t['titulo']} {t['secao']} {t['texto']}")
                          for t in self.trechos])
        self.colecao = _cliente_chroma().get_collection(COLECAO)

    # -- buscas individuais -------------------------------------------------

    def _densa(self, consulta: str, where: dict | None, n: int) -> list[tuple[str, float]]:
        vetor = embutir([consulta], "consulta")[0]
        total = self.colecao.count()
        r = self.colecao.query(query_embeddings=[vetor.tolist()],
                               n_results=min(n, total), where=where)
        # Distancia de cosseno -> similaridade.
        return [(i, 1.0 - d) for i, d in zip(r["ids"][0], r["distances"][0])]

    def _lexica(self, consulta: str, permitidos: set[str], n: int) -> list[tuple[str, float]]:
        s = self.bm25.pontuar(tokenizar(consulta))
        ordem = np.argsort(-s)
        saida = []
        for i in ordem:
            if s[i] <= 0:
                break
            tid = self.trechos[i]["id"]
            if tid in permitidos:
                saida.append((tid, float(s[i])))
            if len(saida) >= n:
                break
        return saida

    # -- interface publica --------------------------------------------------

    def buscar(self, consulta: str, ativo: str | None = None,
               inicio: str | None = None, fim: str | None = None,
               tipos: list[str] | None = None, k: int = 5,
               modo: str = "hibrido", incluir_nao_datados: bool | None = None) -> dict:
        """Recupera os ``k`` trechos mais relevantes para ``consulta``.

        Filtros:
            ativo   -> MOTOR-01 ou MOTOR-02. Documentos gerais (GERAL) entram
                       sempre; documentos de outro ativo sao excluidos.
            inicio, fim -> periodo (ISO-8601). Mantem trechos datados que se
                       sobrepoem ao periodo (ordens de servico e relatorios
                       operacionais). Trechos sem data (manuais,
                       procedimentos) ficam de fora, salvo
                       ``incluir_nao_datados=True``.
            tipos   -> restringe o tipo de documento.

        Por que o periodo exclui os nao datados por padrao: na primeira versao
        eles entravam junto, e numa pergunta como "teve problema de
        comunicacao em abril?" os procedimentos de instrumentacao superavam a
        propria ordem de servico de abril no ranking. Quem informa periodo
        quer registros daquele periodo; procedimentos se buscam sem periodo.
        """
        ativo_n = _normalizar_ativo(ativo)
        ini = _data_ord(inicio) if inicio else 0
        fi = _data_ord(fim) if fim else 0
        if incluir_nao_datados is None:
            incluir_nao_datados = not (ini or fi)
        filtros = {"ativo": ativo_n, "inicio": inicio, "fim": fim, "tipos": tipos}
        if ativo and not ativo_n:
            filtros["aviso"] = f"Ativo '{ativo}' desconhecido; filtro de ativo ignorado."

        permitidos = {t["id"] for t in self.trechos
                      if _filtro_python(t, ativo_n, ini, fi, tipos, incluir_nao_datados)}
        if not permitidos:
            return {"consulta": consulta, "filtros": filtros, "trechos": [],
                    "contexto_suficiente": False, "melhor_similaridade": None,
                    "motivo": "Nenhum documento atende aos filtros informados."}

        where = _filtro_chroma(ativo_n, ini, fi, tipos, incluir_nao_datados)
        densa = self._densa(consulta, where, CANDIDATOS) if modo in ("hibrido", "denso") else []
        lexica = self._lexica(consulta, permitidos, CANDIDATOS) if modo in ("hibrido", "lexico") else []

        sim_densa = dict(densa)
        pont_lex = dict(lexica)
        fusao: dict[str, float] = {}
        for lista in (densa, lexica):
            for pos, (tid, _) in enumerate(lista):
                fusao[tid] = fusao.get(tid, 0.0) + 1.0 / (RRF_K + pos + 1)

        ordem = sorted(fusao, key=lambda t: -fusao[t])[:k]

        # A suficiencia e decidida pela similaridade densa do melhor trecho:
        # ela e comparavel entre perguntas, ao contrario do BM25, cuja escala
        # depende do numero de termos da consulta.
        melhor = max(sim_densa.values()) if sim_densa else None
        if melhor is None:
            # Busca so lexica (modo de avaliacao): usa o BM25 como proxy.
            suficiente = bool(lexica) and lexica[0][1] > 3.0
        else:
            suficiente = melhor >= LIMIAR_SUFICIENCIA

        trechos = []
        for tid in ordem:
            t = self.por_id[tid]
            trechos.append({
                "citacao": Trecho(**t).citacao,
                "doc_id": t["doc_id"], "titulo": t["titulo"], "secao": t["secao"],
                "tipo": t["tipo"], "ativos": t["ativos"],
                "periodo": None if not t["data_ini"] else
                [_fmt(t["data_ini"]), _fmt(t["data_fim"])],
                "simulado": t["simulado"], "fonte": t["fonte"],
                "similaridade": None if tid not in sim_densa else round(sim_densa[tid], 3),
                "bm25": None if tid not in pont_lex else round(pont_lex[tid], 2),
                "rrf": round(fusao[tid], 4),
                "texto": t["texto"],
            })
        return {
            "consulta": consulta, "filtros": filtros, "modo": modo,
            "contexto_suficiente": suficiente,
            "melhor_similaridade": None if melhor is None else round(melhor, 3),
            "limiar_suficiencia": LIMIAR_SUFICIENCIA,
            "trechos": trechos,
        }


    def trecho_do_documento(self, doc_id: str, consulta: str) -> dict | None:
        """Trecho de ``doc_id`` mais proximo da consulta (busca densa restrita).

        Usado para resolver referencias cruzadas: quando um trecho recuperado
        menciona outro documento ("seguir o bloqueio descrito em DOC-SEG-01"),
        o LLM tende a citar esse documento sem te-lo recuperado. Trazer o trecho
        mais relevante dele torna a citacao verificavel.
        """
        if not any(t["doc_id"] == doc_id for t in self.trechos):
            return None
        vetor = embutir([consulta], "consulta")[0]
        r = self.colecao.query(query_embeddings=[vetor.tolist()], n_results=1,
                               where={"doc_id": doc_id})
        if not r["ids"][0]:
            return None
        t = self.por_id[r["ids"][0][0]]
        return {
            "citacao": Trecho(**t).citacao, "doc_id": t["doc_id"], "titulo": t["titulo"],
            "secao": t["secao"], "tipo": t["tipo"], "ativos": t["ativos"],
            "periodo": None if not t["data_ini"] else [_fmt(t["data_ini"]), _fmt(t["data_fim"])],
            "simulado": t["simulado"], "fonte": t["fonte"],
            "similaridade": round(1.0 - r["distances"][0][0], 3), "texto": t["texto"],
        }


_REF_CRUZADA = re.compile(r"\bDOC-[A-Z]{3}-\d{2}\b")


def referencias_cruzadas(resultado: dict, maximo: int = 2) -> list[dict]:
    """Documentos citados DENTRO dos trechos recuperados e ausentes do resultado."""
    presentes = {t["doc_id"] for t in resultado.get("trechos", [])}
    citados = []
    for t in resultado.get("trechos", []):
        for ref in _REF_CRUZADA.findall(t["texto"]):
            if ref not in presentes and ref not in citados:
                citados.append(ref)
    saida = []
    for ref in citados[:maximo]:
        trecho = recuperador().trecho_do_documento(ref, resultado["consulta"])
        if trecho:
            trecho["motivo"] = "documento mencionado em um dos trechos recuperados"
            saida.append(trecho)
    return saida


def _fmt(d: int) -> str:
    s = str(d)
    return f"{s[:4]}-{s[4:6]}-{s[6:]}"


_RECUPERADOR: Recuperador | None = None


def recuperador() -> Recuperador:
    global _RECUPERADOR
    if _RECUPERADOR is None:
        _RECUPERADOR = Recuperador()
    return _RECUPERADOR


# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    p = argparse.ArgumentParser(description="Indexa e consulta a base de conhecimento Forzy.")
    p.add_argument("consulta", nargs="?", help="Pergunta a buscar")
    p.add_argument("--indexar", action="store_true", help="(Re)constroi o indice")
    p.add_argument("--ativo")
    p.add_argument("--inicio")
    p.add_argument("--fim")
    p.add_argument("-k", type=int, default=5)
    p.add_argument("--modo", default="hibrido", choices=["hibrido", "denso", "lexico"])
    a = p.parse_args()

    if a.indexar:
        construir_indice()
    if a.consulta:
        r = recuperador().buscar(a.consulta, a.ativo, a.inicio, a.fim, k=a.k, modo=a.modo)
        print(f"\nConsulta: {r['consulta']}  | filtros: {r['filtros']}")
        print(f"Contexto suficiente: {r['contexto_suficiente']} "
              f"(melhor similaridade {r['melhor_similaridade']}, limiar {r.get('limiar_suficiencia')})\n")
        for i, t in enumerate(r["trechos"], 1):
            marca = "  [SIMULADO]" if t["simulado"] else ""
            print(f"{i}. {t['citacao']}{marca}  sim={t['similaridade']} bm25={t['bm25']}")
            print("   " + t["texto"][:220].replace("\n", " ") + "...\n")
    if not a.indexar and not a.consulta:
        p.print_help()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
