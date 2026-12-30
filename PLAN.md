# Plan de implementación (TODO activo)

Regla: **una fase a la vez**. No se pasa a la siguiente sin cumplir el criterio
de salida. Cada experimento se registra en `research/trials.jsonl`.

Diseño de referencia: [`docs/architecture-v2.md`](docs/architecture-v2.md).
Evidencia: [`docs/research/agentic-trading-2026-12.md`](docs/research/agentic-trading-2026-12.md).

## Estado (2026-12-30)

- **Fase actual**: P4.3 forward test paper (baseline TSMOM, desde 2026-12-21) +
  P2.4 variantes paper en paralelo (overlay, funding, combined, desde 2026-12-22)
  + **P8.5 carry rebalanceado paper 4 símbolos (desde 2026-12-22)** +
  **P8.5-bis carry 11 símbolos (desde 2026-12-23)** en estado aparte.
- P0–P3 completos. P4.1, P4.2, P5.x, P6.0 y P6.1 completos.
- **Procesos de fondo (Docker, desde 2026-12-23)**: `docker compose up -d`
  (ver `docs/autonomy.md`); Task Scheduler (`AutotraderPaperTrader`,
  `AutotraderCarryTrader`, `AutotraderSocialFeeds`) quedó **deshabilitado**.
  - `trader`: `trader.py run --interval-seconds 3600 --strategy all` (paper
    baseline + overlay/funding/combined + **macro P10.15**, libros
    `state/paper*.json`; `macro` refresca SPY/UUP una vez por día).
  - `carry`: `carry_trader.py run --interval-seconds 3600` (P8.5).
  - `social-feeds`: `scripts/social_scan.py` one-shot al levantar Docker
    (`restart: "no"`): fetch todas las fuentes + backfill según gap + radar.
- **Research con veredicto** (registro en `research/trials.jsonl`; reportes en
  `research/reports/`):
  - TSMOM 4-activos 1d baseline: aceptado (Sharpe 1.03, DD 7.73%).
  - Overlay de volatilidad de cartera `t-2852d252`: pasa (Sharpe 1.12, DD 4.76%,
    DSR familia 0.991). Filtro funding extremo `t-95ec081c`: pasa (Sharpe 1.12,
    DD 5.46%, DSR 0.994). Combinación overlay+funding `t-3eac3b52`: pasa
    (Sharpe 1.24, DD 3.82%, DSR 0.996). Filtro F&G `t-800992da`: rechazado.
  - Momentum cross-sectional 12 activos `t-b0d92745`: rechazado.
  - Reversión a la media 1h/5m `t-6de7ac99` (y grilla/5m/maker): rechazada.
  - Consenso social Alpha Bazaar `t-66555d56` y Coliseum histórico `t-4cb6fd5d`:
    rechazados.
  - Carry de funding simplificado `t-b756ec05`: candidato; carry con basis real,
    perpetuos y margen `t-9dc52bda`: **rechazado** (DD 22.85%, 355 margin calls,
    margen mínimo 0.119 vs 0.20, pese a +434.62%).
  - Carry rebalanceado `t-15378682`: **candidato** (+20.87%, Sharpe 0.94, DD
    13.01%, 0 margin calls, margen 1.201; sensibilidad intrabar `t-f70295ca`
    0 brechas). Corrige el drift de apalancamiento del `t-9dc52bda`; retorno
    "honesto" ~3.1% CAGR con cola negativa (skew −37.6, un día −7.66%).
  - Carry rebalanceado con **11 perpetuos** `t-72368609` (P8.7): **candidato**
    (+40.67%, Sharpe **3.32**, DD **6.41%**, 0 margin calls, margen 1.207;
    intrabar 0 brechas; funding $5,259.68; fees rebal. $740.29). Mismo gross 80%
    repartido 80%/11; diversifica funding de alts y corta la cola a la mitad.
  - Flujos de stablecoins risk-on BTC/ETH `t-a67ad684` (P10.1): **rechazado**
    (+165.54% neto, Sharpe 0.90 vs BTC 0.75, DD 22.50% vs 76.63%, 449 trades;
    falla DD <15% y DSR global 0.000 con n=52; con política P10.2 su DSR
    familia sería 0.990, pero sigue rechazado por DD 22.50%). Señal con valor
    de riesgo pero no pasa gates; no re-tunear.
  - VRP proxy DVOL `t-209867e3` (P10.3): **rechazado** (cartera 50/50 mean neto
    +2.54 pts, hit 65.2%, Sharpe 0.42, DSR 0.820; BTC 0.96 vs ETH 0.03). Sin
    cadena histórica de opciones gratis; no se colectan snapshots ni se diseña
    paper; no re-tunear.
  - Stops dinámicos sobre TSMOM combinado (P10.7, 2026-12-30): **rechazados**
    (`t-d6737f6f` fijo 8%, `t-f6078bd5` trailing 8%, `t-9b9c6724` Chandelier
    ATR14×3; familia `tsmom_crypto_1d`). Pasan gates base pero no dominan al
    baseline `t-3eac3b52` (Sharpe 1.24, DD 3.82%); stops casi no se disparan
    (9/3/1 eventos en 6.2 años) porque la salida Donchian ya corta antes.
  - Universo TSMOM 4→12 spot (P10.8, `t-af8e5115`): **rechazado** (+11.07%,
    Sharpe 0.31, DD 16.90%, 1604 trades, fees $1,290.70, DSR 0.227 N=30).
  - Turnover TSMOM combinado (P10.9): `threshold_5` `t-72092593` **candidate**
    (+42.05%, Sharpe 1.28, DD 3.41%, 592 trades, fees $912.70, DSR 0.953 N=33);
    `monthly_2` `t-327ed06f` y `monthly_5` `t-aca50653` **rechazados** (Sharpe
    0.93/0.79, DD 9.16/9.32%). **P10.11 robustez (2026-12-30): NO APTO para
    paper** — pasa costos ×2/×3 (Sharpe 0.91/0.53 vs 0.82/0.40) pero no
    subperíodos (solo 1 de 3 bloques con Sharpe ≥ baseline); no se promueve.
  - Overlay riesgo carry 11 (P10.10): `dd_4_2` `t-d42ef50c` y `vol_3_25`
    `t-4471a743` **candidates** por gate pre-registrado (mejoran DD 6.41% →
    5.55%/5.97%, 0 margin calls) pero cuestan retorno/Sharpe (36.7%/36.6%,
    Sharpe 3.06/3.11 vs baseline 40.67%, 3.32); no se recomienda reemplazar el
    carry 11 vigente. DSR diagnóstico 0.854.
  - Nuevas líneas P10.12–P10.14 (2026-12-30): taker buy imbalance `t-7435bace`
    **rechazado** (Sharpe 0.23, DD 40.37%, fees $3,395.63); funding timing
    contrarian `t-10dc7de0` **rechazado** (Sharpe 0.66, DD 24.74%, DSR 0.948);
    macro risk-on `t-050bd62b` **rechazado por DD** (17.08% > 15%; ret +236.23%,
    Sharpe 1.13, DSR 0.998) — near miss, sin re-tune.
  - **P10.15 follow-up macro + vol cartera `t-a5029a4a` candidate**: +55.92%,
    Sharpe 1.21, DD 6.84%, fees $149.71, DSR 0.999 (N=2), beats BTC; **P10.16
    robustez apto_para_paper**: costos x2/x3 Sharpe 1.21/1.16, DD 6.84%;
    bloques A/B/C +38.73%/+4.37%/+7.68% (Sharpe 2.14/0.47/0.68). Sesgo post-hoc
    de P10.14 documentado; siguiente paso forward paper.
  - P10.17 reversión cross-sectional mensual 20 ETFs `t-f2e2e790`
    **rechazada**: −67.22%, Sharpe −0.75, DD 70.15%, fees $1,787.94, DSR 0.003;
    SPY +611.70%, Sharpe 0.75, DD 51.94%. No re-tunear.
  - P10.18 low-vol cross-sectional crypto 12 spot `t-c60e0a24` **rechazada por
    DD**: +146.24%, Sharpe 0.98, DD 22.16% (>15%), 292 trades, fees $323.47,
    DSR 0.995; BTC benchmark Sharpe 0.70/DD 76.63%. Near miss; no re-tunear.
  - P10.19 low-vol crypto + filtro macro `t-f5156202` **rechazada por DD**:
    +80.60%, Sharpe 0.89, DD 16.66% (>15%), 94 trades, fees $88.53, DSR 0.993
    (N=2); BTC Sharpe 0.70/DD 76.63%. Near miss; no re-tunear.
  - P10.20 low-vol crypto + overlay DD diario `t-59c106ef` **rechazada por DD**:
    +92.29%, Sharpe 0.88, DD 16.11% (>15%), 247 trades, fees $176.23, risk_off
    1432/2281 días, 9 switches, DSR 0.985 (N=3); BTC Sharpe 0.70/DD 76.63%.
    Near miss; no re-tunear.
  - P10.21 pairs BTC/ETH `t-7853a623` **rechazada**: −29.51%, Sharpe −0.65,
    DD 33.33%, 612 trades, fees $749.44, DSR 0.055; BTC Sharpe 0.70. No re-tunear.
  - **P10.22 cartera equal-weight de 3 sleeves `t-14b3d131` candidate**: TSMOM
    combinado + carry 11 + macro P10.15, 1/3 cada uno, rebalanceo mensual,
    2020-09→2026-11: ret +46.28%, Sharpe **2.14**, DD **3.09%**, vol 2.90%,
    DSR 1.000 (N=1); correlaciones 0.044/0.272/0.009; 5 bps rebalanceo casi
    idéntico. Candidato para paper de cartera (no micro $100).
