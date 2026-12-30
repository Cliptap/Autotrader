# Timing contrarian con funding extremo — P10.13 — 2026-12-30

Ficha pre-registrada: [`funding-timing-crypto-2026-12-30.md`](../hypotheses/funding-timing-crypto-2026-12-30.md)
Trial: `t-10dc7de0` (`reject`, familia nueva `funding_timing_crypto_1d`)

## Configuración

| Elemento | Valor |
| --- | --- |
| Señal | funding diario = suma de tasas 8h del día UTC; `F_t` = media de los últimos 3 días; long si `F_t <= 0.0` |
| Universo / rango | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT spot 1d; 2020-09-22 → 2026-12-20 |
| Tamaño | `min(0.10 / vol_anual_30d, 0.50)` por activo; max_total 1.0 |
| Costos / ejecución | fee 0.10% + slippage 0.05%; next-open; umbral 2%; long-only spot; sin stops |
| Datos de funding | 2020-08-01 → 2026-11-30; después falta y el símbolo queda sin señal |
| Benchmark | BTC buy-and-hold con mismos costos y rango |

## Resultados

| Métrica | Estrategia funding timing | Benchmark BTC |
| --- | ---: | ---: |
| Retorno total | **+71.99%** | +340.41% |
| Sharpe anual | **0.66** | 0.70 |
| Max drawdown | **24.74%** | 76.63% |
| Trades | 733 | — |
| Fees totales | $1,422.08 | — |
| Días con exposición | 1485 / 2281 (65.1%) | — |
| Exposición bruta media | 0.169 | — |
| DSR (N=1) | 0.948 | — |

## Veredicto: **RECHAZADO (`reject`)**

Falla tres gates: max drawdown 24.74% (> 15%), DSR 0.948 (< 0.95) y no supera
al benchmark BTC en Sharpe (0.66 < 0.70), aunque el retorno y el Sharpe son
positivos y el DD es mucho menor que BTC. No se adopta en paper/live.

## Hallazgos

1. **El funding como señal contrarian tiene algo de valor, pero no alcanza**:
   +71.99% y Sharpe 0.66 con 65% de días expuesto; reduce mucho el DD frente a
   BTC (24.74% vs 76.63%) pero no llega a los gates de DD/DSR ni supera el
   Sharpe de BTC.
2. **No hay re-tune**: no se prueban ventanas 1/5/10 días, umbrales, z-score
   de funding, short ni combinación con TSMOM. La ventana de 3 días y umbral 0
   estaban fijados antes de correr.

## Límites

- Funding es de perpetuos y la estrategia opera spot long-only; se usa como
  señal de posicionamiento, no como flujo de caja.
- El último tramo (2026-12-01 → 2026-12-20) queda en cash por falta de funding.
- Sin impacto de mercado ni liquidez; llenado al open±slippage.
