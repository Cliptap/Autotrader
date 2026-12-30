# Ficha de hipótesis — Pairs trading BTC/ETH (P10.21, 2026-12-30)

Escrita antes de correr. Nueva línea de **relative value / pairs trading** en
crypto, distinta de mean reversion OHLC de una sola serie (rechazada) y de los
factores cross-sectional.

## Idea y racional

BTC y ETH son los dos activos más líquidos y correlacionados del mercado; su
ratio logarítmico puede desviarse de su media de corto plazo y revertir. Hipótesis:
cuando el spread log(BTC/ETH) se aleja ≥2 desvíos estándar de su media móvil de
30 días, conviene posicionarse **long el barato / short el caro** y cerrar
cuando vuelve cerca de la media (|z| ≤0.5), con stop si la divergencia sigue
(|z| ≥3.5).

## Datos y base

- Binance spot 1d BTCUSDT y ETHUSDT; 2020-09-22 → 2026-12-20.
- Spread: `s_t = ln(close_BTC_t / close_ETH_t)`.
- `z_t = (s_t - media_móvil_30d(s)) / desvío_estándar_muestral_30d(s)` (incluye t).
- Volatilidad del spread: desvío estándar muestral de los cambios diarios de
  `s` en los últimos 30 días, anualizado ×√365.
- Short aproximado con precios spot (sin funding/basis ni costo de borrow);
  limitación importante para interpretar el resultado.

## Regla fija

| Elemento | Valor |
| --- | --- |
| Entrada | si `z >= 2.0`: short BTC / long ETH; si `z <= -2.0`: long BTC / short ETH |
| Salida | si `|z| <= 0.5` → flat; si `|z| >= 3.5` → stop y flat |
| Peso por pata | `w = min(0.10 / vol_spread_anualizada, 0.5)`; long +w, short −w; gross ≤1.0 |
| Rebalanceo | diario al cierre; ejecución a la apertura siguiente (motor v2) |
| Costos | fee 0.10% + slippage 0.05% por lado; umbral 2% |
| Familia | `pairs_crypto_1d` (nueva; N=1) |
| Trial | 1 solo trial |

## Veredicto (antes de correr)

Candidata a paper solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95 (N=1).
- Trades < 2000.

Se reporta comparación contra BTC buy-and-hold como diagnóstico, no gate. Si
falla cualquiera → `reject`: no se prueban otros pares (SOL/BNB, BTC/SOL, etc.),
ventanas 15/60d, entry/exit/stop z, vol targets ni frecuencia intradía en esta
corrida; cualquier otra variante es ficha nueva.

## Límites

- Short sin funding/basis/borrow; el motor usa precios spot para ambas patas.
- Sin impacto de mercado; 5bps de fees+slippage por lado pueden ser altos para
  spreads que revierten lento.
- In-sample 2020–2026; sin intradía; no es OOS ni forward.
