# Ficha de hipótesis — Stop loss dinámico sobre TSMOM combinado (2026-12-30)

Escrita antes de correr. Primer estudio de **gestión de salidas por stop** en la
familia TSMOM crypto; hasta ahora el research no modelaba stops (solo la señal
decidía salir) mientras el paper de `trader.py` usa stop fijo 8% / objetivo
16%. Aquí aislamos el efecto del stop sobre la estrategia combinada ya
validada (overlay + funding, `t-3eac3b52`).

## Idea y racional

El stop fijo de 8% desde la entrada corta tendencias en ruido normal; un stop
**dinámico** (trailing por porcentaje o Chandelier ATR) debería dejar correr
las tendencias y cortar solo cuando el precio retrocede más de lo normal para
su volatilidad. Hipótesis: un stop dinámico puede reducir el drawdown sin
sacrificar (o mejorando) el Sharpe del TSMOM combinado.

## Datos y base

- Binance spot 1d BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT; funding 8h Binance
  (`data/history/funding/`); 2020-09-22 → 2026-12-20.
- Estrategia base: TSMOM combinado `t-3eac3b52`: Donchian 20/40/80, overlay de
  cartera vol target 10% (covarianza 30d, cap 0.5 por activo, total ≤1.0),
  filtro funding >0.0003 → peso ×0.5.
- Costos: fee 0.10% + slippage 0.05% por lado; rebalanceo con umbral 2% del
  equity; sin take-profit, long-only spot.

## Regla fija

| Elemento | Valor |
| --- | --- |
| Ejecución de señal | misma del motor: pesos al cierre D, ejecución a la apertura D+1 |
| **Baseline** | **sin stop** (referencia validada `t-3eac3b52`: Sharpe 1.24, DD 3.82%, ret +40.50%) |
| **Variante primaria** | **Chandelier ATR trailing**: `stop_t = highest_high_since_entry − 3 × ATR14(t)`; dispara si `close_t ≤ stop_t`; ATR14 = media simple de true ranges (14d, incluye día t); `highest_high` incluye el día de entrada |
| Variante referencia 1 | stop fijo: `entry_avg × (1 − 8%)` |
| Variante referencia 2 | trailing porcentual: `highest_close_since_entry × (1 − 8%)` |
| Trigger | al cierre diario contra el cierre; si se cumple, venta total a la apertura siguiente |
| Re-entrada tras stop | el símbolo queda bloqueado (peso 0) hasta que el peso crudo de la señal TSMOM vuelva a 0; desde ahí puede reentrar con una nueva señal |
| Rebalanceo entre stops | igual al motor (umbral 2%); una venta forzada por stop se ejecuta completa aunque el delta quede por debajo del umbral |
| Tamaño/costos | los de la estrategia base; sin funding como costo (spot) |

## Veredicto (antes de correr)

Cada variante de stop se registra como trial en la familia
`tsmom_crypto_1d` (misma familia: tema/activo/intervalo; el DSR descuenta los
trials previos de la familia). Candidata solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95 (familia `tsmom_crypto_1d`).
- **Domina al baseline combinado**: Sharpe neto ≥ **1.24** y max drawdown ≤ **3.82%** (mismos números de `t-3eac3b52`).

Si ninguna variante cumple todo → `reject`: no se adopta stop dinámico en
paper/live. No se optimizan `ATR window`, multiplicador, porcentaje ni regla de
re-entrada después de ver el resultado; combinaciones nuevas (take-profit,
stop por funding, cooldown fijo, intrabar) son fichas nuevas.

## Límites

- Stops chequeados al cierre y ejecutados a la apertura siguiente: no capturan
  gaps/intradía; un stop real puede llenarse peor.
- ATR14 SMA simple y highest-high/close desde la entrada; variantes de ATR
  Wilder, low/high, time-stop quedan fuera.
- Interacción con el rebalanceo diario del overlay: los pesos cambian a diario;
  el stop actúa sobre la posición neta del símbolo; no modela órdenes stop
  reales en exchange ni slippage de liquidación distinto.
- Se evalúan 4 configuraciones (1 baseline ya registrada + 3 stops) en la misma
  familia; el DSR de familia lo tiene en cuenta.
