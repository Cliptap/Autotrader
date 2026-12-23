# Viabilidad VRP con DVOL (Deribit) — P10.3 — 2026-12-23

Ficha pre-registrada: [`deribit-vrp-2026-12-23.md`](../hypotheses/deribit-vrp-2026-12-23.md)
Trial: `t-209867e3` (`reject`, familia `deribit_vrp_crypto`)

## Configuración

| Parámetro | Valor |
| --- | --- |
| Proxy | short variance swap sintético 30d, vega-normalizado en puntos de vol |
| Datos | DVOL diario Deribit BTC/ETH 2021-03-24→2026-12-23 (2101 pts) + spot Binance 1d hasta 2026-12-20 |
| Strikes / RV | `K = DVOL_t` cierre · `RV = 100·sqrt((365/30)·Σ ln(C_i/C_{i-1})²)` |
| Payoff bruto | `(K² − RV²) / (2K)` puntos de vol (positivo = gana el corto) |
| Costo | −2.0 puntos de vol por ciclo (sensibilidad 0/1/2/4) |
| Ventanas | no-solapadas de 30 días calendario desde 2021-03-24 (69 por activo) |
| Cartera | 50/50 BTC+ETH por ventana (serie primaria) |
| DSR | 1 trial, familia nueva `deribit_vrp_crypto` (N=1, SR0=0) |

## Resultados

| Métrica | BTC | ETH | Cartera 50/50 |
| --- | ---: | ---: | ---: |
| Ventanas | 69 | 69 | 69 |
| Mean bruto (pts) | +6.88 | +2.20 | +4.54 |
| Mean neto (pts) | +4.88 | +0.20 | **+2.54** |
| Hit rate neto | 68.1% | 66.7% | 65.2% |
| Sharpe anualizado | 0.96 | 0.03 | **0.42** |
| Max DD acumulado (pts) | 74.5 | 193.4 | 115.0 |
| Peor ciclo (pts) | −74.5 | −122.3 | −76.7 |
| DSR (1 trial) | — | — | **0.820** |

Sensibilidad al costo (cartera 50/50): c=0 → mean +4.54 / Sharpe 0.76; c=1 →
+3.54 / 0.59; c=2 → +2.54 / 0.42; c=4 → +0.54 / 0.09.

## Veredicto: **RECHAZADO (`reject`)**

El proxy sintético no justifica pasar a la fase de colecta de opciones/diseño
de paper:

- Sharpe cartera **0.42 < 0.5** y DSR **0.820 < 0.95**.
- Aunque BTC pasa por separado (Sharpe 0.96; mean neto +4.88; hit 68.1%), ETH
  queda casi sin prima neta (mean +0.20; Sharpe 0.03) y con cola severa (peor
  ciclo −122.3 pts; max DD 193.4 pts). La ficha exigía mean>0 y hit≥55% en
  ambos activos y Sharpe/DSR de la cartera; no se cumplen.

## Hallazgos

1. **Existe prima bruta pero es sensible al costo y no homogénea**: bruto
   +4.54 pts por ciclo (hit 65.2%); con costo 2 pts cae a +2.54 y Sharpe 0.42.
   A 4 pts casi desaparece (+0.54 / Sharpe 0.09). El costo real de opciones no
   se conoce sin cadena histórica; la estimación de 2 pts es un supuesto.
2. **BTC vs ETH**: el premium aparente se concentra en BTC; ETH aporta casi
   nada y aporta la cola (peor ciclo −122 pts). En corto plazo no se puede
   concluir que ETH tenga el mismo edge; la diversificación 50/50 del proxy
   empeora el Sharpe (0.42 vs 0.96 de BTC).
3. **Riesgo de cola del short variance**: pérdidas de −75/−122 pts en ciclos
   individuales; el DD acumulado de la cartera es 115 pts. Sin modelo de
   capital/margen ni cadena de opciones con skew, esto no es una estrategia
   ejecutable; el propio proxy lo subestima (ignora skew/smile, saltos
   intradía, costos de delta-hedging y error de replicación).
4. **No se re-tunea** (no se cambia a BTC-only, tenor, strike ni costos
   después de ver el resultado). Una variante BTC-only o tenores 7/90d sería
   ficha nueva; el veredicto pre-registrado es reject y no se inicia colecta
   de snapshots ni diseño de paper de opciones.

## Límites

- DVOL es un índice de varianza implícita a 30d, no el precio de un variance
  swap ni de opciones; sin cadena histórica de opciones gratis no se puede
  backtestear una réplica con opciones reales.
- Proxy vega-normalizado; varianza realizada de cierres diarios de spot
  Binance; ventanas no-solapadas (~69 obs, baja potencia); costo fijo por
  ciclo; sin skew, margen ni financiación.
- Familia nueva `deribit_vrp_crypto` (n=1); bajo la política DSR por familia
  DSR = PSR de un trial, no corregido por la búsqueda histórica de otras
  familias.

## Datos e infra

- DVOL: `data/history/deribit/dvol_BTC.csv`, `dvol_ETH.csv` →
  `scripts/fetch_deribit_dvol.py` (API pública Deribit, 2101 pts c/u).
- Cálculo: `research/vrp.py`; CLI `scripts/research_vrp.py`; tests
  `tests/test_vrp.py` (8 tests). `docs/deribit.md` actualizado.
