# Roadmap

El entorno cubre el ciclo completo en paper, pero le faltan las piezas que lo
vuelven seguro para capital real. Este documento lista los huecos detectados,
por qué importan y cómo se cierran.

## Estado actual

| Área | Estado |
| --- | --- |
| Agente con reglas, skills y comandos | Listo |
| Paper trading local (`PaperVenue`, `trader.py`) | Listo |
| Ejecución crypto sandbox | Validado con órdenes limit |
| Ejecución acciones paper (Alpaca) | Listo |
| Feeds sociales agénticos (`social/`, `scripts/social_feeds.py`) | Listo |
| Cálculo de tamaño de posición | Listo (`scripts/position_size.py`) |
| Preflight de entorno | Listo (`scripts/preflight.py`) |
| Motor de riesgo que ejecute stops | Listo (`risk_engine.py` + tests) |
| Métricas automáticas y journal | Listo (`scripts/metrics.py` + tests) |
| Backtester | Listo (`scripts/backtest.py` + tests) |
| Reconciliación paper ↔ real | Listo (`scripts/reconcile.py` + tests) |
| Kill switch global | Listo: `state/HALT`/`TRADING_HALTED` en preflight, trader y MCP CCXT |

---

## Prioridad 1 — seguridad operativa

### 1.1 Motor de riesgo (stop executor)

**Problema.** Los stops son mentales. Si la sesión está cerrada, nadie cierra
una posición que perforó el stop. Es la diferencia entre una pérdida planificada
y una pérdida arbitraria.

**Estado: implementado** en `risk_engine.py` (ver
[`risk-engine.md`](risk-engine.md)).

- Proceso sin LLM que corre cada 60 s.
- Planes en `state/positions.json`; el stop es obligatorio al registrarlos.
- Cierra a mercado cuando el precio perfora el stop (o el target, si está
  habilitado).
- `client_order_id` estable: un reinicio consulta la orden en lugar de duplicar
  el cierre.
- Venues live bloqueados salvo `RISK_ENGINE_LIVE=true`.
- Log en `state/risk-log.jsonl`; tres rechazos ⇒ `failed` y revisión humana.
- 24 tests unitarios que cubren validación, breaches, idempotencia y huérfanos.

**Pendiente dentro del mismo ítem.**

