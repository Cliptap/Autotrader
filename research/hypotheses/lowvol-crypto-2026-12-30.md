# Ficha de hipótesis — Low-volatility cross-sectional en crypto spot 1d (P10.18, 2026-12-30)

Escrita antes de correr. Nueva línea de factores distinta de momentum
(TSMOM/CSMOM), reversión ETF (P10.17), flujos y macro.

## Idea y racional

La anomalía de baja volatilidad sugiere que una cartera de activos con menor
volatilidad realizada puede entregar mejor retorno ajustado por riesgo que los
más volátiles. En crypto spot long-only, rotar mensualmente hacia los 4 activos
más calmos de un universo de 12 líquidos podría reducir drawdown y turnover
frente a momentum, con una señal simple y ejecutable sin short.

## Datos y base

- Binance spot 1d de 12 pares: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT,
  ADAUSDT, DOGEUSDT, DOTUSDT, LINKUSDT, LTCUSDT, BCHUSDT, AVAXUSDT.
- Rango común: 2020-09-22 → 2026-12-20.
- Benchmark: BTC buy-and-hold mismos costos/rango.

## Regla fija

| Elemento | Valor |
| --- | --- |
| Señal | volatilidad anualizada de retornos diarios de los últimos 30 días; menor = mejor |
| Selección | 4 activos con menor volatilidad (top_k=4) |
| Peso crudo | inverso a volatilidad, normalizado a 1 entre los 4 |
| Vol target | covarianza 30d; exposición `min(0.10 / vol_cartera, 1.0)`; max 0.5/activo; total ≤1.0 |
| Rebalanceo | mensual (último bar UTC del mes decide; ejecución siguiente apertura) |
| Costos | fee 0.10% + slippage 0.05% por lado; umbral 2% |
| Familia | `lowvol_crypto_1d` (nueva; N=1) |
| Trial | 1 solo trial |

## Veredicto (antes de correr)

Candidata a paper solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95 (familia nueva, N=1).
- Trades < 2000.

Se reporta exceso vs BTC como diagnóstico, no gate. Si falla cualquiera →
`reject`: no se prueban ventanas de vol 10/60/90d, top_k 2/6, filtros de
tendencia, vol target ni frecuencia después de ver el resultado; cualquier
variante es ficha nueva.

## Límites

- Long-only; no captura el short de alta volatilidad.
- Lista fija de 12 pares sobrevivientes/líquidos; sesgo de selección estándar.
- Vol realizada pasada puede no predecir la futura; sin impacto de mercado.
- Sin funding como costo (spot) ni filtro de funding.
