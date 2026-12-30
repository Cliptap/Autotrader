# Ficha de hipótesis — Reversión cross-sectional mensual en 20 ETFs (P10.17, 2026-12-30)

Escrita antes de correr. Nueva línea de acciones/ETFs distinta del momentum
(MOP/CSMOM/TSMOM ya rechazados en P9.3): **reversión de corto plazo** en un
universo multi-activo de 20 ETFs.

## Idea y racional

El efecto de reversión de corto plazo documenta que los activos que más cayeron
en el último mes suelen rebotar en el mes siguiente, y los que más subieron
suelen ceder. En ETFs líquidos de 6 clases de activos (equity US/internacional,
tasas/crédito, commodities, oro y monedas) la reversión puede capturar cambios
de régimen entre clases con menor riesgo idiosincrático que acciones
individuales. Hipótesis: una cartera long-short **long perdedores / short
ganadores** del último mes obtiene Sharpe positivo y DD contenido después de
costos.

## Datos y base

- Yahoo Finance diario ajustado (splits/dividendos) de 20 ETFs:
  SPY, QQQ, IWM, VNQ, EFA, EEM, EWJ, EWZ, TLT, IEF, TIP, LQD, HYG, GLD, DBC,
  DBA, USO, UUP, FXE, FXY.
- Rango común: 2008-01-02 → 2026-12-21 (mismo universo/rango que P9.3
  `t-cfb67e32`, con SPY/UUP restaurados a historia completa 2008).
- Benchmark: SPY buy-and-hold con mismos costos/cash.
- Costos: fee 0.10% + slippage 0.05% por lado; short sin costo de borrow
  (limitación estándar del motor de research).

## Regla fija

| Elemento | Valor |
| --- | --- |
| Señal | retorno pasado de **21 días hábiles**: `close_t / close_{t-21} - 1` |
| Cartera | long **3 peores** (menor retorno pasado), short **3 mejores** (mayor retorno pasado) |
| Peso crudo | +50% gross repartido igual en los 3 longs; −50% gross repartido igual en los 3 shorts |
| Vol target | covarianza 30d de retornos diarios; exposición escalada a `target_vol=10%`, `periods_per_year=365`, `max_weight=0.5` por activo, gross ≤1.0 |
| Rebalanceo | **mensual** (último bar UTC del mes decide, ejecución a apertura siguiente) |
| Banda muerta | 2% del equity |
| Costos | fee 0.10% + slippage 0.05% por lado |
| Familia | `reversal_stocks_1d` (nueva; N=1) |
| Trial | 1 solo trial |

## Veredicto (antes de correr)

Candidata a paper solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95 (familia nueva, N=1).
- Churn controlado: trades < 2000.

Se reporta exceso vs SPY (retorno/Sharpe) como diagnóstico, no gate. Si falla
cualquiera → `reject`: no se prueban lookbacks 5/10/63, top_k 2/5, long-only,
semanal, otro universo ni vol targets después de ver el resultado; cualquier
variante nueva es ficha nueva.

## Límites

- Short sin borrow/margen ni restricciones de short; el motor permite
  posiciones negativas y asume llenado sin impacto.
- ETFs sobrevivientes fijos; sesgo de selección estándar.
- Yahoo diario ajustado; sin intradía; sin costos de financiamiento.
- La reversión puede solaparse con cambios de régimen macro; se reporta
  correlación/contexto si es relevante, no se ajusta después.
