# Reversión cross-sectional mensual en 20 ETFs — P10.17 — 2026-12-30

Ficha pre-registrada: [`reversal-etf-monthly-2026-12-30.md`](../hypotheses/reversal-etf-monthly-2026-12-30.md)
Trial: `t-f2e2e790` (`reject`, familia nueva `reversal_stocks_1d`)

## Configuración

| Elemento | Valor |
| --- | --- |
| Universo / rango | 20 ETFs multi-activo; 2008-01-02 → 2026-12-21 (4773 días) |
| Señal | retorno pasado de 21 días hábiles |
| Cartera | long 3 peores (perdedores) / short 3 mejores (ganadores); 50% gross cada lado |
| Riesgo | covarianza 30d, vol target 10%, max 0.5/activo, gross ≤ 1.0 |
| Rebalanceo / costos | mensual; fee 0.10% + slippage 0.05% por lado; umbral 2%; short sin borrow |
| Benchmark | SPY buy-and-hold mismos costos/rango |

## Resultados

| Métrica | Estrategia | SPY benchmark |
| --- | ---: | ---: |
| Retorno total | **−67.22%** | +611.70% |
| Sharpe anual | **−0.75** | 0.75 |
| Max drawdown | **70.15%** | 51.94% |
| Trades | 1992 | — |
| Fees totales | $1,787.94 | — |
| DSR (N=1) | 0.003 | — |

## Veredicto: **RECHAZADO (`reject`)**

Falla todos los gates: retorno negativo, Sharpe −0.75, DD 70.15% > 15% y DSR
0.003. No se adopta ni se prueba long-only, otros lookbacks, top_k, frecuencia
ni universos; cualquier variante nueva sería ficha nueva (no re-tunear esta).

## Hallazgos

1. **La reversión mensual no funcionó en ETFs multi-activo 2008–2026**: los
   perdedores del último mes siguieron cayendo y los ganadores siguieron
   subiendo (momentum de mediano plazo dominó a la reversión). El short de
   ganadores en un mercado alcista de 18 años destruyó retorno.
2. **Fees y turnover**: 1992 trades y $1,788 de fees sobre $10k (~18% del
   capital) en 18.9 años; el churn mensual no fue el problema principal (el
   bruto ya era muy negativo), pero agrava el resultado.
3. **Sin re-tune**: no se prueban ventanas 5/10/63 días, top_k 2/5, long-only,
   semanal, otro universo ni vol target; se cierra la línea.

## Límites

- Short sin borrow/margen ni restricciones; sin impacto de mercado.
- ETFs sobrevivientes fijos; Yahoo diario ajustado; sin intradía.
- In-sample 2008–2026; no es OOS ni forward.
