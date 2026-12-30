# Ficha de hipótesis — TSMOM combinado con universo ampliado a 12 spot (2026-12-30)

Escrita antes de correr. Línea 1 de investigación paralela mientras se espera
el fondeo del piloto micro de $100.

## Idea y racional

El TSMOM combinado validado (`t-3eac3b52`) opera solo BTC, ETH, SOL y BNB. Con
cuatro activos, la cartera depende de pocas tendencias y el drawdown de 3.82%
puede venir de concentración. Ampliar el universo a 12 pares spot líquidos con
la **misma** señal, overlay de volatilidad, filtro de funding y costos debería
diversificar el riesgo entre más tendencias y reducir el drawdown sin sacrificar
Sharpe neto. No se cambia ningún parámetro de la estrategia: solo el universo.

## Datos y base

- Binance Vision spot 1d + funding 8h Binance; 2020-09-22 → 2026-12-20
  (recorte común; todos los símbolos tienen 1d desde el inicio).
- Universo ampliado (12): BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT,
  ADAUSDT, DOGEUSDT, DOTUSDT, LINKUSDT, LTCUSDT, BCHUSDT, AVAXUSDT.
- Estrategia base: TSMOM combinado `t-3eac3b52`: Donchian 20/40/80, overlay de
  cartera vol target 10% (covarianza 30d, max_weight 0.5 por activo,
  max_total_weight 1.0), filtro funding >0.0003 → peso ×0.5.
- Costos: fee 0.10% + slippage 0.05% por lado; rebalanceo umbral 2%; sin
  take-profit, long-only spot; ejecución a apertura siguiente.

## Regla fija

| Elemento | Valor |
| --- | --- |
| Baseline | 4 símbolos, mismos datos/rango/params (`t-3eac3b52` recalculado en el mismo script para validar) |
| Variante única | 12 símbolos; **ningún otro cambio** de señal, overlay, funding, umbral, costos ni ejecución |
| Rango | 2020-09-22 → 2026-12-20 |
| Familia | `tsmom_crypto_1d` (misma familia; el DSR descuenta los 29 trials previos) |
| Trial | 1 solo trial nuevo |

## Veredicto (antes de correr)

Candidata solo si cumple **todo**:

- Retorno neto total > 0.
- Sharpe anual neto ≥ 0.5.
- Max drawdown < 15%.
- DSR ≥ 0.95 con `N = 29 previos + 1 = 30` y varianza de la familia.
- **Domina al baseline de 4 símbolos**: Sharpe neto ≥ 1.24 y max drawdown
  ≤ 3.82% (mismos números de `t-3eac3b52`).

Si no cumple todo → `reject`: no se adopta el universo de 12 en paper/live y no
se prueban subconjuntos ni pesos alternativos después de ver el resultado. Una
selección distinta de símbolos o un esquema de pesos por activo es ficha nueva.

## Límites

- Sesgo de supervivencia: son los 12 pares spot líquidos con historia 1d común
  desde 2020-09; activos deslistados o listados después (ARB, HYPE) quedan fuera.
- Los datos de funding terminan 2026-11-30; desde esa fecha el filtro de funding
  no aplica (igual que el baseline).
- Sin costos de impacto ni límites de liquidez por símbolo; todos los activos
  asumen llenado al open±slippage.
- El overlay de covarianza 30d con 12 activos puede volverse inestable en
  ventanas cortas; si pasa, se reporta como limitación, no se ajusta a mano.