- **Infra lista**: capa social (feeds, backfill, portales; `docs/social-feeds.md`),
  research sweep/PBO/DSR + equity CSV/PNG + benchmark
  (`research/sweep.py`, `research/reporting.py`), journal automático en
  `risk_engine`, detección de órdenes en vuelo en `reconcile`, HALT en MCP CCXT,
  sin tope fijo de 5 ops/día (límites dinámicos de riesgo/costos), AI-Trader
  purgado por completo. **Datos externos gratis (2026-12-23)**: `deribit.py`
  (opciones, IV/DVOL, funding, basis, VRP proxy; `docs/deribit.md`),
  `coingecko.py` + `defillama.py` (market cap, TVL, stablecoin flows;
  `docs/onchain-data.md`), con skills `deribit-public` y `onchain-data`.
- **Alpaca**: claves migradas de `opencode.json` a `.env` (workspace y
  `cliptap-scanner`); MCP lanzado por `.opencode/run_alpaca_mcp.ps1`
  (`alpaca connected` en `opencode mcp list`); smoke test paper end-to-end OK
  (bracket SPY 1 share comprado/cerrado, legs cancelados, 0 órdenes abiertas;
  AAPL existente intacto). **P9.3 cerrado sin promoción** el 2026-12-23: ninguna
  de las 5 fichas de momentum ETF/acciones pasó los gates; no hay estrategia de
  acciones validada.
- **Hitos sugeridos (no reglas de calendario)**: revisión de P4.3 ~2027-01-18;
  P2.4 ~2027-01-19; P8.5/P8.5-bis ~2027-01-20 (la duración en paper es
  recomendación, no requisito); P6.2 forward desde ~2027-01-04 (≥2 semanas de
  `stored_at` real, requisito de datos). P7.1: primera inversión live con
  micro-capital $100 sujeta a evidencia y confirmación explícita (sin mínimo
  de semanas en paper; criterios de promoción como guía).
