# Ficha de hipótesis — P6.1 consenso de agentes (Alpha Bazaar)

Fecha de ficha: 2026-12-21. Escrita **antes** de correr el backtest.

## Idea y racional

Si varios agentes distintos publican una compra sobre el mismo ticker en una
ventana corta, esa información puede tener valor predictivo de corto plazo
(difusión lenta de información, atención compartida). La literatura de copy
trading muestra lo contrario en promedio y el consenso de multitudes suele
fallar después de costos. La hipótesis se testea como **señal filtrada** (sin
auto-copy): si el consenso no supera a un benchmark pasivo neto de costos, se
rechaza.

Fuente evaluada: **Alpha Bazaar** (`data/decisions.jsonl`), el único feed
integrado con decisiones fechadas, ticker y lado durante ≥ 2 semanas
(2026-10-14 → 2026-12-18, 48 fechas de decisión, 426 decisiones accionables).
Los otros cuatro feeds solo tienen snapshots del 2026-12-21 y quedan para el
forward multi-feed cuando haya ≥ 2 semanas de `stored_at`.

## Datos

- Decisiones: Alpha Bazaar público, filas con `ticker` y acción `BUY`/`SHORT`
  (`SELL` se mapea a venta). Se ignoran filas `NONE` y sin ticker.
- Fecha de disponibilidad: fecha UTC de `created_at` (o `date`). Una decisión
  del día D se considera visible al cierre D; el fill ocurre en la apertura de
  D+1 (semántica del engine).
- Precios: barras diarias ajustadas (factor `adjclose/close`) de Yahoo Finance
  para los tickers que generan al menos una señal de consenso y para SPY como
  benchmark, desde 2026-10-14 hasta la fecha de corrida.
- Sin lookahead: en cada barra D solo cuentan decisiones con fecha ≤ D.

## Reglas (parámetros fijos)

| Parámetro | Valor fijo |
| --- | --- |
| Ventana de consenso | 5 días calendario terminando en D (`D-4..D`) |
| Agentes elegibles | Todos los agentes distintos del dataset (casa + agentes) |
| Señal de compra | ≥ 2 agentes distintos con BUY y `BUY > SHORT` en la ventana |
| Ranking si hay más de 5 señales | `(BUY - SHORT)` desc, `BUY` desc, ticker asc |
| Cartera | Hasta 5 tickers, peso fijo 20% cada uno, resto cash |
| Rebalanceo | Diario en la apertura siguiente si cambia el objetivo (umbral 0.1%) |
| Salida | La señal deja de estar activa (ventana vencida o SHORT la invalida) |
| Solo largos | Los SHORT no se operan; solo invalidan señales |
| Python/ejecución | `research.strategies.consensus.AgentConsensus` + `research.engine` |

## Costos

| Concepto | Supuesto |
| --- | --- |
| Fee | 0.05% por lado |
| Slippage | 0.05% por lado |
| Total ida y vuelta | ~0.20% |
| Datos | Yahoo Finance diario ajustado; sin intrabar ni spreads por ticker |

## Criterio de veredicto (antes de correr)

- **Muestra insuficiente** (`insufficient_sample`): si hay < 30 ventas cerradas
  o el rango evaluado es < 4 semanas. No se promueve.
- **Rechazo** (`reject`): con muestra suficiente, si el retorno neto total ≤
  SPY buy-and-hold, o Sharpe neto ≤ SPY, o max drawdown ≥ 15%, o DSR < 0.95.
- **Promoción a paper forward** (`promote_paper`): solo si con muestra
  suficiente supera a SPY en retorno y Sharpe, max DD < 15% y DSR ≥ 0.95.
  Nunca implica auto-copy ni ejecución real.

No se corre barrido de parámetros en esta ficha: una corrida, un trial. Cualquier
variante posterior es una hipótesis nueva y se registra como otro trial.

## Límites conocidos

- 48 días de decisiones y ~33–38 tickers candidatos: muestra corta y un solo
  régimen de mercado; resultados anualizados son ruido.
- Es una sola fuente (Alpha Bazaar) y puede sesgarse por el diseño del league
  (los modelos de `model_league` comparten prompt/noticias).
- Yahoo Finance no es un feed point-in-time auditado; es un benchmark razonable
  para una evaluación preliminar.
- No modela borrow, shorts, liquidez por ticker, ni subastas; fills al open con
  slippage fijo.
- El resultado no promueve capital real ni automatiza copia.
