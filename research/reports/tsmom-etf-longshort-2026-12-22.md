# TSMOM long/short sobre ETFs (P9.3-b) — 2026-12-22

Ficha pre-registrada: [`tsmom-etf-longshort-2026-12-22.md`](../hypotheses/tsmom-etf-longshort-2026-12-22.md)
Trial: `t-a69d8cac` (`reject`)

## Configuración

| Parámetro | Valor |
| --- | --- |
| Universo | SPY, QQQ, IWM, EFA, EEM, GLD, TLT, DBC |
| Datos | Yahoo diario ajustado, 2008-01-02 → 2026-12-21 (4774 barras/símbolo) |
| Estrategia | TSMOM Donchian **long/short**, lookbacks **63/126/252** (3/6/12 meses) |
| Vol targeting | objetivo 10%, ventana 30d, |peso| ≤ 50%, ∑|peso| ≤ 100% |
| Costos | fee 0.10% + slippage 0.05% por lado |

## Resultados

| Métrica | Neto | Gross (sin costos) | Benchmark SPY |
| --- | --- | --- | --- |
| Retorno total | **−86.05%** | +18.65% | +607.85% |
| Sharpe anual | **−1.79** | 0.20 | 0.75 |
| Max drawdown | **86.57%** | 18.36% | 51.94% |
| Trades | **5007** | 5007 | — |

## Veredicto: **RECHAZADO (`reject`)**

Falla todos los gates, incluido el gate de churn pre-registrado (`trades < 3000`;
dio 5007). El leg corto **no ayudó**: el gross Sharpe 0.20 es prácticamente igual
al long-only (0.22), y el churn bajó solo de 5658 → 5007 trades.

## Hallazgo clave (2 fichas consistentes)

Las dos fichas (long-only 20/40/80 y long/short 63/126/252) convergen en lo mismo:

1. **La señal Donchian es débil en equities**: gross Sharpe ~0.2 en ambas, con
   DD ~18% (peor que el long-only). El breakout de canal no captura el momentum
   de equities tan bien como lo hace el signo del retorno pasado.
2. **El churn no lo causa el whipsaw del 20d**: subir los lookbacks a 3/6/12
   meses solo bajó los trades 12%. El churn viene del **rebalanceo diario con
   vol-targeting** sobre un universo de activos correlacionados: la exposición
   (`min(vol_target/vol, max_weight)`) y la fracción del ensemble cambian casi
   a diario y cruzan la banda del 2% constantemente.
3. **El TSMOM de crypto no se transfiere a equities.** Esa familia (Donchian
   breakout, long-only, vol-target diario) está afinada para tendencias crypto
   cortas y volátiles. En equities el edge de momentum es más lento y se captura
   con **signo del retorno pasado + rebalanceo mensual** (MOP), no con breakout
   de canal + rebalanceo diario.

## Próximo paso (ficha nueva, señal distinta)

**TSMOM signo-de-retorno (MOP) con rebalanceo mensual**: posición = signo del
retorno de los últimos N meses (63/126/252), rebalanceo una vez por mes (no
diario). Requiere (a) una señal de signo-de-retorno (trivial) y (b) soporte de
rebalanceo mensual en el motor (hoy es diario). No es un re-tune de la Donchian:
es otra señal y otra frecuencia.

## Límites

- Short sin costo de borrow ni margen. Yahoo diario ajustado, sin intradía.
- La comparación cambió dos cosas a la vez (short + lookbacks) y aun así el churn
  persiste: eso apunta al rebalanceo diario + la señal, no al leg corto.