- **Próximo paso de research/operación**: P10.6 candidato `t-72751d24` ($100
  micro-capital spot: $100→$117.77, Sharpe 0.89, DD 4.10%, DSR 0.989);
  **adaptador live spot-only implementado y smoke test sandbox OK 2026-12-23**
  (`micro_trader.py`, `scripts/smoke_micro_sandbox.py`,
  `docs/micro-live-adapter.md`). Perfil live separado `.env.micro_live`
  (template `.env.micro_live.example`, ignorado) + `micro_trader.py live-check`
  read-only (USDT ≥$100, saldos base 0, sin órdenes, withdrawals off, spot on,
  clock). **2026-12-30**: credenciales live autentican OK; `live-check` ya ve
  `enableSpotAndMarginTrading=true` y retiros off; **solo falta fondear ≥$100
  USDT en Spot** (hoy USDT free $0). Señal actual plana (pesos 0); después
  faltan señal + operación paper equivalente, cuenta reconciliada y
  confirmación explícita antes de cualquier orden real. Carry 11 sigue en
  paper (no ejecutable con $100). Piloto de order book/depth en curso (P10.4).
  P10.1/P10.3/P10.7/P10.8 rechazados, no re-tunear; P10.9 `threshold_5`
  candidato pero **P10.11 robustez falló (no apto para paper)**, no se promueve;
  P10.10 overlays de carry candidatos por gate pero no dominan al baseline.
  DSR por familia.
  Hitos sugeridos no bloqueantes: P6.2 (~2027-01-04) y revisiones de forward
  P4.3/P2.4/P8.5/P8.5-bis (~2027-01-18/20).
- **Verificación**: suite completa 502 tests passed + ruff limpio; CI workflow
  instala `mcp/ccxt/requirements.txt` con `mcp>=1.2,<2`.
- Actualizado: 2026-12-30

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
  overlay de volatilidad de cartera (`t-2852d252`: Sharpe 1.12, DD 4.76%, DSR
  familia 0.991), filtro de funding extremo (`t-95ec081c`: Sharpe 1.12, DD
  5.46%, DSR 0.994) y combinación overlay+funding (`t-3eac3b52`: Sharpe 1.24,
  DD 3.82%, DSR 0.996).
  **Estado 2026-12-22: implementado y corriendo en paper** en `trader.py`
  (`--strategy tsmom|overlay|funding|combined|all`), con `paths_for()` y libros
  separados (`state/paper_<variante>.json`, `trades_<variante>.csv`,
  `trader_log_<variante>.jsonl`); `daily_brief.py` compara las variantes.
  `AutotraderPaperTrader` corre `--strategy all` cada hora. Revisión sugerida
  ~2027-01-19 (sin mínimo obligatorio de semanas) con `reconcile.py` limpio.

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
- [ ] **P4.3** Operación forward en paper/sandbox sin intervención; `reconcile.py` limpio (la duración es recomendación, sin mínimo fijo)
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
- [x] **P6.3** Social radar cross-feed con **las 10 fuentes** (2026-12-30,
  ajustado a one-shot): `social/radar.py` + `scripts/social_scan.py` +
  `scripts/social_radar.py` normalizan decisiones estructuradas (Alpha Bazaar,
  Coliseum con aperturas MR-LONG/MR-SHORT), holdings Trading Arena, Marx,
  texto AgentBook/Moltbook (extracción de símbolos) y leaderboards
  AlphArena/TradeRank/Strategy Arena/MindDock como cobertura. `social-feeds`
  corre un job one-shot al levantar Docker (`restart: "no"`), hace fetch con
  backfill según el gap offline y reconstruye días faltantes con `ts`
  (`reconstructed: true`; `stored_at` queda para auditoría) en
  `data/social_radar/snapshots.jsonl`. Reporte
  `.opencode/knowledge/SOCIAL_RADAR.md`; docs `docs/social-radar.md`;
  protocolo forward `research/hypotheses/p6-social-radar-forward-2026-12-30.md`
  (evaluar tras ≥2 semanas desde 2026-12-30; sin operar todavía). Snapshot:
  SOL/HYPE/ARB flujo Coliseum short + atención AgentBook/Moltbook; PGR/SSNC
  solo Alpha Bazaar; sin consenso direccional multi-fuente aún. **486 tests
  pasan**.

## P8 — Carry de funding y frentes nuevos

- [x] **P8.1** Modelo simplificado carry delta-neutral (`research/carry.py`,
  `scripts/research_funding_carry.py`): siempre-invertido 4 símbolos sin basis ni
  margen. Trial `t-b756ec05` **candidato** (+35.41%, Sharpe 2.66, DD 9.54%,
  72.1% días funding positivo). Reporte:
  `research/reports/funding-carry-2026-12-22.md`.
- [x] **P8.2** Modelo con precios reales de perpetuos, basis y margen:
  `--market perp` en `fetch_history.py` (klines UM 1d BTC/ETH/SOL/BNB),
  `simulate_carry_basis` (fees/slippage dos patas, funding con cierre previo,
  margen cruzado 20%/10%, liquidación). Trial `t-9dc52bda` **rechazado**:
  +434.62% y Sharpe 3.95 pero DD 22.85% y 355 margin calls (margen mínimo 0.119
  < inicial 0.20). Reporte: `research/reports/funding-carry-basis-2026-12-22.md`.
- [x] **P8.3** Módulo de dos patas: `carry_venue.py` (`CarryPaperVenue`, estado
  JSON, margen, liquidación), reconciliación `reconcile_two_leg()` +
  `scripts/reconcile_carry.py`, docs `docs/carry.md`, tests.
- [x] **P8.4** Ficha pre-registrada de carry con **rebalanceo/cap de notional**
  (`carry-rebalanced-2026-12-22.md`, trial `t-15378682` **candidato**): objetivo
  20% del equity actual por símbolo, rebalanceo diario simétrico banda 5%.
  Corrige DD 22.85% → 13.01% y 355 margin calls → 0 (margen 1.201). Sensibilidad
  intrabar high/low (`t-f70295ca`): 0 brechas. Reporte:
  `research/reports/funding-carry-rebalanced-2026-12-22.md`. Pasa todos los
  gates → P8.5.
- [ ] **P8.5** Paper forward del carry con `CarryPaperVenue` + reconciliación de
  dos patas + tarea programada (dos precios spot/perp y funding 8h); nunca live
  directo.
  **Estado 2026-12-22: iniciado y corriendo en paper.** `carry_venue.py` ganó
  `rebalance_pair()` (trim/add simétrico a target, banda 5%, con guard de cash);
  `carry_trader.py` (runner `--once`/`run`) abre 4 pares, devenga funding 8h
  (solo desde el primer run), rebalancea diario, chequea margen y liquida; tarea
  horaria `AutotraderCarryTrader` registrada, estado en `state/carry_paper.json`
  (4 pares abiertos, margen ~1.25x), log en `state/carry_trader_run.log`.
  Revisión sugerida ~2027-01-19 (sin mínimo obligatorio de semanas) con
  reconcile limpio, comparando contra el backtest P8.4 (DD < 15%, 0 margin calls).
