# Meta-label de funding extremo sobre TSMOM — 2026-12-22

Ficha pre-registrada: [`tsmom-funding-2026-12-22.md`](../hypotheses/tsmom-funding-2026-12-22.md)

## Configuración

| Parámetro | Valor |
| --- | --- |
| Base | TSMOM Donchian 20/40/80, vol target 0.10, ventana vol 30, max_weight 0.5 |
| Universo | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT (spot 1d) |
| Rango | 2020-09-22 → 2026-12-20 (2280 retornos) |
| Filtro | funding medio de eventos en `(D-24h, D]` > 0.0003 (0.03% por 8 h) |
| Acción | multiplicar por 0.5 el peso objetivo de ese símbolo |
| Costos | fee 0.10% + slippage 0.05% por lado; sin costo de funding (solo filtro) |
| Trial | `t-95ec081c` (`promote_paper`) |

## Resultados

| Estrategia | Retorno total | CAGR | Vol anual | Sharpe | Max DD | DSR familia (N=15) |
| --- | --- | --- | --- | --- | --- | --- |
| TSMOM 4-activos (baseline) | +51.26% | +6.85% | 6.62% | 1.03 | 7.73% | — |
| TSMOM + filtro funding | **+50.13%** | +6.72% | 5.94% | **1.12** | **5.46%** | **0.994** |

- 789 fills; DSR global del registro 0.228 (N=28 antes de registrar).
- Régimen bear: retorno medio diario -0.0025% · hit 4.3%.
- Régimen bull: retorno medio diario +0.0275% · hit 11.3%.
- DSR familia con varianza TSMOM 1d (4.35354e-05): N=13 0.995, N=14 0.995,
  N=15 0.994.

## Veredicto: **PASA A PAPER FORWARD CANDIDATO (`promote_paper`)**

Cumple los tres criterios pre-registrados: Sharpe 1.12 > 1.03 baseline, max DD
5.46% < 7.73%, DSR familia 0.994 ≥ 0.95. Reduce exposición en funding extremo
(crowded longs) y mejora riesgo-retorno sin cambiar la señal primaria. No se
tocó `trader.py` ni el forward P4.3 en curso; requiere implementación y ventana
paper forward propia antes de cualquier promoción.

## Límites

- Funding CSV llega hasta 2026-11-30: las últimas semanas del rango no tienen
  filtro.
- Umbral fijo pre-registrado; no se optimizó. Cualquier variante (umbral,
  ventana, costo de funding) requiere ficha y trial nuevos.
- El filtro usa funding de perpetuos como proxy de multitud para exposición
  spot; no modela el pago de funding.
- Sólo 4 activos y 6 años; el forward en paper y la reconciliación siguen siendo
  las compuertas de promoción.
