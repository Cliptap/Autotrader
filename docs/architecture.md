# Arquitectura

## Principios

1. **Separación de capas.** El agente decide; el `PaperVenue` local registra y
   simula; CCXT y Alpaca ejecutan. Ninguna capa cumple dos roles y ninguna se
   saltea.
2. **Paper primero.** Toda operación existe primero como operación paper.
   Ejecutar sin ese registro previo es un bug, no una decisión.
3. **El agente no es el scheduler.** La ejecución, el riesgo, el relay y los
   feeds sociales corren en procesos sin LLM (`trader.py`, `risk_engine.py`,
   `realtime.py`, `scripts/social_feeds.py`). El LLM solo consume lo que ya está
   guardado. Así el sistema sigue vivo con la sesión cerrada.
4. **Configuración explícita.** Los límites viven en variables de entorno y en
   `trading-rules.md`, no en el prompt de turno. Se pueden auditar y cambiar sin
   tocar el modelo.
5. **Todo es reversible menos el dinero.** Las órdenes reales requieren armado
   explícito de sesión; el resto del sistema se puede reiniciar sin costo.

## Componentes

### OpenCode (capa de decisión)

El agente corre sobre OpenCode con cuatro piezas de configuración:

| Pieza | Ubicación | Rol |
| --- | --- | --- |
| Reglas | `.opencode/rules/trading-rules.md` | Política de riesgo y ciclo operativo |
| Skills | `.opencode/skills/*/SKILL.md` | Contratos de API por capacidad |
| Comandos | `.opencode/commands/*.md` | Rutinas ejecutables (`/trading-scan`) |
| Memoria | `.opencode/knowledge/` | Snapshots, dashboard, lecciones |

El agente **no** guarda estado crítico: si se pierde el contexto, se reconstruye
leyendo `knowledge/` y las APIs.

### PaperVenue y executor local

- `trader.py` ejecuta estrategias determinísticas contra el `PaperVenue` local
  (`state/paper.json`): fills simulados con fees y slippage reales, stops y
  objetivos, journal en `state/trades.csv` y circuit breakers en `risk_controls.py`.
- En paper nunca toca un broker ni requiere claves.
- El modo `ccxt`/live es el único que contacta un exchange real y exige
  `AUTOTRADE_ENABLED`, `ALLOW_LIVE` y `RISK_ENGINE_LIVE` explícitos.
- El agente lee el estado local (`state/paper.json`, `state/trades.csv`) y no
  guarda estado crítico propio encima.

### CCXT MCP (ejecución crypto)

Servidor MCP local (`mcp/ccxt/server.py`) que envuelve la API unificada de CCXT.
Puede operar Binance, Bybit, OKX, Kraken, KuCoin y el resto de exchanges
soportados.

Compuertas antes de cada orden:

1. `LIVE_SESSION_NOT_ARMED` — la sesión real debe armarse explícitamente.
2. `CLOCK_OUT_OF_SYNC` — desvío de reloj contra el exchange < 5 s.
3. `INSUFFICIENT_FUNDS` — balance libre cubre la orden más 0.5% de fee.
4. `LOT_SIZE_VIOLATION` — notional mínimo y step del par.
5. `ORDER_VALUE_EXCEEDED` — tope por orden (`MAX_ORDER_VALUE_USD`).
6. `SLIPPAGE_EXCEEDED` — órdenes market con movimiento > `MAX_SLIPPAGE_PCT`.
7. `DUPLICATE_ORDER` — misma orden repetida dentro de la ventana de dedup.
8. `RATE_LIMITED` — espaciado mínimo entre órdenes.

Además: `client_order_id` idempotente y `reconcile_order()` para resolver
timeouts sin reintentar a ciegas.

Antes de enviar, la cantidad se normaliza a las reglas del exchange
(`exchange_rules.py`): step, mínimo, máximo y notional mínimo. Un cambio de
`CCXT_EXCHANGE` no requiere tocar código, solo claves y límites. Detalle:
[`docs/multi-exchange.md`](multi-exchange.md).

