# Ficha de factibilidad — Volatility Risk Premium con DVOL (P10.3, 2026-12-23)

Escrita antes de correr. Primera ficha de la familia `deribit_vrp_crypto`.
**No es una estrategia ejecutable**: la API pública de Deribit no da cadena
histórica completa de opciones (solo foto actual y DVOL histórico). Esta ficha
mide si el **proxy sintético de short variance** justifica invertir en colecta
de superficies de opciones y diseño de un paper de opciones (Deribit), o si se
descarta el frente.

## Idea y racional

Vender volatilidad suele cobrar una prima (VRP): la volatilidad implícita
(DVOL a 30 días) tiende a superar la volatilidad realizada posterior. Proxy de
viabilidad: un **variance swap corto sintético** de 30 días por ventana
no-solapada, usando DVOL como strike y la volatilidad realizada futura de
BTC/ETH spot. Si el proxy no muestra prima neta de costos con Sharpe razonable,
no vale la pena construir datos/ejecución de opciones; si la muestra, el paso
siguiente es colectar snapshots reales de opciones y diseñar el paper.

## Datos

- **Deribit DVOL diario** (cierre) BTC y ETH: `data/history/deribit/dvol_BTC.csv`
  y `dvol_ETH.csv` (2101 puntos, 2021-03-24 → 2026-12-23; bajados con
  `scripts/fetch_deribit_dvol.py`, endpoint público gratuito).
- **Binance spot diario** BTCUSDT y ETHUSDT: 2020-01-01 → 2026-12-20
  (`data/history/klines/spot/<SYM>/1d.csv`).
- Ventanas no-solapadas de **30 días calendario** arrancando el 2021-03-24
  (primer dato DVOL); cada ventana usa los 30 retornos diarios siguientes de
  cierre a cierre (2021-03-24 → 2026-12-20 aprox. 69 ventanas por activo).

## Regla fija

| Parámetro | Valor |
| --- | --- |
| Strike implícito | `K_t = DVOL_t` (cierre diario, % anualizado de vol) |
| Realizada | `RV_t = 100 * sqrt((365/30) * Σ_{i=1..30} (ln(C_{t+i}/C_{t+i-1}))²)` con cierres spot BTC/ETH |
| Payoff corto vega-normalizado | `gross_t = (K_t² − RV_t²) / (2 K_t)` en puntos de volatilidad |
| Costo por ciclo | restar **2.0 vol points** (round-trip opciones + delta-hedge, supuesto conservador); sensibilidades 0/1/2/4 informativas |
| Ventanas | no-solapadas, cada 30 días calendario, inicio 2021-03-24; última ventana completa |
| Activos | BTC y ETH por separado; **cartera 50/50 BTC+ETH** por ventana como serie primaria |
| Métrica de período | retorno por ventana = `net_t` (puntos de vol); Sharpe anualizado = media/desvío × sqrt(365/30) |

## Veredicto (antes de correr)

**GO a la fase de colecta de opciones / diseño de paper** (no promoción a
paper ni live) solo si cumple **todo**:

- mean net de la cartera 50/50 > 0.
- hit rate (net > 0) de la cartera ≥ 55%.
- Sharpe anualizado neto de la cartera ≥ 0.5.
- DSR de un solo trial (familia nueva, N=1, benchmark 0) ≥ 0.95 sobre la serie
  de ventanas de la cartera.
- mean net > 0 y hit rate ≥ 55% en BTC **y** en ETH por separado.

Si falla cualquiera → `reject`: se descarta el frente VRP (no se colectan
snapshots ni se diseña paper). No se optimizan strike (DVOL), tenor (30d),
costos, ventana ni umbral después de ver el resultado. Variantes (tenor 7d/90d,
skew, straddles OTM, tail hedge, comparación con RV de otro mercado) son fichas
nuevas si algún día se retoma.

## Límites

- DVOL es un índice de IV forward a 30 días, no el precio ejecutable de una
  opción ni de un variance swap; no modela skew, smile, bid/ask real, ni el
  error de replicación con opciones finitas.
- El variance swap sintético asume delta-hedging continuo teórico; el costo de
  2 vol points es una aproximación, no una medición de mercado.
- Ventanas no-solapadas: ~69 observaciones por activo (poca potencia estadística;
  el DSR de un trial no corrige eso).
- Sin margen/capital ni riesgo de liquidación; no es PnL de una estrategia
  ejecutable. No hay cadena histórica de opciones gratis; la fase siguiente
  necesitaría snapshots propios (4-6 semanas mínimo).
- DVOL empieza en 2021-03-24 (no cubre 2017-2020); precios Binance spot.
