# Carry de funding con basis, margen y dos patas — 2026-12-22

Ficha pre-registrada: [`carry-funding-basis-2026-12-22.md`](../hypotheses/carry-funding-basis-2026-12-22.md)

## Configuración

| Parámetro | Valor |
| --- | --- |
| Universo | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT |
| Datos | spot 1d + perp UM 1d Binance Vision + funding 8h |
| Rango | 2020-09-22 → 2026-11-30 (2256 días comunes) |
| Entrada | apertura del primer día común, spot long + perp short misma qty base |
| Tamaño | 20% del equity inicial de notional perp por símbolo (80% total) |
| Costos | spot fee 0.10% + slippage 0.02%; perp fee 0.05% + slippage 0.02%; sin fee de funding |
| Margen | cruzado: equity = cash + spot + PnL perp short; inicial 20%; mantenimiento 10% |
| Liquidación | si cierre del día deja equity < mantenimiento: cierre ambas patas + fee 0.5% perp |
| Trial | `t-9dc52bda` (`reject`) |

## Resultados

| Métrica | Valor |
| --- | --- |
| Retorno neto total | **+434.62%** |
| Equity final | $53,462.16 |
| Sharpe anual | **3.95** |
| Max drawdown | **22.85%** |
| Días con funding positivo | 67.5% |
| Win rate diario | 60.1% |
| Funding total cobrado | $43,712.62 |
| Fees entrada / salida | $12.00 / $182.87 |
| Margen mínimo (equity / notional perp) | **0.119** |
| Días con margin call (equity < margen inicial) | **355** |
| Liquidado | No |

Referencia del modelo simplificado anterior (`t-b756ec05`, sin basis/margen y
notional fijo): +35.41%, Sharpe 2.66, DD 9.54%. El modelo con basis/margen real
multiplica el retorno porque la qty base fija hace crecer el notional con el
precio (y por ende el funding en USD), pero también la exposición/margen.

## Veredicto: **RECHAZADO (`reject`)**

Cumple retorno neto >0 y Sharpe ≥0.5 y no liquida, pero **falla dos gates
pre-registrados**:

- Max drawdown 22.85% ≥ 15%.
- 355 días de margin call (equity < margen inicial 20%; mínimo 0.119), y la
  ficha exigía `margin_call_days == 0`.

Aunque el carry con precios reales es prometedor en retorno, la posición fija
sin rebalanceo deja crecer el notional perp frente al equity y viola el margen
inicial en muchos días; en un exchange real exigiría aportar colateral o
reducir posición. No se promueve a paper/live.

## Hallazgos y próximos pasos

- Hay que probar una variante con **rebalanceo de notional** (objetivo 20% del
  equity actual por símbolo) o **cap de notional/leverage** y medir cuánto
  funding se sacrifica frente a DD/margin calls. Nueva ficha/trial.
- `carry_venue.py` implementa el paper venue de dos patas con margen y
  liquidación; `scripts/reconcile_carry.py` la reconciliación de dos patas.
  No se conecta ejecución real.
- Límites: marcas diarias, sin intrabar, margen cruzado con spot como colateral,
  funding sobre cierre perp previo.