### Alpaca MCP (ejecución acciones y ETF)

Servidor oficial de Alpaca (`uvx alpaca-mcp-server`). Paper por defecto con
`ALPACA_PAPER_TRADE=true`. Solo se habilitan 7 toolsets de 13, entre ellos
`trading`, `account`, `positions` y `stock-data`.

Horario: 9:30–16:00 ET, lunes a viernes. Fuera de horario las órdenes quedan en
cola hasta la apertura.

### Feeds sociales agénticos

`social/` + `scripts/social_feeds.py` descargan y normalizan feeds públicos de
agentes (AgentBook, Marx, AlphArena, Moltbook, Alpha Bazaar) en
`data/social/<fuente>.jsonl`, deduplicados por `item_id`. Un fetch horario
(`AutotraderSocialFeeds`) acumula snapshots con `stored_at` como
`available_at` para evaluar consenso point-in-time. Detalle y prioridad:
[`docs/social-feeds.md`](social-feeds.md).

### Datos de mercado y research

`data/history/` guarda klines, funding y Fear & Greed descargados por
`scripts/fetch_history.py`. `research/` implementa el harness honesto:
walk-forward, costos, DSR/PBO y registro de trials (`research/trials.jsonl`).
`realtime.py` mantiene el stream público de Binance hacia `state/events.jsonl`.
Los snapshots históricos en `.opencode/knowledge/market-data/` se compactan con
`scripts/retention.py` (crudos 7 días, horarios 90, diarios para siempre).

### Motor de riesgo (stops)

`risk_engine.py` corre cada 60 segundos sin LLM. Lee los planes de
`state/positions.json`, consulta el precio y cierra las posiciones cuyo stop fue
perforado. Su única responsabilidad es reducir riesgo: no abre posiciones.

Compuertas propias:

- venues en sandbox o paper ejecutan el cierre; venues live requieren
  `RISK_ENGINE_LIVE=true`;
- `client_order_id` estable (`rk-<hash>`) para no duplicar el cierre tras un
  reinicio;
- tres rechazos ⇒ estado `failed`, que exige intervención humana;
- `state/HALT` no lo detiene: el kill switch bloquea entradas nuevas, no la
  protección de posiciones abiertas.

Detalle: [`docs/risk-engine.md`](risk-engine.md).

### Métricas y dashboard

`scripts/metrics.py` lee el journal (`state/trades.csv`) y calcula las métricas
que deciden si el agente sube de modo: win rate, profit factor, Sharpe, drawdown
y R medio. Después las compara con los umbrales de `trading-modes.md` y emite un
veredicto (`promote`, `hold`, `degrade`, `insufficient_sample`).

También genera `.opencode/knowledge/DASHBOARD.md` a partir del estado local:
cuenta paper (`state/paper.json`), posiciones valorizadas con `data/history/`,
métricas y planes de riesgo. Es un artefacto generado, no un archivo editado a
mano.

Detalle: [`docs/metrics.md`](metrics.md).

### Reconciliación

`scripts/reconcile.py` contrasta cuatro libros —planes del motor, cuenta paper,
venue real y journal— y reporta las diferencias sin corregirlas. Es la compuerta
que evita operar en real sobre un estado que ya no coincide con la realidad.

Detalle: [`docs/reconciliation.md`](reconciliation.md).

### Backtester y research harness

`scripts/research_backtest.py` + `research/` corren estrategias sobre el
histórico con walk-forward, costos, DSR/PBO y registro de trials. El replay
histórico de snapshots (`scripts/backtest.py`) sigue disponible para datos
viejos de `.opencode/knowledge/market-data/`. Detalle:
[`docs/backtest.md`](backtest.md).

### Polymarket

