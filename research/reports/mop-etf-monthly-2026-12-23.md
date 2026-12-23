# TSMOM signo-de-retorno (MOP) mensual sobre ETFs (P9.3-c) — 2026-12-23

Ficha pre-registrada: [`mop-etf-monthly-2026-12-23.md`](../hypotheses/mop-etf-monthly-2026-12-23.md)
Trial: `t-e430083d` (`reject`)

## Configuración

| Parámetro | Valor |
| --- | --- |
| Universo | SPY, QQQ, IWM, EFA, EEM, GLD, TLT, DBC (8 ETFs líquidos) |
| Datos | Yahoo Finance diario ajustado, 2008-01-02 → 2026-12-21 (4774 barras/símbolo) |
| Estrategia | MOP signo-de-retorno long/short, lookbacks 63/126/252 días |
| Señal | promedio de signos de retorno (rango −1..+1) |
| Vol targeting | objetivo 10% anual, ventana 30d, |peso| ≤ 50%/activo, ∑|peso| ≤ 100% |
| Rebalanceo | **mensual** (decisión al cierre del último día de mes, ejecución a la apertura siguiente; banda muerta 2%) |
| Costos | fee 0.10% + slippage 0.05% por lado |
| Benchmark | buy-and-hold SPY |

## Resultados

| Métrica | Neto | Gross (sin costos) | Benchmark SPY |
| --- | --- | --- | --- |
| Retorno total | **+70.64%** | +100.11% | +643.61% |
| CAGR | +4.17% | +5.45% | — |
| Volatilidad anual | 13.39% | 13.37% | — |
| Sharpe anual | **0.37** | 0.46 | 0.77 |
| Max drawdown | **28.57%** | 28.19% | 51.48% |
| Trades | **1097** | 1096 | — |
| DSR | 0.000 | — | — |

## Veredicto: **RECHAZADO (`reject`)**

Falla Sharpe (0.37 < 0.5) y max drawdown (28.57% > 15%), y DSR 0.000 < 0.95.
Sí cumple el gate de churn con holgura: **1097 trades** vs 5658/5007 de las dos
fichas previas.

## Hallazgos

1. **El rebalanceo mensual resolvió el churn.** 1097 trades en 18.7 años (~0.06
   trades/día por cartera; ~49/año con 8 activos). El costo ya no destruye la
   señal: neto +70.64% vs gross +100.11% (el neto cae ~0.09 de Sharpe).
2. **El problema ahora es la calidad de la señal, no los costos.** En contra de
   las previas (que daban ~0), el gross Sharpe es 0.46 — mejor, pero sigue debajo
   de 0.5 — y el DD 28.6% supera el límite incluso gross (28.2%). El benchmark
   SPY tiene Sharpe 0.77 en el mismo período.
3. **Comparación de las 3 fichas**: breakout diario (Sharpe gross ~0.2, churn
   5000+) → signo mensual (gross 0.46, churn 1097). El cambio de señal+frecuencia
   mejoró ambos ejes, pero ETFs de equity largos/short (8 activos muy
   correlacionados) no dan el Sharpe necesario para los gates.
4. El vol targeting 10% por activo con max_weight 50% y ∑|w|≤100% resulta en una
   cartera de ~13% de volatilidad realizada (la suma de exposiciones supera el
   objetivo individual). Si se busca DD < 15%, el vol target efectivo tendría que
   ser menor (ficha nueva).

## Próximos pasos (fichas nuevas, no re-tune)

- **CSMOM (cross-sectional momentum)** sobre los ETFs o sobre acciones
  individuales: ranking de retornos pasados (long winners / short losers) es un
  edge distinto al time-series.
- **Universo multi-activo más amplio** (futuros de commodities/bonos/índices) o
  un vol target efectivo de cartera menor.
- **Revisar el objetivo de DD**: 15% con vol targeting 10% y 8 ETFs correlacionados
  es restrictivo; una ficha con vol_target de cartera (no por activo) sería el
  cambio correcto, no un re-tune.

## Límites

- Short sin costo de borrow ni margen; Yahoo diario ajustado, sin intradía ni
  impacto; 8 ETFs correlacionados.
- `rebalance_every="month"` es nuevo en el motor (decisión fin de mes, ejecución
  apertura siguiente; sin rebalanceo intra-mes). Implementado y testeado.
