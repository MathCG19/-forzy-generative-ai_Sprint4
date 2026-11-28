# BANCO.md — Documentação do Banco de Dados motor.db
## Projeto Forzy Promon | Sprint 2 | FIAP IA 2025

## Visão Geral

O banco `motor.db` (SQLite) simula o monitoramento de **20 motores WEG W22 3cv Monofásico IP55** com **1.500 leituras por motor** (1 por minuto, ~25 horas), totalizando **30.000 registros**.

## Schema

### Tabela `motores` (20 registros)
| Campo | Tipo | Descrição |
|-------|------|-----------|
| motor_id | INTEGER PK | Identificador único (1–20) |
| fabricante | TEXT | WEG, Siemens ou ABB |
| modelo | TEXT | W22, 1LE1 ou M2BAX |
| potencia_cv | REAL | Potência nominal: 3.0 cv |
| instalacao | TEXT | Data de instalação |

### Tabela `tipos_falha` (4 registros)
| Código | Nome | Padrão de Sensor |
|--------|------|-----------------|
| 0 | Normal | RPM 1720-1760, vib.<4 mm/s, temp.60-75°C, corr.14-16A |
| 1 | Desbalanceamento | Vibração >7 mm/s na freq. 1x rpm |
| 2 | Superaquecimento | Temperatura >90°C e corrente >17A |
| 3 | Falha Mecânica | Vibração >10 mm/s e rotação <1700 rpm |

### Tabela `leituras` (30.000 registros) — variável-alvo: `falha`
| Campo | Tipo | Descrição |
|-------|------|-----------|
| leitura_id | INTEGER PK | Chave primária |
| motor_id | INTEGER FK | Referência ao motor |
| timestamp | TEXT | Data-hora (YYYY-MM-DD HH:MM:SS) |
| rotacao_rpm | REAL | Velocidade angular em RPM |
| vibracao_mm_s | REAL | Vibração RMS em mm/s |
| temperatura_c | REAL | Temperatura da carcaça em °C |
| corrente_a | REAL | Corrente de linha em Ampères |
| **falha** | **INTEGER** | **Variável-alvo (0=Normal, 1=Desbalanc., 2=Superaq., 3=Falha Mec.)** |

## Distribuição das Classes
| Classe | Leituras | % |
|--------|----------|---|
| 0 — Normal | ~26.400 | ~88% |
| 1 — Desbalanceamento | ~1.200 | ~4% |
| 2 — Superaquecimento | ~1.200 | ~4% |
| 3 — Falha Mecânica | ~1.200 | ~4% |

## Rampa de Deterioração
Cada janela de falha tem:
- **10 leituras de rampa:** sensores se desviam gradualmente do normal
- **20 leituras de falha plena:** valores claramente fora dos limites

Cada motor tem 6 janelas de falha: 3 no treino (antes da leitura 1050) e 3 no teste (depois da leitura 1050).
