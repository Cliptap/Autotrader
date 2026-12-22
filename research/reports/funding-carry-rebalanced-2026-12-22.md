# Carry de funding con rebalanceo de notional (P8.4) — 2026-12-22

Ficha pre-registrada: [`carry-rebalanced-2026-12-22.md`](../hypotheses/carry-rebalanced-2026-12-22.md)
Trial primario: `t-15378682` · Sensibilidad intrabar: `t-f70295ca`

## Configuración

| Parámetro | Valor |
| --- | --- |
| Universo | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT |
| Datos | spot 1d + perp UM 1d Binance Vision + funding 8h |
| Rango | 2020-09-22 → 2026-11-30 (2256 días comunes) |
| Entrada | apertura del primer día común, spot long + perp short misma qty base |
| Tamaño | 20% del equity de notional perp por símbolo (80% total) |
| Costos | spot fee 0.10% + slippage 0.02%; perp fee 0.05% + slippage 0.02% |
| Margen | cruzado: equity = cash + spot + PnL perp short; inicial 20%; mantenimiento 10% |
| **Rebalanceo** | **diario al cierre, objetivo 20% del equity actual por símbolo (simétrico), banda 5% relativa** |
| Liquidación | si cierre del día deja equity < mantenimiento: cierre ambas patas + fee 0.5% perp |

## Resultados

| Métrica | Sin rebalanceo (`t-9dc52bda`) | **Con rebalanceo (`t-15378682`)** |
| --- | --- | --- |
| Retorno neto total | +434.62% | **+20.87%** |
| CAGR | — | **3.11%** |
| Sharpe anual | 3.95 | **0.94** |
| Max drawdown | 22.85% | **13.01%** |
| Volatilidad anual | — | 3.33% |
| Días con funding positivo | 67.5% | **71.8%** |
| Win rate diario | 60.1% | **61.7%** |
| Funding total cobrado | $43,712.62 | **$3,185.58** |
| Fees entrada / salida | $12.00 / $182.87 | $12.00 / $14.73 |
| Fees de rebalanceo (1923 trades) | — | **$561.43** |
| Margen mínimo (equity / notional perp) | 0.119 | **1.201** |
| Días con margin call | 355 | **0** |
| Liquidado | No | No |
| Brechas intrabar (high/low) | — | **0** |

## Veredicto: **CANDIDATO (`candidate`)** → promueve a P8.5

Cumple **todos** los gates pre-registrados:

- Retorno neto > 0 ✓ (+20.87%).
- Sharpe anual ≥ 0.5 ✓ (0.94).
- Max drawdown < 15% ✓ (13.01%).
- ≥ 55% días funding positivo ✓ (71.8%).
- 0 días de margin call y sin liquidación ✓ (margen mínimo 1.201, muy por encima del 0.20 inicial).

La sensibilidad intrabar (perp high + spot low) da **0 brechas** de margen de
mantenimiento, así que tampoco cambiaría el veredicto.

## Hallazgos clave (leer antes de P8.5)

1. **El rebalanceo corrige exactamente lo que fallaba.** DD 22.85% → 13.01% y
   355 margin calls → 0, manteniendo el margen en ~1.25x equity (target 20% × 4).
   La hipótesis queda confirmada: el notional fijo era la causa del drift de
   apalancamiento, no un problema del carry en sí.
2. **El +434% anterior era drift de apalancamiento, no edge real.** Al fijar el
   notional a 20% del equity, el retorno "honesto" es **+20.87% (~3.1% CAGR,
   Sharpe 0.94)**. El funding total cae de $43.7k a $3.2k porque ya no se deja
   crecer el notional con el precio. La versión sin rebalanceo era un carry con
   apalancamiento creciente no financiable (355 margin calls en un exchange real
   exigirían colateral que el modelo no aportaba).
3. **Cola negativa material.** Skew −37.6 y kurtosis 1657, dominados por un solo
   día de −7.66% (evento de estrés de funding/basis). El DD 13% es básicamente
   ese evento. Es el perfil clásico de "carry positivo la mayoría de los días,
   con días raros de funding fuertemente negativo". El gate DD < 15% pasa pero
   **por poco**; conviene monitorearlo en el forward paper.
4. **Frecuencia operativa alta.** 1923 trades de rebalanceo en 2256 días
   (~0.85/día sobre 4 símbolos). El costo es modesto ($561 total), pero implica
   rebalanceo casi diario: en live exige automatización y disciplina de fees.
5. **Bandas y variantes quedan fuera de alcance por ficha.** Banda 0%, cap
   asimétrico solo-trim, timing por funding o modelos de fills maker son fichas
   nuevas, no se optimizaron después de ver el resultado.

## Próximo paso

**P8.5**: paper forward del carry con `CarryPaperVenue` + `reconcile_carry.py`
(dos precios spot/perp y funding 8h, tarea programada). No live directo. Antes
de iniciarlo conviene decidir la frecuencia exacta de rebalanceo del paper venue
(diario, como el modelo) y su presupuesto de costos.

## Límites

- Rebalanceo diario al cierre; banda 5% deja derivar el notional hasta ~5% entre
  rebalanceos.
- Marcas diarias al cierre (sensibilidad intrabar high/low incluida, sin
  liquidaciones intrabar en el primario).
- Margen cruzado con spot como colateral; sin Portfolio Margin, sin interés de
  colateral ni transferencias de margen.
- Funding sobre cierre perp previo; sin basis de futuros trimestrales.
- 4 símbolos únicos; sin impacto ni límites de tamaño.
