# Ficha de hipótesis — Reversión a la media intradía (1h/5m) — 2026-12-22

Escrita antes de correr los backtests. Continúa la línea “varios frentes, muchos
resultados chicos” pero con disciplina de costos: si el edge bruto no supera el
round-trip, se rechaza.

## Idea y racional

Tras una caída abrupta de corto plazo (cierre ≤ media − k desvíos estándar), el
precio suele rebotar hacia la media en cripto líquido intradía. Un sistema
long-only de reversión a la media con salida al volver a la media, stop y
objetivo acotados puede generar muchas operaciones pequeñas. La duda central es
si ese rebote sobrevive a fees + slippage (30 bps round-trip en taker) y a la
cola de un stop. Se evalúa también un escenario maker optimista para medir
cuánto costaría la ejecución pasiva; no se usa para aprobar.

## Datos

- **Primaria 1h**: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, klines 1h Binance Vision
  2024-01-01 → 2026-12-20 (26,040 barras por activo).
- **Secundaria 5m**: BTCUSDT, ETHUSDT, SOLUSDT, ARBUSDT, 5m Binance Vision
  2026-05-01 → 2026-12-21 (67,680 barras por activo). HYPE se excluye de la
  primaria 5m porque su listing empieza 2026-09-24.
- Costos primarios **taker** (base): fee 0.10% + slippage 0.05% por lado =
  0.30% ida y vuelta. Escenario **maker optimista** solo diagnóstico: fee 0.02%
  + slippage 0.02% por lado = 0.08% ida y vuelta (asume fills pasivos; requiere
  modelo de fills/cola que hoy no existe).
- Sin funding; capital $10,000; rebalanceo engine con umbral 2% (para targets
  0.25 de peso el umbral es chico).

## Regla fija (primaria)

| Parámetro | Valor primario |
| --- | --- |
| Indicador | z-score de close vs media/desvío poblacional de 48 barras |
| Entrada | z ≤ −2.0 (señal al cierre, fill en apertura siguiente) |
| Salida | z ≥ 0.0, o stop 2.0%, o target 4.0% (=2×stop), o 48 barras en posición |
| Peso | `min(1/N, 0.5)` por símbolo activo (N=4 ⇒ 25% cada uno) |
| Stop/target sobre | precio de apertura de la barra de fill (sin slippage para el gatillo) |
| R:R configurado | 2:1 (target 4% / stop 2%) |
| Costos | taker 0.30% ida y vuelta; sin funding |

La salida por volver a la media puede ocurrir antes del target; el precio de
salida real es la apertura siguiente del engine.

### Grilla de sensibilidad pre-registrada (1h, taker)

`entry_z ∈ {1.5, 2.0, 2.5}` × `stop ∈ {1.5%, 2.0%, 3.0%}` con
`target = 2 × stop` (brackets 1.5/3, 2/4, 3/6). Resto de parámetros fijo.
9 configuraciones; todas se registran como trials y se reportan PBO/DSR y
win-rate por operación cerrada. La primaria es `entry_z=2.0, stop=2%`.

### Secundaria 5m

Mismos parámetros primarios (window 48 barras = 4 h; max_hold 48 = 4 h) sobre
4 activos, taker. Se registra trial separado; no modifica el veredicto de la
primaria.

## Veredicto (antes de correr)

- `insufficient_sample` si la primaria tiene < 30 round-trips cerrados.
- **Pasa** solo si, en la primaria 1h con costos taker:
  - Sharpe anual neto ≥ 1.0,
  - max drawdown < 15%,
  - DSR ≥ 0.95 con el registro de trials (global; y se reporta DSR de familia),
  - y win rate de round-trips > 50% con profit factor > 1.2.
- Si falla cualquiera → `reject`. El escenario maker optimista y la grilla son
  diagnóstico; si el taker falla, no se promueve aunque maker dé positivo.
- No se optimizan parámetros después de ver resultados. Variantes posteriores
  (pairs, RSI, maker con libro) son fichas nuevas.

## Límites

- 1h: 2024-2026 (un ciclo); 5m: 7,5 meses y sin HYPE.
- Modelo de fills del engine: market al open siguiente con slippage fijo; sin
  spread ni cola; el maker optimista no modela fills ni adverse selection.
- Sin funding ni borrow; long-only spot (no shorts).
- La regla de riesgo vigente exige R:R ≥ 2 en el bracket configurado; la salida
  por media puede acortar ganancias y reducir el R:R realizado.
