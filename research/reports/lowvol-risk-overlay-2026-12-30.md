# Low-vol crypto con overlay de drawdown diario — P10.20 — 2026-12-30

Ficha pre-registrada: [`lowvol-risk-overlay-2026-12-30.md`](../hypotheses/lowvol-risk-overlay-2026-12-30.md)
Trial: `t-59c106ef` (`reject`, familia `lowvol_crypto_1d`, N=3)

## Configuración

| Elemento | Valor |
| --- | --- |
| Estrategia base | `LowVol` P10.18: 4 de menor vol 30d de 12 pares, inverso a vol, cov 30d, vol target 10%, rebalanceo mensual |
| Overlay | drawdown del equity desde máximo de cierres; trigger 10% → risk-off, gross al 50%; recovery 5% → full; decisión al cierre, ejecución al open siguiente |
| Costos / rango | fee 0.10% + slippage 0.05%; 2020-09-22 → 2026-12-20; umbral 2% |
| Benchmark | BTC buy-and-hold mismos costos/rango |

## Resultados

| Métrica | Low-vol + overlay | BTC |
| --- | ---: | ---: |
| Retorno total | **+92.29%** | +340.41% |
| Sharpe anual | **0.88** | 0.70 |
| Max drawdown | **16.11%** | 76.63% |
| Trades / fees | 247 / $176.23 | — |
| Días risk-off / switches | 1432 / 2281 (62.8%) / 9 | — |
| DSR (N=3) | 0.985 | — |

## Veredicto: **RECHAZADO (`reject`)**

Falla el gate de max drawdown: **16.11% > 15%** (por 1.11 pp). Cumple el resto
(retorno positivo, Sharpe 0.88, DSR 0.985, 247 trades). Según la ficha
pre-registrada, fallar cualquier gate implica reject; no se prueban triggers
5/15%, recovery 2.5%, factor 0.25/0.75, filtro macro ni rebalanceo diario en
esta corrida.

## Hallazgos

1. **El overlay redujo el DD de 22.16% a 16.11%**, pero quedó 1.11 pp arriba
   del gate. El costo fue alto: Sharpe 0.98 → 0.88, retorno +146% → +92%, y
   la cartera pasó **1432 de 2281 días en risk-off** con 9 switches; el
   trigger/recovery de 10%/5% la dejó de-riskeada mucho tiempo.
2. **No se re-tunea**: bajar el trigger o el factor sería overfitting del
   mismo resultado; se cierra esta variante.

## Límites

- Overlay chequeado al cierre y ejecutado al open siguiente; gaps intradía
  pueden superar el trigger.
- Follow-up post-hoc de P10.18; sesgo de selección documentado.
- Long-only spot; 12 pares fijos; sin funding como costo ni impacto.
