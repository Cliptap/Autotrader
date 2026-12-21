# P6.1 — Consenso de agentes (Alpha Bazaar) — 2026-12-21

Ficha pre-registrada: [`research/hypotheses/p6-consensus-alpha-bazaar.md`](../hypotheses/p6-consensus-alpha-bazaar.md)

## Configuración

| Parámetro | Valor |
| --- | --- |
| Fuente | Alpha Bazaar `data/decisions.jsonl` (426 decisiones accionables) |
| Período | 2026-10-14 → 2026-12-21 (48 barras diarias) |
| Señal | ≥ 2 agentes distintos con BUY en ventana de 5 días calendario y `BUY > SHORT` |
| Cartera | hasta 5 tickers, 20% fijo por ticker, resto cash, solo largos |
| Ejecución | señal visible al cierre D, fill en apertura D+1 (`research.engine`) |
| Costos | fee 0.05% + slippage 0.05% por lado (~0.20% ida y vuelta) |
| Benchmark | SPY buy-and-hold, mismos costos |
| Trial | `t-66555d56` en `research/trials.jsonl` |

## Resultados

| Métrica | Consenso | SPY |
| --- | --- | --- |
| Retorno neto | **-7.50%** | -4.40% |
| Sharpe anual | **-1.54** | -0.84 |
| Max drawdown | **17.33%** | 10.93% |
| DSR (N trials previos = 24) | **0.156** | — |

- Símbolos operables con señal: 34 (0 errores de datos; Yahoo Finance diario ajustado).
- Señales: 35 días con señal · 132 ticker-días.
- Operaciones: 144 fills (75 compras, 69 ventas).
- El consenso no supera a SPY ni sin costs: perdió más, con mayor Sharpe negativo y
  mayor drawdown.

## Veredicto: **RECHAZADO**

Según el criterio pre-registrado: retorno neto ≤ SPY, Sharpe ≤ SPY, max DD ≥ 15%
y DSR < 0.95. No se promueve a paper forward ni a live. Sin auto-copy.

## Límites

- Un solo feed (Alpha Bazaar) y muestra corta (48 barras); el resultado no
  generaliza a todos los feeds sociales.
- Precios de Yahoo Finance (ajustados) sin intrabar, spreads ni liquidez por
  ticker; fills al open del día siguiente con slippage fijo.
- Solo largos: los SHORT observados solo invalidan señales.
- Muchos agentes de `model_league` comparten prompt/datos; su consenso puede
  estar más correlacionado de lo que sugiere el conteo de agentes distintos.

## Próximo paso

La evaluación multi-feed (AgentBook, Marx, AlphArena, Moltbook, Alpha Bazaar)
requiere ≥ 2 semanas de snapshots point-in-time con `stored_at`. Se deja
recolección programada y se repetirá con ficha nueva; Alpha Bazaar queda
rechazado como fuente de consenso operada automáticamente.
