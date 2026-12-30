# Stop loss dinámico sobre TSMOM combinado — P10.7 — 2026-12-30

Ficha pre-registrada: [`tsmom-combined-dynamic-stop-2026-12-30.md`](../hypotheses/tsmom-combined-dynamic-stop-2026-12-30.md)
Trials: `t-d6737f6f` (fixed 8%), `t-f6078bd5` (trailing 8%), `t-9b9c6724` (ATR14×3) — todos `reject`, familia `tsmom_crypto_1d`
Baseline validado: `t-3eac3b52` (TSMOM combinado sin stop)

## Configuración

| Elemento | Valor |
| --- | --- |
| Estrategia base | TSMOM combinado: Donchian 20/40/80 + overlay de cartera vol target 10% + filtro funding >0.0003 → ×0.5 |
| Universo / rango | BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT spot 1d; 2020-09-22 → 2026-12-20 (2281 barras) |
| Costos | fee 0.10% + slippage 0.05% por lado; rebalanceo umbral 2%; next-open |
| Baseline | sin stop: ret +40.50%, Sharpe 1.24, DD 3.82% |
| Variantes evaluadas | stop fijo 8% (entrada promedio), trailing 8% (cierre máximo), Chandelier ATR14×3 (high máximo − 3×ATR) |
| Trigger / ejecución | cierre diario contra el cierre; venta total a la apertura siguiente; bloqueado hasta que la señal cruda vuelva a 0 |
| Validación del simulador | `no-stop` replica el motor exactamente (diff máxima 7.28e-12) |

## Resultados

| Variante | Retorno | Sharpe | Max DD | Trades | Stops | DSR (N=26 previos) | Veredicto |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Baseline `t-3eac3b52` (sin stop) | +40.50% | 1.24 | 3.82% | 825 | 0 | — | referencia |
| Stop fijo 8% `t-d6737f6f` | +40.50% | 1.24 | 3.82% | 825 | 9 | 0.964 | reject |
| Trailing 8% `t-f6078bd5` | +40.27% | 1.24 | 3.82% | 828 | 3 | 0.963 | reject |
| Chandelier ATR14×3 `t-9b9c6724` | +40.21% | 1.24 | 3.82% | 828 | 1 | 0.962 | reject |

Las tres variantes pasan los gates base (retorno > 0, Sharpe ≥ 0.5, DD < 15%,
DSR ≥ 0.95) pero **no dominan al baseline** (Sharpe ≥ 1.24 y DD ≤ 3.82%). Al no
cumplirse el gate de dominancia pre-registrado, las tres se rechazan.

## Hallazgos

1. **Los stops casi nunca se disparan**: 9 eventos con stop fijo, 3 con trailing
   y 1 con Chandelier en 6.2 años y 4 activos. La salida Donchian de la propia
   señal ya corta la posición antes de que el stop tenga oportunidad de actuar.
   El stop es redundante con la señal de tendencia en este diseño.
2. **No mejora el drawdown**: los tres conservan exactamente el DD del baseline
   (3.82%). El máximo drawdown ocurre a nivel de cartera por la exposición
   simultánea/rebalanceo, no por una posición individual que un stop de activo
   pudiera recortar.
3. **Costo y retorno**: trailing y ATR pierden 0.23–0.32 pp de retorno por ventas
   forzadas y reentradas; el Sharpe queda esencialmente igual (1.24).
4. **Implicación operativa**: el stop fijo 8% / objetivo 16% del piloto micro
   P10.6 no parece ser el motor del resultado; es una red de seguridad de cola.
   No se cambia el piloto ni se agrega stop dinámico a paper/live.
5. **No re-tunear**: no se optimizan ventana ATR, multiplicador, porcentaje ni
   regla de re-entrada. Cualquier combinación nueva (stop por funding, cooldown,
   stop intradía con libro real) requiere ficha nueva.

## Límites

- Stops al cierre y ejecución a la apertura siguiente; no modelan stops
  intrabarra ni gaps adversos.
- ATR14 es media simple de true ranges (incluye el día); high máximo incluye el
  día de entrada.
- La regla de bloqueo tras stop hasta que el peso crudo vuelva a 0 es fija y
  pre-registrada; no se probó una re-entrada más agresiva.
- No se modelan órdenes stop reales en exchange; el costo de una liquidación
  forzada podría ser mayor en mercado real.
