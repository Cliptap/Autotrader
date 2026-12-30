# Macro risk-on con overlay de volatilidad de cartera — P10.15 — 2026-12-30

Ficha pre-registrada: [`macro-regime-portfolio-overlay-2026-12-30.md`](../hypotheses/macro-regime-portfolio-overlay-2026-12-30.md)
Trial: `t-a5029a4a` (`candidate`, familia `macro_regime_crypto_1d`, N=2)
Follow-up de P10.14 `t-050bd62b` (near miss por DD 17.08%)

## Configuración

| Elemento | Valor |
| --- | --- |
| Régimen | SPY cierre > SMA200 y UUP cierre < SMA200; último dato macro con fecha ≤ D; si no, cash |
| Universo / rango | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT spot 1d; 2020-09-22 → 2026-12-20 |
| Peso | risk-on: crudo inverso a vol 30d normalizado; covarianza 30d; exposición `min(0.10/vol_cartera, 1.0)`; max 0.5 por activo; total ≤ 1.0 |
| Costos / ejecución | fee 0.10% + slippage 0.05%; next-open; umbral 2%; long-only spot; sin stops |
| Benchmark | BTC buy-and-hold con mismos costos y rango |

## Resultados

| Métrica | P10.14 (por activo) | **P10.15 (vol cartera)** | Benchmark BTC |
| --- | ---: | ---: | ---: |
| Retorno total | +236.23% | **+55.92%** | +340.41% |
| CAGR | — | **7.37%** | 26.79% |
| Sharpe anual | 1.13 | **1.21** | 0.70 |
| Volatilidad anual | — | **6.00%** | 57.36% |
| Max drawdown | 17.08% | **6.84%** | 76.63% |
| Calmar | — | **1.077** | 0.350 |
| Trades / fees | 385 / $997.97 | **231 / $149.71** | 1 / — |
| Días con exposición | 606/2281 | 606/2281 | — |
| Exposición bruta media | 0.171 | **0.050** | — |
| DSR (N=2) | 0.998 | **0.999** | — |

## Veredicto: **CANDIDATO (`candidate`) para paper**

Cumple todos los gates pre-registrados: retorno > 0, Sharpe 1.21 (≥ 0.5 y
≥ 1.0), DD 6.84% (< 15%), DSR 0.999 (≥ 0.95, N=2) y Sharpe > BTC 0.70.

## Hallazgos

1. **El overlay de volatilidad de cartera resolvió el DD**: al reconocer la
   covarianza alta entre los 4 cryptos, redujo la exposición bruta media de
   0.171 a 0.050, bajó el DD de 17.08% a 6.84% y mejoró levemente el Sharpe
   (1.13 → 1.21), con fees 85% menores ($998 → $150).
2. **El costo es el retorno absoluto**: +55.92% vs +236.23% de P10.14; el
   overlay cambia mucha exposición por mucho menos riesgo. Para el objetivo de
   riesgo bajo del proyecto (DD < 15%, y ojalá < 10%) es un perfil más
   defendible que P10.14.
3. **Es un follow-up post-hoc**: nace de haber visto el DD de P10.14; el
   pre-registro de una sola variante y el gate más estricto (Sharpe ≥ 1.0)
   mitigan pero no eliminan el sesgo. Antes de cualquier paper corresponde
   robustez de costos y subperíodos (P10.16) y, si pasa, forward paper.
4. **No se toca P10.6 ni live**: el piloto micro $100 sigue esperando fondeo y
   señal; P10.15 es solo candidate de research para evaluar en paper.

## Límites

- Follow-up inspirado en P10.14; in-sample 2020-2026, no OOS ni forward.
- Covarianza 30d con 4 activos; puede volverse inestable en crisis.
- SMA200 macro reacciona tarde; fines de semana arrastran el último cierre.
- Sin funding como costo (spot) ni impacto; llenado al open±slippage.
