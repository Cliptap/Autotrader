# Ficha de hipótesis — Carry de funding con basis, margen y dos patas (2026-12-22)

Escrita antes de correr. Reemplaza el modelo simplificado `t-b756ec05` que
asumía basis 0 y no modelaba margen.

## Idea y racional

El carry delta-neutral (spot long + perp short) cobra funding positivo. El test
simplificado pasó (+35.41%, Sharpe 2.66) pero ignoraba basis, slippage de dos
patas, margen y liquidación. Hipótesis: con precios reales de perpetuos, basis
spot-perp, fees/slippage de las dos patas y un modelo de margen cruzado, el carry
siempre-invertido sigue siendo positivo neto y sobrevive sin liquidación.

## Datos

- Spot 1d Binance Vision BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT (ya en
  `data/history/klines/spot/`).
- Perp UM 1d Binance Vision (`data/history/klines/futures/`) mismos 4 símbolos,
  descargados 2020-08 → 2026-11 con checksum/manifest.
- Funding UM 8h (`data/history/funding/`) mismo rango.
- Rango efectivo: intersección de días comunes spot+perp dentro de
  2020-09-22 → 2026-11-30.
- Funding diario = suma de tasas 8h del día; se acredita usando el cierre perp
  del día anterior (sin lookahead).

## Regla fija

| Parámetro | Valor |
| --- | --- |
| Entrada | apertura del primer día común: spot long + perp short, misma cantidad base |
| Tamaño | 20% del equity inicial de notional perp por símbolo (80% total) |
| Spot fill | open × (1 + 0.02% slippage), fee 0.10% |
| Perp fill | open × (1 − 0.02% slippage), fee 0.05% |
| Funding | short recibe `rate × qty × cierre_perp_previo`; negativo paga |
| Cuenta | margen cruzado: equity = cash + valor spot + PnL no realizado perp short |
| Margen inicial | 20% del notional perp (chequeo al entrar) |
| Margen mantenimiento | 10% del notional perp; si equity < requerimiento al cierre → liquidación de ambas patas con fee 0.5% perp |
| Rebalanceo | ninguno (qty fija); sin funding el primer día |
| Salida | cierre del último día: vender spot y recomprar perp con slippage+fee |
| Costos | sin funding como costo aparte; sin impuestos |

## Veredicto (antes de correr)

Candidato a paper del módulo de dos patas solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- ≥ 55% de los días con dato de funding tienen flujo positivo.
- Sin evento de liquidación y sin días de margin call (`equity < margen inicial`).

Si falla cualquiera → `reject` registrado como trial. No se optimizan allocation,
márgenes ni fees después de ver el resultado. Variantes (apalancamiento, timing
por funding, cobertura de basis) son fichas nuevas.

## Límites

- Marcas diarias al cierre; no detecta liquidaciones intrabar (usar high/low
  sería una variante más conservadora).
- Cuenta de margen cruzado con spot como colateral; en un exchange real puede
  requerir Portfolio Margin o cuentas separadas. Sin transferencias de margen,
  sin tasa de interés del colateral.
- Funding usa cierre previo (aproximación); sin basis de futuros trimestrales.
- Sin deslizamiento por impacto ni límites de tamaño; 4 símbolos únicos.
- El paper venue `carry_venue.py` y `reconcile_carry.py` implementan las dos
  patas y la reconciliación; no hay ejecución real conectada.
