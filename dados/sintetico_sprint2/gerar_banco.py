"""
gerar_banco.py
==============
Gera o banco de dados sintético motor.db para a Sprint 2 do projeto Forzy Promon.
Motor: WEG W22 3cv Monofásico IP55

Distribuição das classes (conforme enunciado):
  ~87,6% Normal  |  ~4,1% Desbalanceamento  |  ~4,1% Superaquecimento  |  ~4,1% Falha Mecânica

Executar: python dados/gerar_banco.py
"""

import sqlite3, os, numpy as np
from datetime import datetime, timedelta

np.random.seed(42)

N_MOTORES  = 20
N_LEITURAS = 1500
INICIO     = datetime(2024, 1, 1)

# Fabricantes e modelos (distribuídos entre os 20 motores)
FABRICANTES = {
    **{i: ("WEG",     "W22")   for i in range(1,  9)},
    **{i: ("Siemens", "1LE1")  for i in range(9, 15)},
    **{i: ("ABB",     "M2BAX") for i in range(15, 21)},
}

# Parâmetros nominais (média, desvio padrão) — operação normal WEG W22
NORMAL = {
    "rotacao_rpm":   (1740, 10),
    "vibracao_mm_s": (2.5,  0.3),
    "temperatura_c": (68,   2.5),
    "corrente_a":    (15.2, 0.4),
}

# Parâmetros nas falhas plenas
FALHA = {
    1: {"rotacao_rpm":(1735,8),  "vibracao_mm_s":(9.5,1.2),  "temperatura_c":(72,2.0),  "corrente_a":(16.2,0.5)},
    2: {"rotacao_rpm":(1720,12), "vibracao_mm_s":(3.2,0.4),  "temperatura_c":(96,3.5),  "corrente_a":(18.5,0.7)},
    3: {"rotacao_rpm":(1680,20), "vibracao_mm_s":(13.0,1.8), "temperatura_c":(85,4.0),  "corrente_a":(17.8,0.9)},
}

# Cada motor tem 6 janelas de falha (3 no treino + 3 no teste)
# Rampa de 10 leituras + falha plena de 20 leituras = 30 por janela
# 6 × 30 = 180 leituras de falha / 1500 = 12% — conforme enunciado
RAMPAS   = 10
DURACAO  = 20
POSICOES = [80, 310, 580, 1085, 1200, 1330]  # treino: 80,310,580 | teste: 1085,1200,1330
TIPOS    = [1,  2,   3,   1,    2,    3]

def gerar_serie(motor_id):
    estado = np.zeros(N_LEITURAS, dtype=int)
    prog   = np.zeros(N_LEITURAS)

    for tipo, pos_base in zip(TIPOS, POSICOES):
        pos = max(0, pos_base + np.random.randint(-8, 8))
        ir  = pos
        if_ = ir + RAMPAS
        ef  = if_ + DURACAO
        if ef >= N_LEITURAS: continue
        for t in range(ir, if_):
            estado[t] = tipo
            prog[t]   = (t - ir) / RAMPAS
        for t in range(if_, ef):
            estado[t] = tipo
            prog[t]   = 1.0

    inicio = INICIO + timedelta(days=(motor_id - 1) * 2)
    rows = []
    for i in range(N_LEITURAS):
        ts   = inicio + timedelta(minutes=i)
        tipo = int(estado[i])
        p    = float(prog[i])

        if tipo == 0:
            par = NORMAL
        else:
            par = {
                k: (NORMAL[k][0] + (FALHA[tipo][k][0] - NORMAL[k][0]) * p,
                    NORMAL[k][1] + (FALHA[tipo][k][1] - NORMAL[k][1]) * p)
                for k in NORMAL
            }

        def v(k, mn):
            return round(max(mn, np.random.normal(*par[k])), 3)

        rows.append((
            motor_id,
            ts.strftime("%Y-%m-%d %H:%M:%S"),
            v("rotacao_rpm",   1400),
            v("vibracao_mm_s", 0.1),
            v("temperatura_c", 20),
            v("corrente_a",    0.5),
            tipo
        ))
    return rows

def criar_banco(path):
    os.makedirs(os.path.dirname(path) if os.path.dirname(path) else ".", exist_ok=True)
    if os.path.exists(path): os.remove(path)

    conn = sqlite3.connect(path)
    cur  = conn.cursor()

    cur.execute("""CREATE TABLE motores (
        motor_id INTEGER PRIMARY KEY, fabricante TEXT NOT NULL,
        modelo TEXT NOT NULL, potencia_cv REAL NOT NULL, instalacao TEXT NOT NULL)""")

    base = datetime(2021, 6, 1)
    for mid in range(1, N_MOTORES + 1):
        fab, mod = FABRICANTES[mid]
        inst = (base + timedelta(days=(mid-1)*30)).strftime("%Y-%m-%d")
        cur.execute("INSERT INTO motores VALUES (?,?,?,?,?)", (mid, fab, mod, 3.0, inst))

    cur.execute("""CREATE TABLE tipos_falha (
        codigo INTEGER PRIMARY KEY, nome TEXT NOT NULL, descricao TEXT NOT NULL)""")
    cur.executemany("INSERT INTO tipos_falha VALUES (?,?,?)", [
        (0, "Normal",           "Operacao nominal: rot.~1740 rpm, vib.<4 mm/s, temp.60-75C, corr.14-16A."),
        (1, "Desbalanceamento", "Vibracao >7 mm/s na freq.1x rpm; corrente levemente elevada; temperatura normal."),
        (2, "Superaquecimento", "Temperatura >90C; corrente >17A; rotacao levemente reduzida."),
        (3, "Falha Mecanica",   "Vibracao >10 mm/s; rotacao <1700 rpm; temperatura e corrente acima do normal."),
    ])

    cur.execute("""CREATE TABLE leituras (
        leitura_id    INTEGER PRIMARY KEY AUTOINCREMENT,
        motor_id      INTEGER NOT NULL REFERENCES motores(motor_id),
        timestamp     TEXT    NOT NULL,
        rotacao_rpm   REAL    NOT NULL,
        vibracao_mm_s REAL    NOT NULL,
        temperatura_c REAL    NOT NULL,
        corrente_a    REAL    NOT NULL,
        falha         INTEGER NOT NULL REFERENCES tipos_falha(codigo))""")

    print("Gerando leituras...")
    for mid in range(1, N_MOTORES + 1):
        rows = gerar_serie(mid)
        cur.executemany(
            "INSERT INTO leituras (motor_id,timestamp,rotacao_rpm,vibracao_mm_s,temperatura_c,corrente_a,falha) VALUES (?,?,?,?,?,?,?)",
            rows)
        print(f"  Motor {mid:02d}: {len(rows)} leituras inseridas")

    conn.commit()

    cur.execute("SELECT falha, COUNT(*) FROM leituras GROUP BY falha ORDER BY falha")
    dist  = cur.fetchall()
    total = sum(c for _, c in dist)
    nomes = {0:"Normal", 1:"Desbalanceamento", 2:"Superaquecimento", 3:"Falha Mecanica"}
    print(f"\nTotal: {total} leituras")
    for cod, cnt in dist:
        print(f"  Classe {cod} ({nomes[cod]}): {cnt} ({100*cnt/total:.1f}%)")

    conn.close()
    print(f"\nBanco salvo em: {path}")

if __name__ == "__main__":
    criar_banco(os.path.join(os.path.dirname(__file__), "motor.db"))