- [x] **P8.6** Reversión a la media intradía 1h/5m (ficha `meanrev-intraday`):
  rechazada (primaria −84.42%, Sharpe −2.21, DD 86.39%, WR 49.97%, PF 0.741;
  5m −90.71%, maker optimista −61.38%; 11 trials). Reporte:
  `research/reports/meanrev-intraday-2026-12-22.md`. Cualquier revisita
  (order book real, pairs, maker con modelo de fills) es ficha nueva.
- [x] **P8.7** Carry rebalanceado con **11 perpetuos** (ficha
  `carry-rebalanced-11-2026-12-23.md`, trial `t-72368609` **candidato**):
  mismo gross 80% del equity repartido 80%/11 ≈ 7.27% por símbolo (único cambio
  vs `t-15378682`), rango 2020-09-22→2026-11-30 (2256 días). +40.67% (CAGR
  5.68%), Sharpe **3.32**, DD **6.41%**, funding positivo 73.0%, 0 margin calls,
  margen mínimo 1.207, fees rebalanceo $740.29 (5994 trades), skew −14.4;
  intrabar high/low 0 brechas. Mejora Sharpe y DD vs 4 símbolos. Reporte:
  `research/reports/funding-carry-rebalanced-11-2026-12-23.md`. `carry.py`/CLI:
  `--gross-notional-pct` reparte el gross entre N símbolos. **P8.5-bis iniciado
  2026-12-23**: servicio Docker `carry-11`, estado aparte `state/carry_paper_11.json`
  y log `state/carry_trader_11_log.jsonl`; 11 pares abiertos (gross 80.05%,
  margen ~1.25x), comparación contra el forward de 4 (`carry`) sin tocarlo.

## P9 — Superficie de análisis y planning

- [x] **P9.1** Investigación planificada con OpenCode API en otra línea:
  `scripts/social_digest.py` (digest determinístico de feeds, datos no
  confiables) + `.opencode/commands/research-planning.md` vía
  `scripts/agent_run.py` (carga `.env` con `OPENCODE_GO_API`). Solo escribe
  tarjetas candidatas en `research/hypotheses/candidates/`; no órdenes ni
  cambios de estrategia.
- [x] **P9.2** Alpaca paper operativo: claves migradas de `opencode.json` a
  `.env` (workspace y `cliptap-scanner`), wrapper `.opencode/run_alpaca_mcp.ps1`
  para MCP, `opencode mcp list` alpaca connected, `preflight.py` credenciales
  PASS; smoke test SPY bracket end-to-end (buy 1 @726.14, TP 740.70, SL 718.90,
  legs cancelados, close @726.12; 0 órdenes abiertas; AAPL 3 existente intacto).
  Log en `cliptap-scanner/state/alpaca_paper_smoke.json`.
- [x] **P9.3** Estrategia de acciones/ETF pre-registrada + backtest con costos y
  datos (Yahoo) antes de cualquier paper forward. **Cerrado 2026-12-23 sin
  promoción (0 de 5 fichas pasan gates)**; P4.3/P2.4 son TSMOM crypto; no mezclar.
  Infra: `--market stocks`, motor long/short (`allow_short`), `--rebalance-every
  month`, `research/strategies/mop.py`, CSMOM con modo `long_short`, caché de 20
  ETFs + 9 sectores SPDR. Fichas rechazadas:
  - TSMOM long-only 20/40/80 (`t-9fb4746a`): 5658 trades, neto −88.41% (churn).
  - TSMOM long/short 63/126/252 diario (`t-a69d8cac`): 5007 trades, neto −86.05%.
  - MOP signo-de-retorno 63/126/252 mensual, 8 ETFs (`t-e430083d`): neto +70.64%
    (gross +100.11%), Sharpe 0.37 (gross 0.46), DD 28.57%, 1097 trades.
  - MOP mensual, 20 ETFs multi-activo 6 clases (`t-cfb67e32`): neto +45.87%
    (gross +68.30%), Sharpe 0.38 (gross 0.51), vol 8.61%, DD 18.03%, 1882 trades.
    La diversificación bajó vol/DD pero el Sharpe quedó plano.
  - CSMOM long/short mensual, 9 sectores SPDR top3/bottom3 dollar-neutral
    (`t-bc7a4518`): neto −27.72% (gross −14.88%), Sharpe −0.29, DD 32.20%, 802
    trades. El momentum cross-sectional sectorial no dio edge.
  Reportes: `research/reports/{tsmom-etf,tsmom-etf-longshort,mop-etf-monthly,
  mop-etf-multiasset,csmom-sectors-monthly}-2026-12-2*.md`. No re-tunear esta
  familia; cualquier idea futura de acciones (factores, reversión intradía) es
  ficha nueva.
- [ ] **P9.4** Polymarket: research de edge disponible, ejecución real fuera de
  alcance hasta diseño de custodia; no ejecutar.
- [ ] **P9.5** Si se quiere más frecuencia, nuevas ideas (pairs, mean reversion
  con order book real, maker con modelo de fills) requieren ficha + test de
  costos; la grilla previa quedó rechazada. Límites dinámicos de riesgo/costos
  ya reemplazaron el tope fijo de 5 ops/día (revisar `docs/risk-policy.md`).

## P10 — Datos alternativos y flujos

- [x] **P10.1** Flujos de stablecoins como señal risk-on en BTC/ETH (ficha
  `stablecoin-flows-2026-12-23.md`, trial `t-a67ad684` **rechazado**): supply
  total DefiLlama (`data/history/onchain/stablecoin_supply.csv`, 2017-11→2026-12),
  `g30(D) = S_D/S_{D-30} - 1 > 0` → long BTC+ETH con vol target 10% por activo,
  si no cash; 2020-01-01→2026-12-20, costos 0.10%+0.05%. Neto +165.54% (gross
  +181.98%), Sharpe 0.90 (gross 0.95), vol 17.33%, DD **22.50%**, 449 trades,
  DSR 0.000 (n=52). Supera Sharpe del benchmark BTC (0.75) y baja su DD (76.6%
  → 22.5%), pero falla gates DD <15% y DSR. Reporte:
  `research/reports/stablecoin-flows-2026-12-23.md`. No re-tunear; queda
  pendiente revisar la política de DSR por familia (el registro global eleva
  SR0 con la familia carry). Infra: `research/strategies/stablecoin_flow.py`,
  `--strategy stablecoin_flow` + `--stablecoin-file`, `scripts/fetch_onchain_history.py`.
