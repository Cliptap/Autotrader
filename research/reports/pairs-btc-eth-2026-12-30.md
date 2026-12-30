# Pairs trading BTC/ETH — P10.21 — 2026-12-30

Ficha pre-registrada: [`pairs-btc-eth-2026-12-30.md`](../hypotheses/pairs-btc-eth-2026-12-30.md)
Trial: `t-7853a623` (`reject`, familia nueva `pairs_crypto_1d`)

## Configuración

| Elemento | Valor |
| --- | --- |
| Par / rango | BTCUSDT vs ETHUSDT spot 1d; 2020-09-22 → 2026-12-20 |
| Señal | spread `ln(BTC/ETH)`, z-score contra media/desvío de 30 días |
| Entrada | `z >= 2` short BTC/long ETH; `z <= -2` long BTC/short ETH |
| Salida / stop | `|z| <= 0.5` flat; `|z| >= 3.5` stop flat |
| Tamaño | `w = min(0.10 / vol_spread_anual, 0.5)` por pata; dollar-neutral, gross ≤1.0 |
| Costos | fee 0.10% + slippage 0.05% por lado; rebalanceo diario; short aproximado con spot |
| Benchmark | BTC buy-and-hold mismos costos/rango |

## Resultados

| Métrica | Pairs BTC/ETH | BTC |
| --- | ---: | ---: |
| Retorno total | **−29.51%** | +340.41% |
| Sharpe anual | **−0.65** | 0.70 |
| Max drawdown | **33.33%** | 76.63% |
| Trades / fees | 612 / $749.44 | — |
| DSR (N=1) | 0.055 | — |

## Veredicto: **RECHAZADO (`reject`)**

Falla todos los gates: retorno negativo, Sharpe −0.65, DD 33.33% > 15%, DSR
0.055. No se adoptan otros pares, ventanas, z-scores ni frecuencia intradía
en esta corrida; cualquier otra variante sería ficha nueva.

## Hallazgos

1. **El spread BTC/ETH no revirtió de forma rentable con la regla fijada**:
   las divergencias tendieron a persistir o ampliarse; entradas a ±2σ y salidas
   a ±0.5σ generaron 612 trades y $749 de fees (~7.5% del capital inicial).
2. **El stop de 3.5σ evitó algunos desastres pero no alcanzó**: el DD 33.33% es
   alto para una estrategia market-neutral; el short del ganador en tendencias
   fuertes (p. ej. BTC vs ETH) fue costoso.
3. **Sin re-tune**: no se prueban otros pares (SOL/BNB, ETH/SOL), ventanas
   15/60d, z de entrada/salida, stop, vol target ni 1h/5m.

## Límites

- Short sin funding/basis/borrow; precios spot para ambas patas; sin impacto.
- In-sample 2020–2026; sin intradía; no es OOS ni forward.
