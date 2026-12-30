# Ficha de hipótesis — Régimen macro risk-on para crypto spot 1d (P10.14, 2026-12-30)

Escrita antes de correr. Tercera línea nueva de búsqueda de oportunidades,
usando datos macro gratuitos ya cacheados (ETFs de EE.UU. en
`data/history/klines/stocks/`).

## Idea y racional

Desde 2020 la correlación de BTC/ETH con activos de riesgo global y con el
dólar es alta. Hipótesis: una cartera long-only de crypto rinde mejor y con
menor drawdown si solo se expone cuando el apetito de riesgo macro es positivo:
**SPY por encima de su media móvil de 200 días** (equity risk-on) y **UUP por
debajo de su media móvil de 200 días** (dólar debilitándose). En régimen
contrario (SPY débil o dólar fuerte) va a cash. Es una señal de régimen, no un
stop ni un filtro de tendencia crypto; no usa funding ni order flow.

## Datos y base

- Crypto: Binance spot 1d BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT; 2020-09-22 →
  2026-12-20 (mismo rango que TSMOM combinado).
- Macro: SPY y UUP 1d desde `data/history/klines/stocks/` (historia desde 2008;
  el SMA200 se calcula solo con barras ya disponibles).
- Sin lookahead: para la vela crypto D se usa el último cierre macro con fecha
  ≤ D (en fines de semana, el último viernes). El cierre de EE.UU. (16:00 ET)
  ocurre antes del cierre diario UTC de crypto (23:59 UTC), así que la
  información está disponible al decidir al cierre de D; ejecución a D+1 open.
- Benchmark: BTC buy-and-hold con los mismos costos y rango.

## Regla fija

| Elemento | Valor |
| --- | --- |
| Universo crypto | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT spot 1d |
| Régimen risk-on | SPY cierre > SMA200(SPY) **y** UUP cierre < SMA200(UUP), usando el último dato macro con fecha ≤ D |
| Señal / peso | si risk-on: cada símbolo con peso `min(0.10 / vol_anual_30d, 0.50)`; si risk-off: cash (peso 0) |
| Volatilidad | desvío estándar muestral de retornos diarios crypto de los últimos 30 días, anualizado ×√365 |
| Ejecución | pesos al cierre D, ejecución a la apertura de D+1; umbral de rebalanceo 2% |
| Costos | fee 0.10% + slippage 0.05% por lado; long-only spot; sin stops |
| Límites | max_weight 0.5; max_total_weight 1.0; sin short ni leverage |
| Familia | `macro_regime_crypto_1d` (nueva; N=1 para el DSR) |
| Trial | 1 solo trial nuevo |

## Veredicto (antes de correr)

Candidata solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95 (familia nueva, N=1; PSR contra 0).
- **Supera al benchmark BTC buy-and-hold** en Sharpe (mismos costos/rango).

Se reportan como diagnóstico los días con exposición y el retorno acumulado; no
son gates adicionales. Si falla cualquiera → `reject`: no se prueban otras
ventanas macro (100/300d), otros ETFs (QQQ, TLT, GLD, DXY), combinaciones con
TSMOM ni umbrales después de ver el resultado; cualquier otra variante es ficha
nueva.

## Límites

- Solo se usan dos proxies macro (SPY, UUP); no se modela la economía ni
  calendario de eventos/fed.
- El SMA200 macro puede reaccionar tarde a cambios de régimen; en fines de
  semana se arrastra el último cierre del viernes.
- Crypto opera 24/7 y EE.UU. tiene feriados; se usa el último dato disponible
  sin lookahead.
- Sin funding como costo (spot) ni impacto de mercado; llenado al open±slippage.