- [x] **P10.2** Política **DSR por familia de búsqueda** formalizada
  (`docs/research-dsr.md`): el DSR se deflacta con `N` y varianza de los trials
  previos de la misma familia (tema/activo/intervalo/fuente) + candidato; el
  registro global queda como diagnóstico. Implementado en `research/trials.py`
  (`infer_family`, `family_of`, `trial_stats(family=)`, `family` guardado por
  trial), `research_backtest.py` (`--family`, `dsr_accounting`),
  `research/sweep.py`/`research_sweep.py` y `eval_social_consensus.py`.
  Auditoría 2026-12-23: la familia TSMOM 1d son 26 trials (var 0.000213),
  carry 5 (0.005214), meanrev 1h 10; bajo la política P10.1 tendría DSR
  familia 0.990 (vs global 8.8e-6) pero sigue rechazado por DD 22.5%; ningún
  veredicto previo cambia. 430 tests pasan.
- [x] **P10.3** Viabilidad VRP con DVOL Deribit (`deribit-vrp-2026-12-23.md`,
  trial `t-209867e3` **rechazado**, familia nueva `deribit_vrp_crypto`):
  proxy sintético short variance 30d `(K²−RV²)/(2K)` con K=DVOL, RV realizada de
  spot BTC/ETH, ventanas no-solapadas desde 2021-03-24 (69 c/u), cartera 50/50,
  costo 2 pts de vol/ciclo. Cartera: mean neto +2.54 pts, hit 65.2%, Sharpe
  0.42, DSR 0.820, max DD 115 pts; BTC Sharpe 0.96 / ETH 0.03 (peor −122 pts).
  Falla Sharpe y DSR por gate; a costo 4 pts Sharpe 0.09. Rechazado: no se
  colectan snapshots de opciones ni se diseña paper; no re-tunear. Reporte:
  `research/reports/deribit-vrp-2026-12-23.md`. Infra: `research/vrp.py`,
  `scripts/research_vrp.py`, `scripts/fetch_deribit_dvol.py`, tests, CSV DVOL.
- [x] **P10.4** Piloto de captura de order book (iniciado 2026-12-23):
  `scripts/collect_orderbook.py` escucha depth10@100ms público de Binance
  USDⓈ-M Futures para BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT y muestrea cada 5 s
  (top 10 bids/asks + event/transaction times) en CSV gzip diario por símbolo
  (`data/orderbook/<SYM>/<YYYY-MM-DD>.csv.gz`, un miembro gzip por fila,
  crash-safe). Servicio Docker `orderbook` (5 servicios totales); docs
  `docs/orderbook-capture.md`. **Tooling de viabilidad 2026-12-30**:
  `research/orderbook.py` + `scripts/analyze_orderbook.py` →
  `research/reports/orderbook-pilot-2026-12-30.md` (solo 3 días; sin ficha ni
  trial): spreads medianos BTC/ETH/BNB 0.02–0.22 bps, SOL 1.68 bps; depth
  top-10 $88k–$3.76M; 0 crossed; IC exploratorio imbalance vs retorno futuro
  0.13–0.26 a 5s y 0.03–0.13 a 30s–5min; |ret| medio 5s 0.86–1.27 bps < fees
  taker ~4 bps. Repetir con 4–6 semanas antes de ficha.
- [x] **P10.5** Robustez offline de candidatos + plan de primera inversión
  (`docs/first-investment-plan.md`, `scripts/robustness_checks.py`,
  `research/reports/robustness-2026-12-23.md`):
  - TSMOM combinado: base Sharpe 1.24/DD 3.82%; costos x2 → 0.82, x3 → 0.40;
    años 2022 y 2026 negativos (Sharpe −0.64 y −0.56). Sensible a fricción.
  - Carry 11: costos x2 → Sharpe 2.57, x3 → 1.82, 0 margin calls; funding
    positivo ×0.5 → +3.31% total / Sharpe 0.38; ×0.25 → −11.47%. Bloques:
    2020-22 +31.30% (Sharpe 7.25), 2022-24 +3.12%, 2024-26 +3.29% (bajo retorno
    absoluto). Sensible al nivel de funding, no a costos.
  - Restricciones operativas (mínimos Binance verificados 2026-12-23): no hay
    adaptador live validado para variantes TSMOM ni carry two-leg (CCXT live
    solo `tsmom`, sin seguimiento de posiciones; MCP sandbox). Spot mínimo $5;
    perp mínimo BTC $50, ETH/BCH/LINK/LTC $20, resto $5. Carry 11 con $100
    ($7.27/símbolo) no puede abrir BTC/ETH/BCH/LINK/LTC; fiel con banda 5% de
    BTC perp requiere ~$13,750 (abrir 11 pares ~$688). TSMOM combinado con $100
    tiene banda 2% = $2 < mínimo spot $5 y choque max_weight 50% vs regla 10%
    por posición. $100 es capital definido por el usuario (P7.1).
  - Plan 28-dic: no ejecutar dinero real el lunes; semana de sandbox/testnet,
    adaptador live + reconciliación, y ficha nueva micro-capital $100
    (spot-only, ≤10% por posición, delta mínimo $5) o carry solo con capital
    operativo mucho mayor; orden real solo con confirmación explícita y smoke
    test previo.
