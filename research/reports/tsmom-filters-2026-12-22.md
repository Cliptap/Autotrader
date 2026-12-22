# Meta-label F&G y overlay de volatilidad sobre TSMOM — 2026-12-22

Fichas pre-registradas:
[`tsmom-fng-2026-12-22.md`](../hypotheses/tsmom-fng-2026-12-22.md) y
[`tsmom-overlay-2026-12-22.md`](../hypotheses/tsmom-overlay-2026-12-22.md)

## Configuración común

- Universo: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT (spot 1d, Binance Vision).
- Rango: 2020-09-22 → 2026-12-20 (2280 retornos diarios).
- Señal primaria: Donchian ensemble 20/40/80, ventana de volatilidad 30.
- Costos: fee 0.10% + slippage 0.05% por lado; sin funding; rebalanceo 2%.
- Capital: $10,000.
- Trials: `t-800992da` (F&G filter, `reject`) y `t-2852d252` (overlay,
  `promote_paper`).

## Resultados

| Estrategia | Retorno total | CAGR | Vol anual | Sharpe | Max DD | DSR global | DSR familia (N=13) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TSMOM 4-activos (baseline) | +51.26% | +6.85% | 6.62% | 1.03 | 7.73% | 0.153 | — |
| TSMOM + filtro F&G Extreme Greed ×0.5 | +39.67% | +5.49% | 5.55% | **0.99** | 5.76% | 0.140 | 0.982 |
| TSMOM + overlay vol cartera 10% | +39.64% | +5.49% | 4.89% | **1.12** | **4.76%** | 0.240 | **0.991** |

Métricas adicionales:
- F&G filter: 795 fills, bear mean -0.0038%/d (hit 4.3%), bull mean +0.0251%/d (hit 12.9%).
- Overlay: 843 fills, bear mean +0.0005%/d (hit 4.4%), bull mean +0.0199%/d (hit 11.3%).
- DSR familia calculado con varianza de Sharpe por período de los 12 trials
  TSMOM 1d de 2020-2026 (4.35354e-05) y N=13; con N=14 (incluyendo ambos trials
  nuevos) el overlay queda en 0.990.

## Veredictos

### Filtro F&G — RECHAZADO (`t-800992da`)
Cumple DD (<7.73%) y DSR familia (0.982), pero Sharpe 0.99 < 1.03 del baseline
y no se exige retorno; el filtro recorta exposición en Extreme Greed y baja
drawdown pero también el Sharpe. Falla el criterio pre-registrado.

### Overlay de volatilidad de cartera — PASA A PAPER FORWARD CANDIDATO (`t-2852d252`)
Cumple todos los criterios pre-registrados: Sharpe 1.12 > 1.03, max DD 4.76%
≤ 7.73%, DSR familia 0.991 ≥ 0.95. Reduce volatilidad y drawdown a costa de
menor retorno bruto, con mejor Sharpe. **No se cambió `trader.py` ni el forward
test P4.3 en curso**: el overlay necesita su propia implementación en el
executor y una ventana paper forward antes de cualquier promoción.

## Hallazgos

- El TSMOM actual ya es fuerte; filtros macro simples como F&G bajan riesgo pero
  no mejoran la relación retorno/riesgo.
- El riesgo de cartera correlacionada era el punto débil: controlar la vol
  total (en vez de por activo) mejoró Sharpe y redujo DD ~40% respecto del
  baseline en el mismo rango, con DSR de familia sólido.
- Las dos estrategias nuevas quedaron registradas; futuras variantes (umbrales
  F&G, funding, top_k) requieren ficha y trial nuevos.
- Archivo de funding extendido a 2020-2023 y filtro de funding extremo evaluado
  aparte: pasa gates (ver [`tsmom-funding-2026-12-22.md`](tsmom-funding-2026-12-22.md),
  Sharpe 1.12, DD 5.46%, DSR familia 0.994; trial `t-95ec081c`).
