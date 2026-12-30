# Régimen macro risk-on para crypto spot 1d — P10.14 — 2026-12-30

Ficha pre-registrada: [`macro-regime-crypto-2026-12-30.md`](../hypotheses/macro-regime-crypto-2026-12-30.md)
Trial: `t-050bd62b` (`reject`, familia nueva `macro_regime_crypto_1d`)

## Configuración

| Elemento | Valor |
| --- | --- |
| Régimen risk-on | SPY cierre > SMA200(SPY) **y** UUP cierre < SMA200(UUP), último dato macro con fecha ≤ D |
| Universo / rango | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT spot 1d; 2020-09-22 → 2026-12-20 |
| Tamaño | si risk-on: `min(0.10 / vol_anual_30d, 0.50)` por activo; si risk-off: cash |
| Costos / ejecución | fee 0.10% + slippage 0.05%; next-open; umbral 2%; long-only spot; sin stops |
| Datos macro | SPY y UUP 1d locales desde 2008; sin lookahead (último cierre con fecha ≤ D) |
| Benchmark | BTC buy-and-hold con mismos costos y rango |

## Resultados

| Métrica | Estrategia macro risk-on | Benchmark BTC |
| --- | ---: | ---: |
| Retorno total | **+236.23%** | +340.41% |
| Sharpe anual | **1.13** | 0.70 |
| Max drawdown | **17.08%** | 76.63% |
| Trades | 385 | — |
| Fees totales | $997.97 | — |
| Días con exposición | 606 / 2281 (26.6%) | — |
| Exposición bruta media | 0.171 | — |
| DSR (N=1) | 0.998 | — |

## Veredicto: **RECHAZADO (`reject`)**

Falla el gate de max drawdown: **17.08% > 15%** (por 2.08 pp). Cumple el resto:
retorno positivo, Sharpe 1.13 (> 0.5 y > BTC 0.70), DSR 0.998 (> 0.95). Según
la ficha pre-registrada, fallar cualquier gate implica reject; no se promueve
ni se re-tunea.

## Hallazgos

1. **El régimen macro es la línea nueva más prometedora hasta ahora**:
   Sharpe 1.13 vs 0.70 de BTC, +236% con solo 26.6% de días expuesto, DSR 0.998.
   El filtro SPY>SMA200 y UUP<SMA200 evitó gran parte de las caídas (DD 17.08%
   vs 76.63%).
2. **Cerca del gate de DD, pero no alcanza**: 17.08% supera el 15% fijado
   ex-ante. No se cambia el gate ni se prueba una ventana/ETF distinto para
   "arreglarlo"; cualquier overlays o variante es ficha nueva y debería
   justificarse sin mirar este resultado.
3. **No hay re-tune**: no se prueban 100/300d, QQQ/TLT/GLD, umbrales ni
   combinación con TSMOM.

## Límites

- Solo dos proxies macro (SPY, UUP); sin calendario macro ni economía.
- SMA200 puede reaccionar tarde; fines de semana arrastran el último cierre.
- Sin funding como costo (spot) ni impacto; llenado al open±slippage.
- El resultado es in-sample 2020-2026; no es OOS ni forward.