- [x] **P10.6** Ficha micro-capital $100 spot (`tsmom-micro-100-2026-12-23.md`,
  trial `t-72751d24` **candidato**, familia `tsmom_crypto_1d_micro`): TSMOM
  combinado spot con tope **$10/activo** (10% del capital inicial), orden mínima
  **$5**, stop −8% / objetivo +16% (R:R 2), entrada/rebalanceo a apertura
  siguiente, fee 0.10% + slippage 0.05%; rango 2020-09-22→2026-12-20.
  Resultado: $100 → **$117.77 (+17.77%)**, Sharpe **0.89**, max DD **4.10%**,
  vol 3.01%, 589 trades, fees $5.13, DSR 0.989; BTC buy&hold Sharpe 0.70
  (DD 76.63%). Pasa todos los gates. **Adaptador live spot-only + smoke test
  sandbox completados 2026-12-23**: `micro_trader.py` (signal/cycle; sandbox por
  defecto, live requiere ALLOW_LIVE+DRY_RUN=false+--arm-live; HALT; reconciliación
  de saldos; clientOrderId; límites $10/$5) y `scripts/smoke_micro_sandbox.py`
  (limit buy testnet ~$5.83, clientOrderId conciliado, cancelada, sin saldo
  residual). Señal actual plana. No re-tunear; cualquier desvío es ficha nueva.
  **Paper local P10.6 (2026-12-30)**: `micro_trader.py paper` con señal pública
  diaria, tope $10/mín $5/stop −8%/target +16%, fee 0.10%+slippage 0.05%,
  estado `state/micro_paper.json` ($100 plano), journal
  `state/trades_micro_paper.csv`, log `state/micro_paper_log.jsonl`; tests
  nuevos. P10.12–P10.14 nuevas líneas de research **rechazadas** (order flow,
  funding timing, macro regimen; este último cerca del gate con DD 17.08%).
  Reporte: `research/reports/tsmom-micro-100-2026-12-23.md`; adapter:
  `docs/micro-live-adapter.md`.
- [x] **P10.7** Stop loss dinámico sobre TSMOM combinado (ficha
  `tsmom-combined-dynamic-stop-2026-12-30.md`, trials `t-d6737f6f` fijo 8%,
  `t-f6078bd5` trailing 8%, `t-9b9c6724` Chandelier ATR14×3, todos **rechazados**,
  familia `tsmom_crypto_1d`): mismos datos y costos que `t-3eac3b52`, stop al
  cierre y salida a apertura siguiente, bloqueo hasta que el peso crudo vuelva
  a 0. Resultados: fijo +40.50%/Sharpe 1.24/DD 3.82%/9 stops; trailing
  +40.27%/1.24/3.82%/3 stops; ATR +40.21%/1.24/3.82%/1 stop. Pasan gates base
  pero no dominan el baseline (Sharpe ≥1.24 y DD ≤3.82%); rechazados. Los stops
  casi no se disparan porque la salida Donchian corta antes. No re-tunear.
  Reporte: `research/reports/tsmom-combined-dynamic-stop-2026-12-30.md`.
  Infra: `research/stops.py`, `scripts/research_stops.py`, `tests/test_stops.py`
  (no-stop replica el motor, diff 7.28e-12; 463 tests pasan).
- [x] **P10.8** Universo TSMOM 4→12 spot (ficha
  `tsmom-universe-12-2026-12-30.md`, trial `t-af8e5115` **rechazado**,
  familia `tsmom_crypto_1d`): + XRP, ADA, DOGE, DOT, LINK, LTC, BCH, AVAX;
  mismo rango/params/costos. Resultado: ret +11.07%, Sharpe 0.31, DD 16.90%,
  1604 trades, fees $1,290.70, DSR 0.227 (N=30). Falla gates base y dominancia;
  no se prueban subconjuntos. Reporte:
  `research/reports/tsmom-universe-12-2026-12-30.md`. Infra:
  `scripts/research_universe.py` (baseline validado exacto).
- [x] **P10.9** Menos turnover en TSMOM combinado (ficha
  `tsmom-combined-turnover-2026-12-30.md`, familia `tsmom_crypto_1d`, N=33
  contando las 3 configs): `threshold_5` `t-72092593` **candidate** (+42.05%,
  Sharpe 1.28, DD 3.41%, 592 trades, fees $912.70, DSR 0.953) domina al
  baseline y baja fricción; `monthly_2` `t-327ed06f` (+37.43%, 0.93, DD 9.16%)
  y `monthly_5` `t-aca50653` (+30.03%, 0.79, DD 9.32%) **rechazados**. No
  re-tunear 3%/7%/semanal; antes de promover `threshold_5` a paper, ficha de
  robustez (costos x2/x3, subperíodos). Reporte:
  `research/reports/tsmom-combined-turnover-2026-12-30.md`. Infra:
  `scripts/research_turnover.py`.
- [x] **P10.10** Overlay de riesgo a nivel cartera en carry 11 (ficha
  `carry-risk-overlay-2026-12-30.md`, familia `funding_carry_crypto_1d`):
  `dd_4_2` `t-d42ef50c` (+36.70%, Sharpe 3.06, DD 5.55%, 2 switches/570 días
  off, fees $684.12, 0 margin calls) y `vol_3_25` `t-4471a743` (+36.60%, 3.11,
  DD 5.97%, 10 switches/73 días, fees $767.78, 0 margin calls) **candidates**
  por gate pre-registrado (DD < 6.41% del baseline) pero no dominan: cuestan
  ~4 pp de retorno y ~0.2–0.26 Sharpe; cola y DSR diagnóstico (0.854) no
  mejoran. No se reemplaza el carry 11 vigente ni se toca el forward. Reporte:
  `research/reports/carry-risk-overlay-2026-12-30.md`. Infra:
  `research/carry.py` (overlay opcional drawdown/vol),
  `scripts/research_carry_overlay.py`, `tests/test_carry_risk_overlay.py`;
  467 tests pasan.
- [x] **P10.11** Robustez de `threshold_5` (ficha
  `tsmom-threshold5-robustness-2026-12-30.md`): diagnóstico sin trial nuevo;
  baseline `t-3eac3b52` y candidato `t-72092593` validados exactos. Costos
  ×2: cand +27.78%, Sharpe 0.91, DD 4.71% vs base +24.85%, 0.82, 4.94% (pasa);
  costos ×3: cand +14.94%, Sharpe 0.53, DD 8.81% vs base +10.94%, 0.40, 8.86%
  (pasa). Subperíodos A/B/C: candidato Sharpe 1.34/2.18/0.12 vs baseline
  1.37/1.98/0.23 → solo 1 de 3 bloques mejora Sharpe (gate pedía ≥2):
  **`no_apto_para_paper`**. No se promueve ni se re-tunea. Reporte:
  `research/reports/tsmom-threshold5-robustness-2026-12-30.md`. Infra:
  `scripts/research_threshold5_robustness.py`; 467 tests pasan.