- [x] cierre automático y persistente
- [x] idempotencia entre reinicios
- [x] integración con el journal (cerrar el plan agrega una fila idempotente y actualiza el dashboard)
- [ ] cierre por cantidad exacta del venue en fills parciales
- [x] prueba manual en testnet documentada con fecha y resultado
      (2026-11-26, ver [`risk-engine.md`](risk-engine.md#validación-en-testnet))

### 1.2 Kill switch

**Problema.** Detener todo requiere recordar comandos en tres sistemas.

**Especificación.**

- Archivo `state/HALT` (o variable `TRADING_HALTED=true`).
- `preflight.py` lo detecta y falla.
- MCP de CCXT y cualquier script de ejecución lo consultan antes de operar.
- Crear el archivo no cierra posiciones: bloquea nuevas entradas y deja que el
  motor de riesgo gestione las abiertas.

**Criterios de aceptación.**

- [x] `preflight.py` detecta `state/HALT` y bloquea la sesión
- [x] las herramientas de ejecución consultan `HALT` antes de enviar una orden
- [x] el estado se informa en `/trading-scan`

### 1.3 Reconciliación paper ↔ real

**Problema.** El estado paper local, el exchange y el journal pueden divergir y nadie lo
detecta.

**Estado: implementado** en `scripts/reconcile.py` (ver
[`reconciliation.md`](reconciliation.md)).

- Compara cuatro libros: planes, paper, venue y journal.
- Reporta `plan_missing_at_venue`, `plan_qty_short`, `plan_qty_extra`,
  `plan_qty_unknown`, `venue_unmanaged`, `paper_without_plan`,
  `plan_without_paper` y `journal_missing`.
- Salida en texto, Markdown (para el handoff) y JSON.
- Nunca corrige: propone y espera decisión humana.
- 18 tests unitarios sobre cada tipo de diferencia y el render.

**Pendiente dentro del mismo ítem.**

- [x] detectar órdenes en vuelo (`new` / `partially_filled`) para evitar
      falsos positivos entre dos corridas
- [ ] comparar también contra `risk-log.jsonl` para auditar cierres
- [ ] programarlo junto al motor (check diario) y publicar el resultado en el
      dashboard

---

## Prioridad 2 — medición

### 2.1 Journal y métricas automáticas

**Problema.** Sin métricas calculadas, la decisión de promover de modo se toma
de memoria.

**Estado: implementado** en `scripts/metrics.py` (ver
[`metrics.md`](metrics.md)).

- Journal canónico en `state/trades.csv` (una fila por operación cerrada).
- Calcula: cerradas, win rate, profit factor, Sharpe, max drawdown, R medio,
  duración media, expectancy.
- Verifica los umbrales de `docs/trading-modes.md` y emite
  `promote` / `hold` / `degrade` / `insufficient_sample`.
- Genera `.opencode/knowledge/DASHBOARD.md` con cuenta, posiciones valorizadas,
  métricas y planes de riesgo activos.
- Modo `--offline` para operar sin red; `--json` para consumo automático.
- 19 tests unitarios sobre el cálculo, los veredictos y el render.

**Pendiente dentro del mismo ítem.**

- [ ] importar el formato markdown histórico de `knowledge/trade-log/`
- [x] que el motor de riesgo agregue la fila al cerrar
- [ ] slippage real y funding como columnas separadas
- [ ] comparación automática contra benchmark (BTC / SPY)

### 2.2 Backtester sobre snapshots

**Problema.** Los snapshots legacy guardados en
`.opencode/knowledge/market-data/` no se usaban para validar reglas.

**Estado: legado** en `scripts/backtest.py` (ver [`backtest.md`](backtest.md));
los datos nuevos se evalúan con el harness de `research/`.

- Replay cronológico y determinístico de los snapshots legacy.
- Deduplica señales por id y usa el momento de observación (sin lookahead).
- Reglas configurables: consenso, ventana, filtro macro, stop, objetivo, tiempo
  máximo, cooldown de reentrada, notional, fees y slippage.
- Reutiliza `metrics.compute_metrics`, así el backtest y el journal se miden
  igual.
- `--sweep` compara consenso 1-3 × macro 0/3.
- Advierte cuando el rango es corto o las posiciones quedan abiertas al final.
- 18 tests unitarios, incluidos determinismo y no-lookahead.

**Pendiente dentro del mismo ítem.**

- [ ] curva de equity exportable (CSV/PNG)
- [ ] variantes de estrategia más allá del consenso (F&G, RSI)
- [ ] walk-forward: calibrar en una ventana y validar en la siguiente

---

## Prioridad 3 — calidad de vida

### 3.1 Alertas y deduplicación

El scanner legacy de consenso fue retirado del repo. Si en el futuro se agregan
alertas push sobre los feeds sociales, habrá que agregar dedup/cooldown por
símbolo y agrupación de alertas.

### 3.2 Retención de snapshots

**Problema.** Un snapshot cada 5 minutos crece sin límite.

**Estado: implementado** en `scripts/retention.py` (ver
[`retention.md`](retention.md)).

- Crudos 7 días, horarios 90 días, diarios para siempre.
- Cada resumen conserva OHLC por símbolo y conteo de señales buy/sell.
- Dry-run por defecto; `--apply` para ejecutar.
- Idempotente y con escritura atómica; 11 tests.

**Pendiente.**

- [ ] que el backtester pueda leer resúmenes horarios (hoy necesita crudos)
- [ ] comprimir los diarios en un único parquet/CSV anual

### 3.3 Tests y CI

**Estado: implementado.**

- Suite de tests (riesgo, métricas, reconciliación, research, feeds sociales,
  retention y sanitización) sin red ni exchanges.
- CI en cada push: `compileall`, `ruff` (errores críticos) y `pytest`.

**Pendiente.**

- [ ] fixtures con respuestas reales de API grabadas
- [ ] cobertura mínima exigida en CI

### 3.4 Gestión de secretos

**Problema.** Variables de entorno y `.env` funcionan, pero rotar y auditar es
manual.

**Estado: parcial.**

- `preflight.py` verifica que `.env` no esté versionado (`git ls-files`).
- `sanitize.py` redacta credenciales antes de persistir respuestas de API.
- Falta integrar un gestor (1Password CLI, Doppler o SOPS) y validar en
  `preflight` que los valores provienen de ahí.

**Pendiente.**

- [ ] elegir gestor e integrarlo en el arranque
- [ ] rotación documentada con fecha y responsable
- [ ] alerta si una credencial aparece en un archivo versionado

---

## Prioridad 4 — cobertura

### 4.1 Polymarket

**Estado: research + paper implementados; ejecución real fuera de alcance por
diseño** (ver [`polymarket.md`](polymarket.md)).

- Discovery y filtros contra Gamma (liquidez, volumen, cierre, búsqueda).
- Order book del CLOB con mejor bid/ask, spread y profundidad.
- Edge, Kelly fraccional y tope del 2% del equity.
- Payload paper de Polymarket para registrar en el journal local.
- 19 tests de parsing, filtros, libro, edge, sizing y payload.

**Por qué no ejecuta.** Polymarket expone ejecución vía CLOB, pero requiere
custodiar una clave privada de Polygon, allowances de USDC y firma EIP-712 de
cada orden. Eso es un riesgo de custodia que no se valida en paper.

**Pendiente.**

- [ ] diseño de custodia con firmante separado (hardware wallet / KMS)
- [ ] allowances y credenciales L2 documentadas paso a paso
- [ ] prueba end-to-end en Polygon testnet
- [ ] límites propios por mercado y por evento

### 4.2 Multi-exchange

**Estado: implementado** (ver [`multi-exchange.md`](multi-exchange.md)).

- `exchange_rules.py` deriva límites, step, tick y fees del mercado que devuelve
  CCXT, sin tablas hardcodeadas.
- `scripts/exchange_profile.py` inspecciona un exchange y valida una orden antes
  de enviarla.
- El motor de riesgo normaliza la cantidad antes de cerrar y falla con un error
  permanente (sin reintentos inútiles) si el venue no acepta el tamaño.
- `preflight.py` verifica el reloj contra el exchange configurado, no contra
  Binance fijo.
- 19 tests de la capa de normalización + 1 del camino de error permanente.

**Pendiente.**

- [x] inyectar `taker_fee` del mercado en el backtester (`--fees exchange`)
- [ ] soportar swap/futuros (cierre con orden opuesta, margen, liquidación)
- [ ] matriz de humo por exchange contra su testnet

### 4.3 Alertas de mercado en tiempo real

**Estado: implementado** (ver [`realtime.md`](realtime.md)).

- `realtime.py` mantiene sockets abiertos y normaliza eventos:
  - Binance `bookTicker` (público, testnet por defecto),
  - fuentes de notificación propias (hoy solo stream público de Binance).
- `events.py` administra el bus local (`state/events.jsonl`): append con
  rotación, lectura de los últimos N, seguimiento en vivo y estadísticas.
- Reconexión con backoff exponencial.
- Los payloads se redactan con `sanitize.scrub_secrets` antes de persistirse.
- 20 tests de parsing, URLs, bus y rotación, sin red.

**Pendiente.**

- [ ] WebSocket del CLOB de Polymarket
- [x] el relay escribe al bus (`PRICE_MOVE_PCT` / `PRICE_MOVE_WINDOW_MIN`)
- [ ] alertas desde el relay en el momento del movimiento (latencia de segundos
      sin esperar el ciclo del scanner)
- [ ] rotación multi-archivo con retención
- [ ] alertas por umbral de precio desde el relay (sin ejecutar)

---

## Cómo retomar

1. Elegir un ítem de Prioridad 1.
2. Escribir los criterios de aceptación como tests primero.
3. Implementar en un branch con CI verde.
4. Actualizar este documento y `docs/architecture.md` en el mismo PR.

La regla del repo: **un cambio de comportamiento siempre trae su documento**.
