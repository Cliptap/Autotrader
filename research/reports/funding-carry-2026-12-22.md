# Carry de funding delta-neutral (modelo simplificado) — 2026-12-22

Ficha pre-registrada: [`carry-funding-2026-12-22.md`](../hypotheses/carry-funding-2026-12-22.md)

## Configuración

| Parámetro | Valor |
| --- | --- |
| Universo | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT (perpetuos USDT) |
| Datos | funding 8h Binance Vision 2020-08 → 2026-11-30 |
| Rango | 2020-09-22 → 2026-11-30 (2261 días) |
| Posición | spot long + perp short mismo notional, 25% del equity inicial por símbolo |
| Costos | 0.15% entrada + 0.15% salida del notional por símbolo |
| Rebalanceo | ninguno; flujos de funding a cash |
| Trial | `t-b756ec05`, veredicto `candidate` |

## Resultados

| Métrica | Valor |
| --- | --- |
| Retorno neto total | **+35.41%** |
| Equity final | $13,541.49 |
| Sharpe anual | **2.66** |
| Max drawdown | **9.54%** |
| Días con funding positivo | 72.1% |
| Win rate diario | 72.0% |
| Fees entrada / salida | $15.00 / $15.00 |
| Funding total cobrado | $3,571.49 |

Suma de tasas de funding por símbolo (sobre todo el rango): BTC +67.59%,
ETH +74.28%, SOL +1.71%, BNB −0.73%.

## Veredicto: **CANDIDATO (`candidate`)**

Cumple todos los gates pre-registrados: neto > 0, Sharpe 2.66 ≥ 0.5, DD 9.54%
< 15%, 72.1% de días con funding positivo ≥ 55%. El carry siempre-invertido es
un frente de ingresos chicos y frecuentes prometedor, con perfil muy distinto al
trend/mean-reversion (baja correlación con la dirección).

## Advertencia crítica antes de avanzar

Este resultado es un **techo optimista**: asume delta perfecto (spot y perp al
mismo precio, basis 0), sin margen, sin liquidación, sin riesgo de contraparte,
sin slippage en dos patas y sin compounding. Antes de paper o real hace falta:

1. descargar precios de perpetuos (no solo spot) y modelar basis y liquidación;
2. fees reales por pata con tiers/maker, y slippage;
3. módulo de research long/short spot+perp con datos de margen y collaterals;
4. paper forward del módulo con reconciliación de dos venues/patas.

No se modifica `trader.py` ni se agrega al pipeline live hasta completar esos
pasos.
