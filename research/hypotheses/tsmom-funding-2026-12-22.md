# Ficha de hipótesis — Meta-label de funding extremo sobre TSMOM (2026-12-22)

Escrita antes de correr el backtest.

## Idea y racional

El funding positivo extremo en perpetuos indica apalancamiento largo y
multitud comprada: los longs pagan una prima alta por mantener la posición.
Cuando el funding diario supera un umbral de estrés (≥0.03% por período de 8 h,
≈0.09%/día y ~33% anualizado), el riesgo de liquidaciones en cascada y de
reversión aumenta. Hipótesis meta-label: reducir a la mitad la exposición de
cada activo TSMOM cuando su funding medio de las últimas 24 h es extremo
mantiene la señal primaria pero debería bajar drawdown y mejorar Sharpe. No es
señal de entrada nueva ni short.

## Datos

- Klines spot 1d BTC, ETH, SOL, BNB (Binance Vision, manifest sha256).
- Funding perpetuo USDT de los 4 activos (`data/history/funding/*.csv`),
  extendido a 2020-08 → 2026-11-30 (2020-2023 descargado 2026-12-22).
- Rango efectivo de la prueba: 2020-09-22 → 2026-12-20 (2280 retornos).
- En la barra D se usan solo eventos de funding con `D-24h < ts <= D 00:00 UTC`
  (últimas 24 h conocidas al inicio de D; decisión al cierre D). Si un símbolo
  no tiene datos de funding o no tiene eventos en la ventana, no se aplica
  filtro (1.0).
- Costos: fee 0.10% + slippage 0.05% por lado; sin costo de funding en el
  backtest (solo filtro), spot.

## Regla fija

| Parámetro | Valor |
| --- | --- |
| Base | TSMOM Donchian 20/40/80, vol target 0.10, max_weight 0.5, ventana vol 30 |
| Señal de filtro | media de `funding_rate` de los eventos en `(D-24h, D]` por símbolo |
| Umbral | `> 0.0003` (0.03% por 8 h) |
| Acción | multiplicar el peso objetivo de ese símbolo por 0.5 |
| Si no supera el umbral o falta dato | peso sin cambios |
| Universo | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT |

## Baseline

TSMOM 4-activos mismo rango/costos: retorno +51.26%, Sharpe **1.03**, max DD
**7.73%**, vol 6.62%.

## Veredicto (antes de correr)

Candidato a paper forward solo si se cumplen **todas**:

- Sharpe neto > 1.03.
- Max drawdown < 7.73%.
- DSR de familia ≥ 0.95 (varianza de Sharpe de los 12 trials TSMOM 1d de
  2020-2026 = 4.35354e-05 por período, N = 12 previos + trials nuevos).
- Se reporta también el DSR global del registro.

Si falla cualquiera → `reject`. No se optimiza el umbral ni la ventana después
de ver el resultado; variantes = ficha/trial nuevos.

## Límites conocidos

- Umbral absoluto de funding fijado ex ante con la distribución previa a la
  prueba; el nivel neutro puede cambiar por exchange/régimen.
- Funding CSV termina 2026-11-30: las últimas 3 semanas del rango no tienen
  filtro (se documenta).
- El funding tiene datos desde 2020-08; SOL empieza 2020-09-13 (pequeño warmup).
- No modela el funding pagado como costo (eso es otra variante), solo la señal
  de multitud; en spot no se paga funding.
- 8 h de eventos pueden ser pocos si hay huecos de datos; se promedian los
  disponibles.
