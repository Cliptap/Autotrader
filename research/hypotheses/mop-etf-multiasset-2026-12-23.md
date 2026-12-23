# Ficha de hipótesis — MOP mensual sobre universo multi-activo de 20 ETFs (P9.3-d, 2026-12-23)

Escrita antes de correr. Sucede a `t-e430083d` (MOP mensual 63/126/252 sobre 8
ETFs): churn resuelto (1097 trades), neto +70.64% (gross +100.11%), pero Sharpe
0.37 (gross 0.46) y DD 28.57% fallan los gates. Diagnóstico: la señal es débil
sobre un universo concentrado (5 de 8 ETFs son equity muy correlacionada;
vol realizada 13.4% con vol target 10% por activo). Esta ficha mantiene
**todo igual** (misma señal MOP, mismos lookbacks, mismo vol target, mismos
costos, misma frecuencia mensual) y **cambia solo el universo**: amplía de 8 a
20 ETFs líquidos en 6 clases de activos de baja correlación, para darle al
momentum de series de tiempo más fuentes independientes de tendencia.

## Idea y racional

El trend following clásico funciona mejor cuando cubre muchas clases de activos
(equity, tasas, credit, commodities, oro, monedas): las tendencias no llegan
todas juntas y la cartera diversificada sube el Sharpe del portafolio por
diversificación. El MOP de 8 ETFs ya demostró que el motor con rebalanceo
mensual elimina el churn; lo que falta es ancho de universo. Un solo cambio
pre-registrado: universo 8 → 20 ETFs.

## Datos

- Yahoo Finance diario ajustado (splits/dividendos) de 20 ETFs líquidos:
  - Equity US: SPY, QQQ, IWM, VNQ
  - Equity internacional: EFA, EEM, EWJ, EWZ
  - Tasas y crédito: TLT, IEF, TIP, LQD, HYG
  - Commodities: GLD, DBC, DBA, USO
  - Monedas: UUP, FXE, FXY
- 2008-01-02 → 2026-12-21; 4773 días comunes en la intersección de los 20.
- Todas las series existen desde 2008-01-02 (ETFs lanzados 1993–2007).

## Regla fija (idéntica a `t-e430083d` salvo el universo)

| Parámetro | Valor |
| --- | --- |
| Estrategia | MOP signo-de-retorno long/short |
| Lookbacks | 63, 126, 252 días (~3/6/12 meses) |
| Señal por lookback | +1 si `close > close_hace_L`; −1 si `<`; 0 si igual |
| Señal ensemble | promedio de los 3 signos (rango −1..+1) |
| Peso | `señal × min(vol_target / vol_30d_anualizada, max_weight)` |
| Vol targeting | objetivo 10% anual, ventana 30d, `periods_per_year` 365 |
| Límites | |peso| ≤ 50% por activo, ∑|peso| ≤ 100% |
| Frecuencia de rebalanceo | mensual (decisión al cierre del último día de mes UTC, ejecución a la apertura del siguiente día hábil) |
| Entre rebalanceos | no se opera; las posiciones derivan con el precio |
| Banda muerta | 2% del equity |
| Costos | fee 0.10% + slippage 0.05% por lado (short sin borrow) |
| Universo | **20 ETFs multi-activo (ver arriba)** |
| Benchmark | buy-and-hold SPY (mismo cash y costos) |

## Veredicto (antes de correr)

Candidato a paper (P9.5) solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95.
- Churn controlado: trades < 2000.
- Reportar exceso vs benchmark (retorno y Sharpe); no es gate.

Si falla cualquiera → `reject`. No se optimizan lookbacks, vol target, vol
target de cartera, banda, costos ni lista de ETFs después de ver el resultado.
Variantes (vol target efectivo de cartera, CSMOM, otro universo) son fichas
nuevas.

## Límites

- Short sin costo de borrow ni margen (aproximación del motor).
- Lista de ETFs fijada a priori por liquidez y clases de activos; sin sesgo de
  supervivencia de acciones individuales, pero es una lista fija de ETFs
  sobrevivientes (limitación estándar).
- Yahoo diario ajustado; sin intradía, sin impacto de tamaño; sin futuros.
- El cambio de universo va en la misma familia de trials; el DSR lo descuenta
  en el registro (`research/trials.jsonl`).