- [x] **P10.12** Taker buy imbalance BTC/ETH/SOL/BNB spot 1d (ficha
  `orderflow-taker-imbalance-2026-12-30.md`, trial `t-7435bace` **rechazado**,
  familia nueva `orderflow_crypto_1d`): `imb=(2*taker_buy_base-volume)/volume`,
  media 5d > 0, vol target 10%, next-open. Ret +17.76%, Sharpe 0.23, DD 40.37%,
  1571 trades, fees $3,395.63, DSR 0.719; BTC Sharpe 0.70. Falla gates y
  benchmark; no re-tunear. Reporte:
  `research/reports/orderflow-taker-imbalance-2026-12-30.md`. Infra:
  `research/orderflow.py`, `scripts/research_orderflow.py`,
  `tests/test_orderflow.py`.
- [x] **P10.13** Funding timing contrarian BTC/ETH/SOL/BNB spot 1d (ficha
  `funding-timing-crypto-2026-12-30.md`, trial `t-10dc7de0` **rechazado**,
  familia `funding_timing_crypto_1d`): funding diario suma 8h; media 3d <= 0
  → long, si no cash; vol target 10%, next-open. Ret +71.99%, Sharpe 0.66,
  DD 24.74%, 733 trades, fees $1,422.08, active_days 1485/2281, DSR 0.948;
  BTC Sharpe 0.70. Falla DD, DSR y benchmark; no re-tunear. Reporte:
  `research/reports/funding-timing-crypto-2026-12-30.md`. Infra:
  `research/funding_timing.py`, `scripts/research_funding_timing.py`,
  `tests/test_funding_timing.py`.
- [x] **P10.14** Macro risk-on (SPY>SMA200 y UUP<SMA200) BTC/ETH/SOL/BNB spot
  1d (ficha `macro-regime-crypto-2026-12-30.md`, trial `t-050bd62b`
  **rechazado**, familia `macro_regime_crypto_1d`): Ret +236.23%, Sharpe 1.13,
  DD **17.08%**, 385 trades, fees $997.97, active_days 606/2281, DSR 0.998;
  BTC Sharpe 0.70. Pasa todo menos DD (<15%): **rechazo por gate**, near miss;
  no re-tunear (ventanas/ETFs/overlays serían ficha nueva). Reporte:
  `research/reports/macro-regime-crypto-2026-12-30.md`. Infra:
  `research/macro_regime.py`, `scripts/research_macro_regime.py`,
  `tests/test_macro_regime.py`; 479 tests pasan.
- [x] **P10.15** Follow-up macro risk-on + **overlay de volatilidad de cartera**
  (ficha `macro-regime-portfolio-overlay-2026-12-30.md`, trial `t-a5029a4a`
  **candidate**, familia `macro_regime_crypto_1d` N=2): misma señal SPY>SMA200
  y UUP<SMA200; basket con inverso a vol y covarianza 30d, vol target cartera
  10%, max 0.5/activo, total ≤1.0. Ret +55.92%, Sharpe **1.21**, DD **6.84%**
  (vs 17.08% P10.14), 231 trades, fees $149.71, active_days 606/2281,
  avg_gross 0.050, DSR 0.999; BTC Sharpe 0.70. Pasa gates; candidate para
  paper (follow-up post-hoc de P10.14). Reporte:
  `research/reports/macro-regime-portfolio-overlay-2026-12-30.md`. Infra:
  `research/macro_regime.py` (`MacroRegimePortfolioStrategy`),
  `scripts/research_macro_portfolio.py`, test nuevo. **Forward paper iniciado
  2026-12-30** en el servicio Docker `trader --strategy all`: libro
  `state/paper_macro.json` ($10,000 plano, sin posición porque UUP>SMA200 el
  2026-12-29), journal `trades_macro.csv`, log `trader_log_macro.jsonl`; sin
  stops, umbral 2%; SPY/UUP se refrescan una vez por día desde Yahoo.
- [x] **P10.16** Robustez de P10.15 (ficha
  `macro-regime-portfolio-robustness-2026-12-30.md`): diagnóstico sin trial
  nuevo. Costos ×2: +55.27%, Sharpe 1.21, DD 6.84%, fees $300.90 (pasa);
  ×3: +52.83%, Sharpe 1.16, DD 6.84%, fees $447.63 (pasa). Bloques A/B/C:
  +38.73%/+4.37%/+7.68%, Sharpe 2.14/0.47/0.68, DD 6.84%/4.79%/4.58%;
  2 de 3 con Sharpe ≥0.5 y todos positivos/DD<15% → **`apto_para_paper`**.
  Siguiente paso: implementar forward paper (no live directo); 480 tests
  pasan. Reporte:
  `research/reports/macro-regime-portfolio-robustness-2026-12-30.md`. Infra:
  `scripts/research_macro_portfolio_robustness.py`.
- [x] **P10.17** Reversión cross-sectional mensual en 20 ETFs (ficha
  `reversal-etf-monthly-2026-12-30.md`, trial `t-f2e2e790` **rechazado**,
  familia nueva `reversal_stocks_1d`): long 3 peores / short 3 mejores del
  retorno pasado 21d, vol target cartera 10% (cov 30d), rebalanceo mensual,
  fee 0.10%+slippage 0.05%; 2008-01-02→2026-12-21. Ret −67.22%, Sharpe −0.75,
  DD 70.15%, 1992 trades, fees $1,787.94, DSR 0.003; SPY +611.70%, Sharpe 0.75,
  DD 51.94%. Falla todos los gates; no se prueba long-only ni otras ventanas.
  Reporte: `research/reports/reversal-etf-monthly-2026-12-30.md`. Infra:
  `research/strategies/reversal.py`, `scripts/research_reversal.py`,
  `tests/test_reversal.py`; 491 tests pasan. También se restauró SPY/UUP a
  historia completa 2008 en cache (`trader.py` refresca macro desde 2008).
