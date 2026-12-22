# Ficha de hipótesis — Carry de funding delta-neutral (2026-12-22)

Escrita antes de correr el backtest. Continúa la línea “varios frentes / muchos
cobros chicos”: en vez de pelear por ticks, cobrar la prima de funding de
perpetuos manteniendo spot long + perp short.

## Idea y racional

Si el funding de perpetuos es positivo, los longs pagan a los shorts cada 8 h.
Una posición delta-neutral (spot long + perp short del mismo notional) elimina
la dirección y cobra ese flujo. Es un ingreso chico y frecuente, con riesgo de
régimen (funding negativo), costo de entrar/salir y riesgo operativo de margen.
Primera prueba: **siempre invertido** en los 4 perpetuos líquidos para medir el
techo del carry sin timing; si ni siquiera así paga costos, no hay módulo que
construir.

## Datos

- Funding perpetuo USDT de Binance Vision: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT,
  eventos cada 8 h, 2020-08 → 2026-11-30 (descargados/verificados al 2026-12-22).
- Rango de prueba: 2020-09-22 → 2026-11-30 (días con funding).
- Precio spot 1d disponible en `data/history`, pero el PnL delta-neutral no
  depende del precio: se asume spot y perp se mueven igual (basis 0) y no hay
  liquidación por margen. Se documenta como supuesto fuerte.

## Regla fija

| Parámetro | Valor |
| --- | --- |
| Universo | 4 símbolos (BTC, ETH, SOL, BNB) |
| Asignación | 25% del equity inicial ($2.500) de notional por símbolo; sin rebalanceo |
| Posición | spot long + perp short del mismo notional (delta-neutral) |
| Funding | cada evento diario suma `rate × notional`; rate > 0 cobra el short, rate < 0 paga |
| Costos entrada | 0.15% del notional por símbolo (spot taker 0.10% + perp taker 0.05%) |
| Costos salida | 0.15% del notional por símbolo al final del rango |
| Capital inicial | $10,000; sin apalancamiento adicional |
| Rebalanceo | ninguno (notional fijo); los flujos de funding quedan en cash |

## Veredicto (antes de correr)

Candidato a un módulo de ejecución long/short spot+perp si cumple **todo**:

- Retorno neto total > 0 tras fees de entrada y salida.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- Al menos 55% de los días de funding con flujo positivo.

Si falla cualquiera → `reject` y se registra el trial. Variantes con timing por
funding trailing, umbrales o maker fees son fichas nuevas; no se optimizan acá.

## Límites

- No modela basis spot-perp, margen, liquidación, ni costo de oportunidad del
  colateral; asume delta perfecto y sin riesgo de contraparte.
- Fees taker fijos; sin tiers VIP/maker; sin slippage de las dos patas.
- Sin compounding ni rebalanceo; 4 símbolos únicamente.
- Si el carry pasa, el siguiente paso es un backtest de dos patas con precios
  perp reales y luego un paper del módulo, nunca live directo.
