# TSMOM combinado con universo ampliado a 12 spot — P10.8 — 2026-12-30

Ficha pre-registrada: [`tsmom-universe-12-2026-12-30.md`](../hypotheses/tsmom-universe-12-2026-12-30.md)
Trial: `t-af8e5115` (`reject`, familia `tsmom_crypto_1d`)
Baseline: `t-3eac3b52` (TSMOM combinado 4 símbolos)

## Configuración

| Elemento | Valor |
| --- | --- |
| Baseline | 4 símbolos: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT |
| Variante | 12 símbolos: + XRPUSDT, ADAUSDT, DOGEUSDT, DOTUSDT, LINKUSDT, LTCUSDT, BCHUSDT, AVAXUSDT |
| Señal / riesgo | TSMOM combinado sin cambios: Donchian 20/40/80, overlay vol target 10%, covarianza 30d, max_weight 0.5, max_total 1.0, funding >0.0003 → ×0.5 |
| Rango / costos | 2020-09-22 → 2026-12-20; fee 0.10% + slippage 0.05%; umbral 2%; next-open |
| Validación | El baseline recalculado coincide con `t-3eac3b52` (ret +40.50%, Sharpe 1.24, DD 3.82%) |

## Resultados

| Métrica | 4 símbolos (baseline) | 12 símbolos |
| --- | ---: | ---: |
| Retorno total | +40.50% | **+11.07%** |
| CAGR | 5.59% | 1.70% |
| Sharpe anual | 1.24 | **0.31** |
| Volatilidad anual | 4.46% | 6.01% |
| Max drawdown | 3.82% | **16.90%** |
| Trades | 825 | 1604 |
| Fees totales | $1,008.79 | $1,290.70 |
| DSR (N=30) | — | **0.227** |
| Veredicto | referencia | **reject** |

## Veredicto: **RECHAZADO (`reject`)**

Falla los gates base y el de dominancia: retorno menor, Sharpe 0.31 (< 0.5 y
< 1.24), DD 16.90% (> 15% y > 3.82%), DSR 0.227 (< 0.95). No se adopta el
universo de 12 en paper/live.

## Hallazgos

1. **Más activos no es más diversificación**: agregar 8 alts (XRP, ADA, DOGE,
   DOT, LINK, LTC, BCH, AVAX) duplicó los trades (825 → 1604) y elevó las fees
   ($1,009 → $1,291, ~13% del capital inicial), pero bajó el retorno y subió el
   drawdown. El TSMOM de 4 activos ya capturaba las tendencias grandes con menos
   ruido y mejor relación riesgo-retorno.
2. **Los alts no compensan**: el overlay de volatilidad escala por riesgo, pero
   la covarianza alta en caídas y las tendencias más erráticas de los alts
   hicieron que el vol target de 10% se traduzca en peor Sharpe y DD.
3. **Sin re-tunear**: no se prueban subconjuntos de 6/8 símbolos, pesos por
   activo ni exclusión de los peores. El resultado es negativo y se cierra la
   línea; cualquier selección distinta es ficha nueva.

## Límites

- Sesgo de supervivencia: los 12 son pares listados con historia común desde
  2020-09; activos deslistados o listados después quedan fuera.
- Funding disponible hasta 2026-11-30; el filtro no aplica después.
- Sin costos de impacto; llenado asumido al open±slippage.