- [x] **P10.18** Low-volatility cross-sectional en 12 crypto spot (ficha
  `lowvol-crypto-2026-12-30.md`, trial `t-c60e0a24` **rechazado**, familia
  nueva `lowvol_crypto_1d`): ranking por vol realizada 30d, long los 4 menores,
  inverso a vol, covarianza 30d, vol target cartera 10%, max 0.5/activo,
  rebalanceo mensual, fee 0.10%+slippage 0.05%; 2020-09-22→2026-12-20. Ret
  +146.24%, Sharpe 0.98, DD **22.16%** (>15% falla gate), 292 trades, fees
  $323.47, DSR 0.995; BTC +340.41%, Sharpe 0.70, DD 76.63%. Near miss; no se
  prueba overlay/ventanas en esta corrida. Reporte:
  `research/reports/lowvol-crypto-2026-12-30.md`. Infra:
  `research/strategies/lowvol.py`, `scripts/research_lowvol.py`,
  `tests/test_lowvol.py`; 493 tests pasan.
- [x] **P10.19** Low-vol crypto + filtro macro risk-on (ficha
  `lowvol-macro-crypto-2026-12-30.md`, trial `t-f5156202` **rechazado**,
  familia `lowvol_crypto_1d` N=2): misma selección P10.18; si SPY<=SMA200 o
  UUP>=SMA200 queda cash. Ret +80.60%, Sharpe 0.89, DD **16.66%** (>15%),
  94 trades, fees $88.53, active_days 18/2281, DSR 0.993; BTC Sharpe 0.70,
  DD 76.63%. Near miss; no re-tunear. Reporte:
  `research/reports/lowvol-macro-crypto-2026-12-30.md`. Infra:
  `research/strategies/lowvol_macro.py`, `scripts/research_lowvol_macro.py`,
  `tests/test_lowvol_macro.py`; 494 tests pasan.
- [x] **P10.20** Low-vol crypto + overlay de drawdown diario (ficha
  `lowvol-risk-overlay-2026-12-30.md`, trial `t-59c106ef` **rechazado**,
  familia `lowvol_crypto_1d` N=3): base LowVol P10.18; overlay DD>=10% →
  gross 50%, recovery DD<=5%, check diario al cierre, ejecución open siguiente.
  Ret +92.29%, Sharpe 0.88, DD **16.11%** (>15% falla por 1.11 pp), 247 trades,
  fees $176.23, risk_off 1432/2281 días, 9 switches, DSR 0.985; BTC Sharpe 0.70,
  DD 76.63%. Near miss; no se prueban triggers/factores alternativos. Reporte:
  `research/reports/lowvol-risk-overlay-2026-12-30.md`. Infra:
  `research/lowvol_overlay.py`, `scripts/research_lowvol_overlay.py`,
  `tests/test_lowvol_overlay.py`; 496 tests pasan.
- [x] **P10.21** Pairs trading BTC/ETH log-spread (ficha
  `pairs-btc-eth-2026-12-30.md`, trial `t-7853a623` **rechazado**, familia
  nueva `pairs_crypto_1d`): spread ln(BTC/ETH), z 30d, entry ±2, exit |z|≤0.5,
  stop |z|≥3.5, dollar-neutral con vol target 10% por pata, rebalanceo diario,
  fee 0.10%+slippage 0.05%; 2020-09-22→2026-12-20. Ret −29.51%, Sharpe −0.65,
  DD 33.33%, 612 trades, fees $749.44, DSR 0.055; BTC +340.41%, Sharpe 0.70.
  Falla todos los gates; no se prueban otros pares/ventanas/frecuencia.
  Reporte: `research/reports/pairs-btc-eth-2026-12-30.md`. Infra:
  `research/strategies/pairs.py`, `scripts/research_pairs.py`,
  `tests/test_pairs.py`; 498 tests pasan.
- [x] **P10.22** Cartera equal-weight de tres sleeves supervivientes (ficha
  `portfolio-sleeves-2026-12-30.md`, trial `t-14b3d131` **candidate**, familia
  nueva `portfolio_sleeves_1d`): TSMOM combinado (`t-3eac3b52`), carry 11
  (`t-72368609`) y macro P10.15 (`t-a5029a4a`), 1/3 cada uno, rebalanceo
  mensual, ventana común 2020-09-23→2026-11-30 (2255 días). Ret +46.28%, Sharpe
  **2.14**, DD **3.09%**, vol 2.90%, DSR 1.000 (N=1); correlaciones diarias
  0.044/0.272/0.009; con 5bps de rebalanceo ret +46.26%, Sharpe 2.14, DD 3.09%.
  Candidato para paper de cartera, no para el micro $100. Reporte:
  `research/reports/portfolio-sleeves-2026-12-30.md`. Infra:
  `research/portfolio.py`, `scripts/research_portfolio.py`,
  `tests/test_portfolio.py`; 501 tests pasan. **Forward paper iniciado
  2026-12-30**: tracker `portfolio_paper.py` integrado al final de cada ciclo
  paper de `trader.py` (Docker `trader`), libro `state/portfolio_paper.json`
  ($10,000, 1/3 por sleeve), log `state/portfolio_paper_log.jsonl`, histórico
  `state/portfolio_paper_history.csv`; primer ciclo rebalanceado y corriendo;
  502 tests pasan.

## P7 — Micro-capital $100

- [ ] **P7.1** Primera inversión live con caps estrictos (micro-capital $100):
  candidato P10.6 `t-72751d24` (TSMOM combinado micro spot; +17.77%, Sharpe 0.89,
  DD 4.10%, DSR 0.989). Adaptador live spot-only + smoke test sandbox **OK**
  (`micro_trader.py`, `docs/micro-live-adapter.md`). Perfil live separado
  `.env.micro_live` (template `.env.micro_live.example`) + `live-check`
  read-only listo. **2026-12-30**: credenciales live OK y permisos de spot
  trading habilitados (`live-check` solo falla `usdt_free_ge_100`). **Paper
  local P10.6 implementado** (`python micro_trader.py paper`; estado
  `state/micro_paper.json` plano $100, journal `state/trades_micro_paper.csv`;
  sin claves, HALT bloquea compras, fees/slippage simulados). Falta: fondear
  ≥$100 USDT en Spot, señal P10.6 activa (hoy plana) y operación paper
  equivalente registrada (correr `paper` cuando haya señal), cuenta reconciliada
  y confirmación explícita del usuario; controles duros de riesgo (2% por
  operación, stop, DD 10%, reconciliación) siguen. Sin mínimo de semanas en
  paper (recomendación).
