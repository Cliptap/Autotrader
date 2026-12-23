# Ficha de hipótesis — TSMOM signo-de-retorno (MOP) mensual sobre ETFs (P9.3-c, 2026-12-23)

Escrita antes de correr. Sucede a `t-9fb4746a` (TSMOM long-only 20/40/80, neto
−88.41%) y `t-a69d8cac` (TSMOM long/short 63/126/252 con rebalanceo diario, neto
−86.05%): en ambas la señal gross era débil (Sharpe ~0.2) y el churn de 5000+
trades la destruía en fees. El diagnóstico: el breakout Donchian + rebalanceo
diario vol-target no se transfiere a equities. Esta ficha cambia **señal y
frecuencia** (no es re-tune): momentum por **signo del retorno pasado** con
**rebalanceo mensual**, el enfoque clásico MOP para equities/ETFs.

## Idea y racional

MOP (Moskowitz, Ooi, Pedersen): la posición en cada activo es el signo del
retorno pasado (3/6/12 meses) con el tamaño dado por vol-targeting. El
rebalanceo es mensual: la señal de momentum de meses no requiere operar todos
los días, y operar mensual baja el churn ~20x respecto de una señal diaria.
Hipótesis: con la señal de signo (sin canal, sin whipsaw de 20d) y una sola
rebalanceo por mes, los costos dejan de destruir el edge y el neto cumple los
gates.

## Datos

- Yahoo Finance diario ajustado de 8 ETFs líquidos: SPY, QQQ, IWM, EFA, EEM,
  GLD, TLT, DBC (`data/history/klines/stocks/<SYM>/1d.csv`).
- 2008-01-02 → 2026-12-21 (~4774 barras/símbolo).

## Regla fija

| Parámetro | Valor |
| --- | --- |
| Estrategia | MOP signo-de-retorno long/short |
| Lookbacks | **63, 126, 252** días (~3/6/12 meses) |
| Señal por lookback | +1 si `close > close_hace_L`; −1 si `<`; 0 si igual |
| Señal ensemble | promedio de los 3 signos (rango −1..+1) |
| Peso | `señal × min(vol_target / vol_30d_anualizada, max_weight)` |
| Vol targeting | objetivo 10% anual, ventana 30d, `periods_per_year` 365 |
| Límites | |peso| ≤ 50% por activo, ∑|peso| ≤ 100% |
| **Frecuencia de rebalanceo** | **mensual: decisión al cierre del último día de mes, ejecución a la apertura del siguiente día hábil** |
| Entre rebalanceos | no se opera; las posiciones derivan con el precio |
| Banda muerta | 2% del equity (umbral de delta mínimo) |
| Costos | fee 0.10% + slippage 0.05% por lado (compra y venta; short sin borrow) |
| Benchmark | buy-and-hold SPY (mismo cash y costos) |

## Veredicto (antes de correr)

Candidato a paper (P9.5) solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95.
- Churn controlado: **trades < 2000** (las dos fichas previas: 5658 y 5007).
- Reportar exceso vs benchmark (retorno y Sharpe); no es gate.

Si falla cualquiera → `reject`. No se optimizan lookbacks, vol target, banda ni
universo después de ver el resultado. Variantes (vol target más alto, lookbacks
distintos, CSMOM, acciones individuales) son fichas nuevas.

## Límites

- Short sin costo de borrow ni margen (aproximación del motor).
- Universo de 8 ETFs correlacionados; GLD/TLT/DBC aportan diversificación.
- Yahoo diario ajustado; sin intradía, sin impacto de tamaño; los datos pueden
  tener correcciones retroactivas de ajuste.
- `rebalance_every="month"` en el motor es nuevo en esta ficha: la primera barra
  de cada mes ejecuta el target decidido al cierre del mes anterior (sin
  lookahead), y no existe rebalanceo entre medio.
