# Taker buy imbalance en crypto spot 1d — P10.12 — 2026-12-30

Ficha pre-registrada: [`orderflow-taker-imbalance-2026-12-30.md`](../hypotheses/orderflow-taker-imbalance-2026-12-30.md)
Trial: `t-7435bace` (`reject`, familia nueva `orderflow_crypto_1d`)

## Configuración

| Elemento | Valor |
| --- | --- |
| Señal | `imb_t = (2*taker_buy_base_t - volume_t) / volume_t`; media móvil de 5 días `S_t`; long si `S_t > 0` |
| Universo / rango | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT spot 1d; 2020-09-22 → 2026-12-20 |
| Tamaño | `min(0.10 / vol_anual_30d, 0.50)` por activo; max_total 1.0 |
| Costos / ejecución | fee 0.10% + slippage 0.05%; next-open; umbral 2%; long-only spot; sin stops |
| Benchmark | BTC buy-and-hold con mismos costos y rango |

## Resultados

| Métrica | Estrategia taker flow | Benchmark BTC |
| --- | ---: | ---: |
| Retorno total | **+17.76%** | +340.41% |
| Sharpe anual | **0.23** | 0.70 |
| Max drawdown | **40.37%** | 76.63% |
| Trades | 1571 | — |
| Fees totales | $3,395.63 | — |
| DSR (N=1) | 0.719 | — |

## Veredicto: **RECHAZADO (`reject`)**

Falla los gates base: Sharpe 0.23 (< 0.5), max drawdown 40.37% (> 15%), DSR
0.719 (< 0.95); además no supera al benchmark BTC en Sharpe (0.23 < 0.70). No
se adopta la señal de taker buy imbalance en paper/live.

## Hallazgos

1. **Demasiado ruido y turnover**: 1571 trades y $3,395 de fees sobre $10,000
   iniciales (~34% del capital) por rebalancear cada día según un flujo diario
   ruidoso; el retorno neto (+17.76%) queda muy por detrás de BTC (+340.41%).
2. **El agregado diario pierde la señal**: `taker_buy_base` mezcla flujo
   agresor de todo el día; el libro límite y el timing intrabarra (donde la
   literatura de order flow suele encontrar edge) no están en este dataset.
   P10.4 (order book real) sigue siendo el camino correcto para microstructure.
3. **Sin re-tunear**: no se prueban ventanas 3/10/20, umbrales, variante
   contrarian, short ni combinación con TSMOM después del resultado. Cualquier
   otra variante de flujo es ficha nueva.

## Límites

- Agregado diario de `taker_buy_base`; no distingue libro límite ni agresión
  intrabarra.
- Clasificación taker de Binance tomada como verdad; sin corrección de datos.
- Sin funding como costo (spot) ni filtro; sin impacto de mercado ni liquidez.
