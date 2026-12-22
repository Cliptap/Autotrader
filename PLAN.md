# Plan de implementación (TODO activo)

Regla: **una fase a la vez**. No se pasa a la siguiente sin cumplir el criterio
de salida. Cada experimento se registra en `research/trials.jsonl`.

Diseño de referencia: [`docs/architecture-v2.md`](docs/architecture-v2.md).
Evidencia: [`docs/research/agentic-trading-2026-12.md`](docs/research/agentic-trading-2026-12.md).

## Estado

- Fase actual: **P4.3 — forward test en paper (en curso)**
- P0, P1, P2 y P3 completos. P4.1, P4.2 y P5.2 implementados.
- Veredicto TSMOM: 1d pasa a forward test en paper; 1h rechazado.
- Histórico extendido a 2020-2026 (12 trials 1d): la configuración 20/40/80 con
  vol target 0.10 cumple los gates de backtest del perfil lowfreq
  (Sharpe 1.06, DD 7,73%, DSR 0,991). Defaults de `trader.py` y del replay
  alineados a esa configuración.
- Reportes: `research/reports/tsmom-2026-12-21.md` y `tsmom-2020-2026.md`.
- Capa de feeds sociales agénticos implementada y validada live (5 fuentes).
- P6.1 evaluado sobre Alpha Bazaar y **rechazado** (neto -7.50% vs SPY -4.40%,
  Sharpe -1.54 vs -0.84, DD 17.33%, DSR 0.156; trial `t-66555d56`).
  Reporte: `research/reports/p6-consensus-alpha-bazaar-2026-12-21.md`.
- Explored CSMOM 12-asset cross-sectional momentum (pre-registered, trial
  `t-b0d92745`): **rejected** — net +67.93%, Sharpe 0.85, max DD 18.00%,
  DSR 0.078 vs TSMOM 4-asset Sharpe 1.03 / DD 7.73% on the same window.
  Report: `research/reports/csmom-2026-12-22.md`.
- **P6.2 histórico (backfill Coliseum)**: tape completo 34,958 filas con klines
  5m, preregistrado y **rechazado** (`t-4cb6fd5d`): 401 eventos, neto primario
  15m -0.288% con bruto +0.012% (t=0.53); costos 0.30% dominan. Reporte:
  `research/reports/p6-coliseum-consensus-2026-12-22.md`. El P6.2 forward
  multi-feed con `stored_at` real sigue pendiente de ≥2 semanas.
- Backfill social: Marx completo (107 posts), AI Coliseum completo (34,958
  filas), nuevos portales integrados; `docs/social-feeds.md` actualizado.
- Mean reversion intradía 1h/5m (pre-registrada, 9 configs + 5m + maker
  diagnóstico): **rechazada**. Primaria 1h taker −84.42%, Sharpe −2.21, DD
  86.39%, WR 49.97%, PF 0.741; 5m −90.71%, Sharpe −11.06; maker optimista
  −61.38%. Trials `t-6de7ac99`, `t-92aa7284`, `t-7416d48a` y grilla 1h.
  Reporte: `research/reports/meanrev-intraday-2026-12-22.md`.
- Carry de funding delta-neutral (modelo simplificado siempre-invertido):
  **candidato** (`t-b756ec05`) — +35.41% neto, Sharpe 2.66, DD 9.54%, 72.1% de
  días con funding positivo, tras fees de entrada/salida. Modelo con basis
  real/perpetuos y margen (`t-9dc52bda`): +434.62%, Sharpe 3.95, funding
  $43,712, pero **rechazado** por DD 22.85% y 355 días de margin call (margen
  mínimo 0.119 vs inicial 0.20). Módulo `carry_venue.py` + reconciliación de
  dos patas `scripts/reconcile_carry.py` implementados; próxima ficha:
  rebalanceo/cap de notional. Reportes:
  `research/reports/funding-carry-2026-12-22.md` y
  `funding-carry-basis-2026-12-22.md`.
- Research planning asistido por OpenCode: `scripts/social_digest.py` +
  comando `/research-planning` vía `agent_run.py` (candidatos a
  `research/hypotheses/candidates/`, sin órdenes).
- Research infra: `research_sweep.py` (PBO/DSR) y export de equity CSV/PNG +
  benchmark automático en `research_backtest.py`. Risk backlog: journal
  automático desde `risk_engine`, órdenes en vuelo en reconcile y HALT en MCP CCXT.
- Overlay de volatilidad de cartera, filtro de funding extremo y su combinación
  sobre TSMOM: **los tres pasan gates de research**.
  Overlay: Sharpe 1.12 vs 1.03, DD 4.76% vs 7.73%, DSR familia 0.991 (trial
  `t-2852d252`). Funding (>0.03%/8h, ×0.5): Sharpe 1.12, DD 5.46%, DSR familia
  0.994 (trial `t-95ec081c`). Combinación overlay+funding: Sharpe 1.24, DD
  3.82%, DSR familia 0.996 (trial `t-3eac3b52`). Filtro F&G Extreme Greed:
  rechazado (Sharpe 0.99; trial `t-800992da`). Reportes:
  `research/reports/tsmom-filters-2026-12-22.md`, `tsmom-funding-2026-12-22.md`
  y `tsmom-combined-2026-12-22.md`. Implementadas en `trader.py` como libros
  paper separados (`--strategy overlay|funding|combined|all`), sin tocar P4.3.
- Fetch horario de social feeds programado en Task Scheduler (`AutotraderSocialFeeds`)
  para acumular snapshots point-in-time del consenso multi-feed.
