# MOP mensual sobre universo multi-activo de 20 ETFs (P9.3-d) — 2026-12-23

Ficha pre-registrada: [`mop-etf-multiasset-2026-12-23.md`](../hypotheses/mop-etf-multiasset-2026-12-23.md)
Trial: `t-cfb67e32` (`reject`)

## Configuración

| Parámetro | Valor |
| --- | --- |
| Universo | **20 ETFs en 6 clases**: equity US (SPY, QQQ, IWM, VNQ); intl (EFA, EEM, EWJ, EWZ); tasas/crédito (TLT, IEF, TIP, LQD, HYG); commodities (GLD, DBC, DBA, USO); monedas (UUP, FXE, FXY) |
| Datos | Yahoo Finance diario ajustado, 2008-01-02 → 2026-12-21 (4773 días comunes) |
| Estrategia | MOP signo-de-retorno long/short, lookbacks 63/126/252 |
| Vol targeting | 10% anual por activo, ventana 30d, |peso| ≤ 50%, ∑|peso| ≤ 100% |
| Rebalanceo | mensual, banda muerta 2% |
| Costos | fee 0.10% + slippage 0.05% por lado |
| Benchmark | buy-and-hold SPY |

Único cambio respecto de `t-e430083d`: universo 8 → 20 ETFs.

## Resultados

| Métrica | Neto | Gross (sin costos) | 8 ETFs (`t-e430083d` neto) | Benchmark SPY |
| --- | --- | --- | --- | --- |
| Retorno total | **+45.87%** | +68.30% | +70.64% | +647.66% |
| CAGR | +2.93% | +4.06% | +4.17% | — |
| Volatilidad anual | **8.61%** | 8.60% | 13.39% | — |
| Sharpe anual | **0.38** | 0.51 | 0.37 (gross 0.46) | 0.77 |
| Max drawdown | **18.03%** | 17.64% | 28.57% | 51.48% |
| Trades | **1882** | 1884 | 1097 | — |
| DSR | 0.000 | — | 0.000 | — |

## Veredicto: **RECHAZADO (`reject`)**

- Retorno neto > 0 ✓ (+45.87%).
- Sharpe ≥ 0.5 ✗ (**0.38**; gross 0.51 apenas lo pasa).
- Max DD < 15% ✗ (**18.03%**; gross 17.64%).
- DSR ≥ 0.95 ✗ (0.000).
- Trades < 2000 ✓ (1882).
- Exceso vs benchmark: −601.79% retorno, −0.39 Sharpe.

## Hallazgos

1. **El universo multi-activo mejoró el riesgo, no el Sharpe.** Con los mismos
   parámetros, la vol realizada cayó 13.39% → 8.61% y el DD 28.57% → 18.03%:
   la diversificación en 6 clases funcionó como se esperaba. Pero el Sharpe
   quedó plano (0.37 → 0.38) porque el retorno también bajó (el capital se reparte
   entre 20 activos con tope ∑|w| ≤ 100%).
2. **El gross Sharpe apenas cruza 0.5 (0.51) y el neto cae a 0.38.** Los costos
   cuestan ~0.13 de Sharpe (1882 trades, casi el doble que con 8 ETFs). El churn
   sigue controlado pero ya roza el gate de 2000 trades.
3. **El trend following time-series sobre ETFs líquidos no alcanza los gates**
   en 2008-2026 con estas reglas: 4 fichas (Donchian Long-only, Donchian L/S,
   MOP 8 ETFs, MOP 20 ETFs multi-activo) dan gross Sharpe 0.2-0.51 y neto ≤0.38.
   El benchmark SPY rinde Sharpe 0.77 en el mismo período.
4. **No seguir con variantes de esta familia.** Sería data mining. El
   diagnóstico consistente: el edge de momentum de series de tiempo en ETFs de
   EE.UU. es chico, y el objetivo DD<15% + Sharpe≥0.5 no se logra con este
   diseño de señal.

## Próximo paso

Único camino que queda en la lista de P9.3 con una señal **distinta**:
- **CSMOM entre ETFs** (momentum cross-sectional: long top-k / short bottom-k),
  que apuesta a la dispersión relativa, no al timing de tendencia. Es una ficha
  nueva con la estrategia existente de CSMOM adaptada a ETFs (requiere ampliar
  el universo de acciones/ETFs y pre-registrar ranking y top-k).
- Alternativa honesta: **cerrar P9.3 sin promoción** y dejar el capital de
  acciones/ETFs en espera; el paper de TSMOM crypto (P4.3/P2.4) y el carry (P8.5)
  ya cubren la exposición activa.

## Límites

- Short sin costo de borrow ni margen; Yahoo diario ajustado; sin intradía,
  sin impacto ni futuros; lista fija de ETFs sobrevivientes (limitación estándar).
- Toda la familia P9.3 suma trials al registro y el DSR lo descuenta.
