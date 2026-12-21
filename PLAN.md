# Plan de implementación (TODO activo)

Regla: **una fase a la vez**. No se pasa a la siguiente sin cumplir el criterio
de salida. Cada experimento se registra en `research/trials.jsonl`.

Diseño de referencia: [`docs/architecture-v2.md`](docs/architecture-v2.md).
Evidencia: [`docs/research/agentic-trading-2026-12.md`](docs/research/agentic-trading-2026-12.md).

## Estado

- Fase actual: **P0 — Fundación de datos**
- Actualizado: 2026-12-21

## P0 — Fundación de datos (bloqueante)

- [ ] **P0.1** Descargador de histórico: Binance Vision (klines 1h/1d spot, funding) + Fear & Greed
  - Criterio: 3 años de BTC/ETH/SOL/BNB, checksums verificados, manifest con filas y rangos.
- [ ] **P0.2** Store local con `available_at` (cierre de vela) y verificación de integridad
  - Criterio: cada fila tiene `timestamp` y `available_at`; manifest con sha256 por dataset.
- [ ] **P0.3** Tests del descargador (URLs, checksums, normalización de timestamps, merge)
  - Criterio: tests sin red en CI.

## P1 — Motor de evaluación honesto (bloqueante)

- [ ] **P1.1** Backtest v2: fill en apertura siguiente, fees reales, slippage, funding
- [ ] **P1.2** Walk-forward y métricas por régimen (bull/bear/lateral, vol alta/baja)
- [ ] **P1.3** DSR + PBO + registro de trials (`research/trials.jsonl`)
- [ ] **P1.4** Test estructural de lookahead (truncar futuro y verificar que la señal no cambie)

## P2 — Primera estrategia: TSMOM

- [ ] **P2.1** TSMOM Donchian ensemble + volatility targeting
- [ ] **P2.2** Benchmark vs buy-and-hold BTC y barrido de parámetros (plateau, no spike)
- [ ] **P2.3** Veredicto registrado (promover / rechazar)

## P3 — Overlay de riesgo

- [ ] **P3.1** Vol targeting + Kelly fraccional en `scripts/position_size.py`
- [ ] **P3.2** Circuit breakers: pérdida diaria máxima, drawdown breaker, racha de pérdidas

## P4 — Executor autónomo

- [ ] **P4.1** `trader.py` con `PaperVenue` + CCXT/Alpaca, idempotencia, registro automático de planes de stop
- [ ] **P4.2** Scheduler 24/7 (Docker/systemd/Task Scheduler) + notificaciones ntfy
- [ ] **P4.3** 4 semanas en paper/sandbox sin intervención; `reconcile.py` limpio

## P5 — Agente supervisor

- [ ] **P5.1** Agente investigador headless (ficha → backtest → revisión adversarial)
- [ ] **P5.2** Journal, dashboard y alertas de incidentes

## P6 — Consenso / copy como señal medida

- [ ] **P6.1** Evaluar consenso con el harness (sin auto-copy) y veredicto registrado

## P7 — Micro-capital $100

- [ ] **P7.1** Activar live con caps estrictos solo si P4 y P5 cumplen los criterios de promoción
