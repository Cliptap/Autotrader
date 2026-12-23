# Ficha de hipótesis — CSMOM long/short mensual sobre sectores SPDR (P9.3-e, 2026-12-23)

Escrita antes de correr. Última ficha de la línea P9.3 (acciones/ETF). Sucede a
cuatro rechazos de momentum de series de tiempo (`t-9fb4746a`, `t-a69d8cac`,
`t-e430083d`, `t-cfb67e32`): la mejor versión (MOP mensual multi-activo 20 ETFs)
dio Sharpe neto 0.38 y DD 18.03%. Esta ficha cambia de **eje**: en vez de
timing absoluto (time-series), prueba momentum **cross-sectional** (relativo):
comprar los sectores que más suben y vender los que menos, apostando a la
dispersión entre sectores.

## Idea y racional

El momentum cross-sectional es un efecto documentado en acciones: los ganadores
relativos siguen ganando y los perdedores siguen perdiendo en horizontes de
meses. Los ETFs sectoriales SPDR de EE.UU. capturan la rotación sectorial sin
riesgo idiosincrático de una acción individual. Hipótesis: una cartera
dollar-neutral long top-3 / short bottom-3 de 9 sectores, rebalanceada
mensualmente con vol targeting de portafolio 10%, logra Sharpe ≥ 0.5, DD < 15%
y sobrevive costos (el churn mensual ya está controlado de la ficha anterior).

## Datos

- Yahoo Finance diario ajustado de 9 ETFs sectoriales SPDR de EE.UU., todos
  existentes desde 1998: XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY.
- 2008-01-02 → 2026-12-21, 4773 barras comunes.

## Regla fija

| Parámetro | Valor |
| --- | --- |
| Estrategia | CSMOM long/short **dollar-neutral** entre sectores |
| Lookbacks | 63, 126, 252 días (~3/6/12 meses), sin skip month |
| Score | promedio de retornos simples sobre los 3 lookbacks |
| Ranking | orden descendente por score (empate: orden alfabético) |
| Selección | **long top 3, short bottom 3** (tercios de 9 sectores; 3 del medio sin posición) |
| Pesos brutos | +50% del equity repartido en partes iguales entre los 3 longs (+1/6 c/u); −50% en los 3 shorts (−1/6 c/u) |
| Vol targeting | objetivo 10% anual de portafolio, covarianza 30d de los 6 seleccionados, factor = min(10% / vol_estimada, `max_total_weight`=1.0) |
| Límites | |peso| ≤ 50% por activo, ∑|peso| ≤ 100% |
| Rebalanceo | mensual (decisión al cierre del último día de mes UTC, ejecución a la apertura del siguiente día hábil) |
| Banda muerta | 2% del equity |
| Costos | fee 0.10% + slippage 0.05% por lado; short sin costo de borrow |
| Benchmark | buy-and-hold SPY (mismo cash y costos) |

## Veredicto (antes de correr)

Candidato a paper (P9.5) solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95.
- Churn controlado: trades < 2000.
- Reportar exceso vs benchmark (retorno y Sharpe); no es gate.

Si falla cualquiera → `reject`. **Si esta ficha falla, se cierra P9.3 sin
promoción** (no más fichas de momentum en ETFs/acciones): sería el quinto
rechazo de una familia agotada. No se optimizan lookbacks, top_k, vol target,
banda ni universo después de ver el resultado.

## Límites

- Short sin costo de borrow ni margen (aproximación del motor).
- 9 ETFs sectoriales de EE.UU. correlacionados; sin sectores posteriores a 2008
  (XLRE, XLC) para mantener el rango completo desde 2008.
- Yahoo diario ajustado; sin intradía, sin impacto de tamaño.
- Sin skip del último mes (limitación conocida del momentum cross-sectional
  clásico; sería una variante de ficha nueva si esto pasara).
- Amplía `research/strategies/csmom.py` con modo long/short; los trials previos
  de CSMOM crypto siguen en el registro y el DSR los descuenta.