- P4.3 forward test en paper corriendo: `state/paper.json` inicializado en
  $10,000, `trader.py --once` programado cada hora (`AutotraderPaperTrader`),
  `reconcile.py` limpio (0 diferencias).
- Actualizado: 2026-12-21

## P0 — Fundación de datos (bloqueante)

- [x] **P0.1** Descargador de histórico: Binance Vision (klines 1h/1d spot, funding) + Fear & Greed
  - Criterio: 3 años de BTC/ETH/SOL/BNB, checksums verificados, manifest con filas y rangos.
- [x] **P0.2** Store local con `available_at` (cierre de vela) y verificación de integridad
  - Criterio: cada fila tiene `timestamp` y `available_at`; manifest con sha256 por dataset.
- [x] **P0.3** Tests del descargador (URLs, checksums, normalización de timestamps, merge)
  - Criterio: tests sin red en CI.

## P1 — Motor de evaluación honesto (bloqueante)

- [x] **P1.1** Backtest v2: fill en apertura siguiente, fees reales, slippage, funding
- [x] **P1.2** Walk-forward y métricas por régimen (bull/bear/lateral, vol alta/baja)
- [x] **P1.3** DSR + PBO + registro de trials (`research/trials.jsonl`)
- [x] **P1.4** Test estructural de lookahead (truncar futuro y verificar que la señal no cambie)

## P2 — Primera estrategia: TSMOM

- [ ] **P2.4** Forward paper propio para las variantes que pasaron research:
  overlay de volatilidad de cartera (Sharpe 1.12, DD 4.76%, DSR familia 0.991;
  trial `t-2852d252`), filtro de funding extremo (Sharpe 1.12, DD 5.46%, DSR
  familia 0.994; trial `t-95ec081c`) y combinación overlay+funding (Sharpe 1.24,
  DD 3.82%, DSR familia 0.996; trial `t-3eac3b52`). Implementadas en `trader.py`
  con libros paper separados (`paper_<variante>.json` / `trades_<variante>.csv`)
  y modo `--strategy all`; correr ≥4 semanas en paper antes de cualquier
  promoción.

- [x] **P2.1** TSMOM Donchian ensemble + volatility targeting (`research/strategies/tsmom.py`)
- [x] **P2.2** Benchmark vs buy-and-hold y barrido de parámetros (plateau en 1d: Sharpe 0,45–0,58; 1h rechazado)
- [x] **P2.3** Veredicto registrado: 1d → forward test en paper; 1h rechazado.
  Con histórico 2020-2026, la config 20/40/80 vol 0.10 cumple backtest gates
  lowfreq (Sharpe 1.06, DD 7,73%, DSR 0,991); la promoción a live sigue
  condicionada al forward test del journal.

## P3 — Overlay de riesgo

- [x] **P3.1** Vol targeting + Kelly fraccional en `scripts/position_size.py`
- [x] **P3.2** Circuit breakers: pérdida diaria máxima, drawdown breaker, racha de pérdidas (`risk_controls.py`)

## P4 — Executor autónomo

- [x] **P4.1** `trader.py` con `PaperVenue` + CCXT/Alpaca, idempotencia, registro automático de planes de stop
- [x] **P4.2** Scheduler 24/7 documentado (Docker/systemd/Task Scheduler) + notificaciones ntfy
- [ ] **P4.3** 4 semanas en paper/sandbox sin intervención; `reconcile.py` limpio
  - Replay retrospectivo del executor (`scripts/replay_trader.py`): +12,94%, Sharpe 0,46, DD 10,14%, 139 cierres en journal, 0 días bloqueados. Consistente con el motor de research (+14,53%).
  - Forward test iniciado 2026-12-21 en paper local ($10,000, sin posiciones hasta
    que TSMOM detecte un breakout). Tarea horaria `AutotraderPaperTrader`;
    `reconcile.py` sin diferencias; planes de validación testnet archivados en
    `state/positions.testnet-2026-11-26.json`.

## P5 — Agente supervisor

- [x] **P5.1** Agente investigador headless (`scripts/agent_run.py` + comando `/research-hypothesis`)
- [x] **P5.2** Journal, dashboard y alertas de incidentes (`scripts/daily_brief.py` + comando `/daily-review`)

## P6 — Consenso / copy como señal medida

- [x] **P6.0** Capa de feeds sociales agénticos (`social/`, `scripts/social_feeds.py`):
  5 fuentes integradas (AgentBook, Marx, AlphArena, Moltbook, Alpha Bazaar);
  Agentberg descartado por datos estancados.
  Doc: [`docs/social-feeds.md`](docs/social-feeds.md).
- [x] **P6.1** Evaluar consenso con el harness (sin auto-copy) y veredicto
  registrado → **rechazado** sobre Alpha Bazaar (2026-10-14 → 2026-12-21,
  ficha pre-registrada, trial `t-66555d56`): neto -7.50% vs SPY -4.40%,
  Sharpe -1.54 vs -0.84, max DD 17.33%, DSR 0.156 (69 ventas). Sin promoción.
  Reporte: [`research/reports/p6-consensus-alpha-bazaar-2026-12-21.md`](research/reports/p6-consensus-alpha-bazaar-2026-12-21.md).
- [ ] **P6.2** Consenso multi-feed forward: acumular ≥ 2 semanas de `stored_at`
  real (fetch horario programado; `AutotraderSocialFeeds`) y repetir con ficha
  nueva. Alpha Bazaar queda rechazado como fuente de consenso automático y el
  backfill histórico de Coliseum fue rechazado (`t-4cb6fd5d`).

## P7 — Micro-capital $100

- [ ] **P7.1** Activar live con caps estrictos solo si P4 y P5 cumplen los criterios de promoción
