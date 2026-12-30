# Ficha de hipótesis — Macro risk-on con overlay de volatilidad de cartera (P10.15, 2026-12-30)

Escrita antes de correr. Follow-up explícito de P10.14 (`t-050bd62b`), que
quedó cerca del gate: +236.23%, Sharpe 1.13, DSR 0.998, pero **DD 17.08%**
(> 15%). Este follow-up nace de ese near miss; se declara el riesgo de
data snooping y se pre-registra **una sola variante**, sin tocar la señal macro
ni buscar ventanas/ETFs alternativos.

## Idea y racional

P10.14 asignaba a cada crypto un vol target individual de 10% (peso
`min(0.10/vol_i, 0.5)`), sin mirar la covarianza entre activos. En risk-on los
cuatro cryptos suelen correlacionar fuerte, así que la volatilidad de cartera
puede superar bastante el 10% y explicar el DD 17.08%. Hipótesis: reemplazar el
tamaño por activo por un **vol target de cartera** (covarianza 30d, target 10%,
max_total 1.0, max_weight 0.5) reduce el DD por debajo de 15% manteniendo un
Sharpe competitivo (≥ 1.0). La señal de régimen (SPY>SMA200 y UUP<SMA200) queda
idéntica a P10.14.

## Datos y base

- Crypto: Binance spot 1d BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT; 2020-09-22 →
  2026-12-20.
- Macro: SPY y UUP 1d locales desde 2008; sin lookahead (último cierre con fecha
  ≤ D; USD cierra antes que la vela diaria UTC de crypto).
- Baseline P10.14 `t-050bd62b`: ret +236.23%, Sharpe 1.13, DD 17.08%, DSR 0.998,
  active_days 606/2281, BTC benchmark Sharpe 0.70.
- Familia `macro_regime_crypto_1d` (misma familia; N=2 incluyendo P10.14).

## Regla fija

| Elemento | Valor |
| --- | --- |
| Señal de régimen | SPY cierre > SMA200 **y** UUP cierre < SMA200; si no, cash |
| Selección | si risk-on, los 4 símbolos; si risk-off, ninguno |
| Peso crudo | inverso a volatilidad: `1/vol_anual_30d`, normalizado a suma 1 |
| Volatilidad de cartera | covarianza muestral 30d de retornos diarios (misma ventana para los 4), anualizada ×365 |
| Exposición | `min(0.10 / vol_cartera, 1.0)`; luego `min(peso_crudo*exposición, 0.5)` por activo y reescala si total > 1.0 |
| Ejecución | pesos al cierre D, ejecución a la apertura D+1; umbral de rebalanceo 2% |
| Costos | fee 0.10% + slippage 0.05% por lado; long-only spot; sin stops |
| Trial | 1 solo trial nuevo |

## Veredicto (antes de correr)

Candidata solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5 y **≥ 1.0** (para ser competitiva frente a P10.14).
- Max drawdown < **15%** (el gate que falló P10.14).
- DSR ≥ 0.95 (N=2, familia `macro_regime_crypto_1d`).
- Supera al benchmark BTC buy-and-hold en Sharpe (0.70).

Si falla cualquiera → `reject`: no se prueban otros targets de vol (5%, 15%,
20%), ventanas de covarianza, ventanas macro (100/300d), ETFs ni stops/overlays
adicionales después de ver el resultado; cualquier otra variante es ficha
nueva. Si pasa, queda candidata para paper (nunca live directo) y hay que
documentar que el follow-up se inspiró en P10.14.

## Límites

- Derivada post-hoc de P10.14; el gate más estricto y el pre-registro único
  mitigan pero no eliminan el sesgo de selección.
- Covarianza 30d con 4 activos puede ser inestable en regímenes de crisis.
- SMA200 macro reacciona tarde; fines de semana arrastran el último cierre.
- Sin funding como costo (spot) ni impacto de mercado; llenado al open±slippage.
- In-sample 2020-2026; no es OOS ni forward.