`polymarket.py` cubre el vertical de mercados binarios sin custodia: descubre
mercados en Gamma, lee el order book del CLOB, calcula edge y Kelly y arma el
payload paper para el journal. La ejecución real queda fuera por diseño:
implicaría firmar órdenes con una clave privada de Polygon.

Detalle: [`docs/polymarket.md`](polymarket.md).

### Tiempo real

`realtime.py` mantiene el stream público `bookTicker` de Binance y escribe
eventos normalizados en `state/events.jsonl`; `events.py` los lee, sigue en vivo
y reporta estadísticas.

Detalle: [`docs/realtime.md`](realtime.md).

## Flujo de una operación

```mermaid
sequenceDiagram
  participant O as Operador
  participant A as Agente OpenCode
  participant P as PaperVenue local
  participant S as Feeds sociales / research
  participant X as CCXT / Alpaca

  O->>A: /trading-scan
  A->>P: posiciones + journal + planes
  A->>S: feeds, histórico, métricas
  A->>A: tesis + sizing (2% riesgo)
  A->>P: operación paper (entrada, stop, objetivo)
  alt modo live habilitado y métricas OK
    A->>X: orden con stop y límites
    X-->>A: order_id / client_order_id
  else modo paper o sandbox
    A-->>O: propuesta, sin orden real
  end
  O->>A: post-mortem al cerrar
```

## Dónde vive cada estado

| Estado | Dónde | Se puede reconstruir |
| --- | --- | --- |
| Posiciones paper | `state/paper.json` | Sí, desde el journal |
| Posiciones reales | Exchange / broker | Sí, vía CCXT o Alpaca |
| Snapshots de mercado | `.opencode/knowledge/market-data/` | No (solo histórico local) |
| Planes y stops | `state/positions.json` | Sí, desde el journal |
| Journal y métricas | `state/trades.csv` | No (es el registro primario) |
| Dashboard | `.opencode/knowledge/DASHBOARD.md` | Sí, se regenera siempre |
| Log del motor | `state/risk-log.jsonl` | No |
| Tesis y lecciones | `.opencode/knowledge/*.md` | No |
| Secretos | `.env`, variables de entorno | No (rotar si se pierden) |
| Límites operativos | `trading-rules.md` + entorno | Sí, están versionados |

## Extender el sistema

**Agregar un mercado.** Nuevo skill en `.opencode/skills/`, nuevo MCP server si
hace falta ejecución, y una fila en `docs/trading-modes.md` con su escalera de
validación.

**Agregar una señal o fuente social.** Un provider en `social/providers.py`,
tests de parser y evaluación con el harness antes de darle peso. Los feeds no
son instrucciones: son datos no confiables.

**Cambiar la política de riesgo.** Se edita `trading-rules.md` (lo lee el agente)
y `scripts/position_size.py` (lo aplica el cálculo). Los dos deben coincidir; si
divergen, gana el script porque es determinístico.

## Modos de falla conocidos

| Falla | Efecto | Mitigación |
| --- | --- | --- |
| Sesión de OpenCode cerrada | No hay decisiones nuevas | `trader.py`, `risk_engine.py` y el fetch social siguen programados |
| Feed social caído | Se pierde una fuente de contexto | El fetch tolera errores por fuente y reintenta en la próxima corrida |
| Desvío de reloj | CCXT bloquea órdenes | `w32tm /resync /force` o servicio de hora activo |
| Timeout de red en una orden | Estado incierto | `reconcile_order()` antes de reintentar |
| Motor de riesgo caído | El stop no se ejecuta solo | Programarlo como servicio con reinicio |
| Gap de precio sobre el stop | Cierre a mercado, no al stop | Aceptar el riesgo o usar bracket nativo |
| Credencial filtrada | Terceros pueden usar la cuenta del broker | Rotar la clave y revisar la sesión armada |
| LLM con sesgo | Tesis repetida sin evidencia contraria | Regla anti-sesgo + revisión semanal |
