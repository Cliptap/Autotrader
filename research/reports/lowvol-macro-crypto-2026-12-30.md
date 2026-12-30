# Low-vol crypto filtrado por régimen macro — P10.19 — 2026-12-30

Ficha pre-registrada: [`lowvol-macro-crypto-2026-12-30.md`](../hypotheses/lowvol-macro-crypto-2026-12-30.md)
Trial: `t-f5156202` (`reject`, familia `lowvol_crypto_1d`, N=2)

## Configuración

| Elemento | Valor |
| --- | --- |
| Universo / rango | 12 pares spot; 2020-09-22 → 2026-12-20 |
| Selección | 4 activos de menor volatilidad 30d, peso inverso a vol, covarianza 30d, vol target cartera 10% |
| Filtro macro | SPY>SMA200 y UUP<SMA200; si no, cash; último dato macro con fecha ≤ D |
| Rebalanceo / costos | mensual; fee 0.10% + slippage 0.05%; umbral 2%; long-only spot |
| Benchmark | BTC buy-and-hold mismos costos/rango |

## Resultados

| Métrica | Estrategia | BTC benchmark |
| --- | ---: | ---: |
| Retorno total | **+80.60%** | +340.41% |
| Sharpe anual | **0.89** | 0.70 |
| Max drawdown | **16.66%** | 76.63% |
| Trades / fees | 94 / $88.53 | — |
| Días activos (log) | 18 / 2281 | — |
| DSR (N=2) | 0.993 | — |

## Veredicto: **RECHAZADO (`reject`)**

Falla el gate de max drawdown: **16.66% > 15%** (por 1.66 pp). Cumple el resto:
retorno positivo, Sharpe 0.89 > 0.5 y > BTC 0.70, DSR 0.993, 94 trades. Según
la ficha pre-registrada, fallar cualquier gate implica reject; no se prueba
otro overlay/ventana en esta corrida.

## Hallazgos

1. **El filtro macro bajó el DD de P10.18 pero no lo suficiente**: de 22.16%
   a 16.66%; el retorno cayó de +146.24% a +80.60% y el Sharpe de 0.98 a 0.89.
   La cartera solo estuvo activa en 18 fechas de rebalanceo mensual (riesgo-off
   el resto), lo que explica el menor retorno y fees.
2. **Casi pasa todos los gates**: falla solo DD por 1.66 pp; no se cambia el
   gate ni se prueban más filtros/ventanas para "arreglarlo".
3. **No re-tunear**: no se prueban otras ventanas macro, señales low-vol,
   top_k, vol target ni overlay de drawdown adicionales.

## Límites

- Follow-up post-hoc de P10.18 + P10.14/P10.15; sesgo de selección documentado.
- Filtro macro con ETFs de EE.UU.; reacciona tarde; sin intradía.
- Long-only spot; lista fija de 12 pares; sin funding como costo ni impacto.
- In-sample 2020–2026; no es OOS ni forward.
