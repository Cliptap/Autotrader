# Ficha de hipótesis — Flujos de stablecoins como señal risk-on en BTC/ETH (P10.1, 2026-12-23)

Escrita antes de correr. Primer frente de la línea **P10 — Datos alternativos**.
Usa la fuente nueva gratuita DefiLlama (supply agregado de stablecoins) y no es
una variante de la familia momentum ETF/acciones (P9.3 cerrada) ni de la familia
momentum crypto (TSMOM).

## Idea y racional

El supply agregado de stablecoins (USDT, USDC y demás) es el "dinero en efectivo"
del ecosistema cripto: se emite cuando entran dólares al mercado y se redime
cuando salen. Hipótesis: la **expansión neta a 30 días** del supply de
stablecoins es un proxy de flujos de entrada (risk-on) que actúa como viento de
cola para BTC/ETH; cuando el supply no crece, conviene estar en cash (risk-off).
Es una señal de liquidez/flujos, no de precio.

## Datos

- **DefiLlama** `/stablecoincharts/all`: supply total diario en USD, todas las
  cadenas y pegs. `data/history/onchain/stablecoin_supply.csv`
  (`timestamp, available_at, total_usd`), 3312 filas (2017-11-29 → 2026-12-23).
  Snapshot a las 00:00 UTC; `available_at = timestamp`.
- **Binance spot diario** BTCUSDT y ETHUSDT: 2020-01-01 → 2026-12-20
  (2546 barras cada uno; ambos desde el inicio).
- Rango de evaluación: **2020-01-01 → 2026-12-20**, los primeros 30 días forman
  el warmup de la señal (sin posición).
- Uso sin lookahead: la decisión al cierre del día D usa el snapshot de las
  00:00 UTC del día D (`S_D`), ya disponible en la apertura de la barra D; la
  orden se ejecuta a la apertura de D+1 en el motor.

## Regla fija

| Parámetro | Valor |
| --- | --- |
| Señal | `g30(D) = S_D / S_{D-30} - 1` (cambio del supply total en 30 días calendario) |
| Régimen | `g30 > 0` → risk-on (largo); `g30 <= 0` → cash (sin posición) |
| Universo | BTCUSDT, ETHUSDT spot (Binance) |
| Peso por activo | `min(vol_target / vol_30d_anualizada, max_weight)` si risk-on; 0 si no |
| Vol targeting | objetivo 10% anual, ventana 30d, `periods_per_year` 365 |
| Límites | ≤ 50% por activo, ≤ 100% total; long-only (sin shorts) |
| Rebalanceo | diario, banda muerta 2% del equity (`rebalance_threshold=0.02`) |
| Costos | fee 0.10% + slippage 0.05% por lado |
| Benchmark | buy-and-hold BTCUSDT con el mismo cash/costos |
| Versión de datos | `data/history/onchain/stablecoin_supply.csv` del 2026-12-23 |

## Veredicto (antes de correr)

Candidato a paper solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95 (familia de trials del registro).
- **Sharpe neto > Sharpe del benchmark buy-and-hold BTCUSDT** en la misma
  línea temporal (para no confundir beta diluido con señal).
- Reportar exceso de retorno vs BTC y comparación de DD (informativo, no gate).

Si falla cualquiera → `reject`. No se optimizan ventana (30d), vol target,
lookbacks, umbral 0, universo, ni se agrega short después de ver el resultado.
Variantes (ventana 7/90/180d, SSR = market cap / stablecoins, TVL, flujos por
cadena, short en contracciones, filtro sobre TSMOM) son fichas nuevas.

## Límites

- El supply agregado de stablecoins mezcla todos los pegs y cadenas; puede crecer
  por emisión para liquidez offshore o yield, no solo por compras de BTC/ETH.
- DefiLlama puede revisar/backfillear datos; el CSV se guarda como snapshot
  reproducible con la fecha de descarga.
- Snapshot diario 00:00 UTC; sin intradía; `available_at` conservador.
- BTC y ETH están altamente correlacionados; el aporte de diversificación es
  limitado. Sin costo de funding (spot long, sin short). Sin impacto de tamaño.
- El trial suma a la familia de trials del registro y el DSR lo descuenta.
