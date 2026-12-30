# Low-volatility cross-sectional en crypto spot 1d — P10.18 — 2026-12-30

Ficha pre-registrada: [`lowvol-crypto-2026-12-30.md`](../hypotheses/lowvol-crypto-2026-12-30.md)
Trial: `t-c60e0a24` (`reject`, familia nueva `lowvol_crypto_1d`)

## Configuración

| Elemento | Valor |
| --- | --- |
| Universo / rango | 12 pares spot: BTC, ETH, SOL, BNB, XRP, ADA, DOGE, DOT, LINK, LTC, BCH, AVAX; 2020-09-22 → 2026-12-20 |
| Señal | volatilidad anualizada de retornos diarios de 30 días; seleccionar 4 más bajos |
| Peso | inverso a volatilidad normalizado; covarianza 30d; vol target cartera 10%, max 0.5/activo, total ≤1.0 |
| Rebalanceo / costos | mensual; fee 0.10% + slippage 0.05%; umbral 2%; long-only spot |
| Benchmark | BTC buy-and-hold mismos costos/rango |

## Resultados

| Métrica | Estrategia low-vol | BTC benchmark |
| --- | ---: | ---: |
| Retorno total | **+146.24%** | +340.41% |
| Sharpe anual | **0.98** | 0.70 |
| Max drawdown | **22.16%** | 76.63% |
| Trades / fees | 292 / $323.47 | — |
| DSR (N=1) | 0.995 | — |

## Veredicto: **RECHAZADO (`reject`)**

Falla el gate de max drawdown: **22.16% > 15%**. Cumple el resto (retorno
positivo, Sharpe 0.98 > 0.5 y > BTC 0.70, DSR 0.995). Según la ficha
pre-registrada, fallar un gate implica reject; no se prueba otra ventana,
top_k, filtro de tendencia ni overlay en esta corrida.

## Hallazgos

1. **El factor low-vol tiene señal interesante**: +146.24%, Sharpe 0.98 vs BTC
   0.70, con la mitad de drawdown que BTC (22.16% vs 76.63%) y solo 292 trades /
   $323 fees en 6.2 años.
2. **Cerca del gate de DD pero no alcanza**: 22.16% supera el 15% fijado.
   Cualquier mejora (por ejemplo overlay de riesgo a nivel cartera) sería una
   ficha nueva inspirada en este resultado, no una re-tuneada de P10.18.
3. **No re-tunear**: no se prueban ventanas 10/60/90, top_k 2/6, filtros de
   tendencia ni vol targets después de ver el resultado.

## Límites

- Long-only; no captura short de alta volatilidad.
- Lista fija de 12 pares líquidos; sesgo de supervivencia estándar.
- Sin funding como costo (spot) ni impacto de mercado; in-sample 2020–2026.
