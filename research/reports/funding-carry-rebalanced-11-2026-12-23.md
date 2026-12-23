# Carry de funding rebalanceado con 11 perpetuos (P8.7) — 2026-12-23

Ficha pre-registrada: [`carry-rebalanced-11-2026-12-23.md`](../hypotheses/carry-rebalanced-11-2026-12-23.md)
Trial: `t-72368609` (`candidate`)

## Configuración

| Parámetro | Valor |
| --- | --- |
| Universo | **11 perpetuos**: BTC, ETH, SOL, BNB, ADA, BCH, DOGE, DOT, LINK, LTC, XRP (USDT) |
| Datos | spot 1d + perp UM 1d + funding 8h Binance Vision, 2020-09-22 → 2026-11-30 (2256 días comunes; 2256/2256 con funding) |
| Entrada | apertura primer día común, spot long + perp short misma cantidad base |
| Tamaño | **80% del equity de gross total repartido en partes iguales: 80%/11 ≈ 7.2727% por símbolo** |
| Costos | spot fee 0.10% + slippage 0.02%; perp fee 0.05% + slippage 0.02%; rebalanceo con mismos costos |
| Margen | cruzado; inicial 20% y mantenimiento 10% del notional perp; liquidación con fee 0.5% perp |
| Rebalanceo | diario al cierre, objetivo 80%/11 del equity actual por símbolo, simétrico, banda 5% |
| Salida | cierre del último día con slippage+fee |

Único cambio vs `t-15378682` (P8.4): universo 4 → 11 y reparto del mismo gross 80%
(antes 4 × 20%, ahora 11 × 7.27%).

## Resultados

| Métrica | 4 símbolos (`t-15378682`) | **11 símbolos (`t-72368609`)** |
| --- | --- | --- |
| Retorno neto total | +20.87% | **+40.67%** |
| Equity final | $12,086.83 | **$14,067.07** |
| CAGR | — | **5.68%** |
| Volatilidad anual | — | **1.67%** |
| Sharpe anual | 0.94 | **3.32** |
| Max drawdown | 13.01% | **6.41%** |
| Días con funding positivo | 71.8% | **73.0%** |
| Win rate diario | 61.7% | 61.6% |
| Funding total cobrado | $3,185.58 | **$5,259.68** |
| Fees entrada + salida | $12.00 + $14.73 | $12.01 + $17.13 |
| Trades / fees de rebalanceo | 1923 / $561.43 | 5994 / $740.29 |
| Margen mínimo (equity / notional perp) | 1.201 | 1.207 |
| Días con margin call | 0 | **0** |
| Liquidado | No | No |
| Skew / kurtosis | −37.6 / 1657 | **−14.4 / 522.5** |
| Brechas intrabar (high/low) | 0 | **0** |

## Veredicto: **CANDIDATO (`candidate`)** → ampliación para P8.5

Cumple todos los gates y **mejora al candidato vigente** en Sharpe (3.32 vs 0.94)
y en max drawdown (6.41% vs 13.01%), con el mismo gross (80%) y la misma regla.

## Hallazgos

1. **La diversificación funcionó como se esperaba.** El funding total subió 65%
   ($3.19k → $5.26k) con el mismo capital y gross, y el drawdown cayó a la mitad
   (13.0% → 6.4%). Al repartir el 80% entre 11 símbolos, el evento de funding
   adverso de un símbolo pesa ~7.3% del gross en vez de 20%.
2. **La cola se redujo** (skew −37.6 → −14.4; kurtosis 1657 → 522). El peor día
   agregado de funding fue 2022-11-10 (FTX, tasa promedio −1.67% entre los 11),
   pero el impacto al 7.27%/símbolo es ~1.3% del equity, no el −7.66% que pegó
   en el carry de 4.
3. **El retorno extra viene del funding de alts**: sumas de tasas 2020-2026:
   LINK 86%, LTC 82%, XRP 78%, DOGE 76%, ETH 74%, ADA 73%, BTC 68%, DOT 43%,
   BCH 15%, SOL 1.7%, BNB −0.7%. El 4-símbolos dependía de ETH/BTC y arrastraba
   SOL/BNB; el 11-símbolos captura el carry alto de alts y lo diversifica.
4. **El rebalanceo diario es más activo**: 5994 trades y $740 de fees (vs 1923 /
   $561), pero sobre $5,260 de funding sigue siendo ~14% del funding cobrado.
5. **Cuidado con la capacidad y el modelo**: los alts tienen menor liquidez,
   funding más volátil y mayor riesgo de basis/short-squeeze en eventos de estrés;
   el modelo usa marcas diarias al cierre, margen cruzado con spot como colateral
   y no modela impacto ni funding intrabar. La sensibilidad high/low da 0 brechas.

## Próximo paso

- **P8.5 sigue corriendo con 4 pares** (no se cambia el forward en curso sin
  decisión). La ampliación `t-72368609` queda candidata para una variante de
  paper (P8.5-bis) con 11 pares y el mismo gross 80%: extender `carry_trader.py`
  para aceptar la lista de símbolos y repartir el gross; registrar el nuevo
  estado en `state/carry_paper_11.json` para comparar curvas contra el de 4.
- Límite de capacidad a documentar antes de escalar capital: liquidez de perps
  de alts y slippage real en 11 patas simultáneas.

## Límites

- Marcas diarias al cierre; sin liquidaciones intrabar (sensibilidad high/low
  como peor caso, 0 brechas).
- Margen cruzado con spot como colateral; sin Portfolio Margin ni interés del
  colateral; sin transferencias de margen.
- Funding sobre cierre perp previo (aproximación); sin basis de futuros
  trimestrales; sin impacto ni límites de tamaño.
- Selección de universo ex-ante por liquidez e historia desde 2020-09; ARB y HYPE
  excluidos por historia corta. El trial suma a la familia DSR de carry.
