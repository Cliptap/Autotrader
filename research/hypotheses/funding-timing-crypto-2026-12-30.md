# Ficha de hipótesis — Timing contrarian con funding extremo en crypto spot 1d (P10.13, 2026-12-30)

Escrita antes de correr. Nueva línea de investigación de sentiment/posicionamiento
mientras no hay capital live y la captura de order book (P10.4) sigue acumulando.

## Idea y racional

El funding de perpetuos es un termómetro de posicionamiento: cuando es muy
positivo, los longs pagan por apalancarse (crowded long); cuando es negativo,
los shorts pagan (crowded short). La hipótesis contrarian es que el funding
**no positivo** (shorts dominantes) marca zonas de pesimismo extremo y anticipa
rebotes, mientras que el funding positivo persistente coincide con complacencia
y peor retorno forward. En spot long-only no se cobra funding; se usa solo como
señal de timing: estar long cuando el funding reciente es ≤ 0 y en cash cuando
es positivo.

## Datos y base

- Binance spot 1d BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT; 2020-09-22 → 2026-12-20.
- Funding 8h Binance (`data/history/funding/`), disponible 2020-08-01 →
  2026-11-30; desde 2026-12-01 no hay dato y el símbolo queda sin señal (cash).
- Benchmark: BTC buy-and-hold con los mismos costos y rango.
- Sin lookahead: para la vela diaria D (00:00 UTC a 23:59 UTC) se usan las tasas
  de funding con timestamp dentro del día UTC D (00:00, 08:00 y 16:00, todas
  conocidas antes del cierre de D). El motor decide al cierre de D y ejecuta a
  la apertura de D+1.

## Regla fija

| Elemento | Valor |
| --- | --- |
| Universo | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT spot 1d |
| Funding diario | suma de las tasas 8h del día UTC D |
| Señal | `F_t` = media de los funding diarios de los últimos **3 días UTC** (D-2, D-1, D); long si `F_t <= 0.0` |
| Peso | `min(0.10 / vol_anual_30d, 0.50)` si señal; si `F_t > 0` o falta funding, peso 0 |
| Volatilidad | desvío estándar muestral de retornos diarios de los últimos 30 días, anualizado ×√365 |
| Ejecución | pesos al cierre D, ejecución a la apertura de D+1; umbral de rebalanceo 2% |
| Costos | fee 0.10% + slippage 0.05% por lado; long-only spot; sin stops |
| Límites | max_weight 0.5; max_total_weight 1.0; sin short ni leverage |
| Familia | `funding_timing_crypto_1d` (nueva; N=1 para el DSR) |
| Trial | 1 solo trial nuevo |

## Veredicto (antes de correr)

Candidata solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95 (familia nueva, N=1; PSR contra 0).
- **Supera al benchmark BTC buy-and-hold** en Sharpe (mismos costos/rango).

Se reportan como diagnóstico los días con exposición y el retorno acumulado; no
son gates adicionales. Si falla cualquiera → `reject`: no se prueban ventanas
1/5/10 días, umbrales distintos, funding z-score, short ni combinaciones con
TSMOM después de ver el resultado; cualquier otra variante es ficha nueva.

## Límites

- El funding es de perpetuos y la estrategia opera spot; se usa como señal, no
  como flujo de caja. No se modela el costo de oportunidad de estar en cash.
- La ventana de 3 días y el umbral 0 son fijos ex-ante; no se optimizan.
- Datos de funding terminan 2026-11-30; el último tramo queda en cash.
- Sin impacto de mercado ni liquidez; llenado al open±slippage.
- La correlación con TSMOM combinado no es gate; si la señal se parece demasiado
  al trend following se reporta como limitación.
