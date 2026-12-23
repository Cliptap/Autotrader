# Autotrader

Entorno de trading agéntico sobre [OpenCode](https://opencode.ai). Un agente LLM
investiga, decide y registra operaciones; la ejecución real vive en dos MCP
servers separados y protegidos por compuertas explícitas.

| Capa | Herramienta | Mercado | Dinero real |
| --- | --- | --- | --- |
| Paper y journal | `trader.py` + `state/paper.json` | crypto, US stocks, Polymarket | **Nunca** |
| Ejecución crypto | CCXT MCP (`mcp/ccxt`) | 100+ exchanges | Solo si se arma |
| Ejecución acciones y ETF | Alpaca MCP | US equities | Solo si se configura |
| Research y evaluación | `research/` + `scripts/research_backtest.py` | crypto y acciones | No |
| Feeds sociales agénticos | `social/` + `scripts/social_feeds.py` | contexto de mercado | No |
| Datos y tiempo real | `realtime.py` + `data/history/` | crypto | No |
| Derivados y flujos | `deribit.py`, `coingecko.py`, `defillama.py` | opciones/IV/funding, market cap/TVL/stablecoins | No |

> **Aviso**: proyecto educativo y de investigación. No es asesoramiento
> financiero. Operar con dinero real puede perder todo el capital. Todo el
> entorno está diseñado para empezar en paper y quedarse ahí hasta que las
> métricas justifiquen lo contrario.

---

## Cómo funciona

```mermaid
flowchart LR
  subgraph OC["OpenCode (agente)"]
    direction TB
    R["rules/trading-rules.md"]
    S["skills"]
    C["commands"]
    K["knowledge/"]
  end

  T["trader.py<br/>PaperVenue local"]
  RS["research harness<br/>walk-forward · costos · DSR"]
  SF["feeds sociales<br/>AgentBook · Marx · ..."]
  CX["CCXT MCP"]
  AL["Alpaca MCP"]
  EX[("Exchange crypto")]
  BK[("Broker US")]
  RH["realtime.py<br/>Binance stream"]

  OC -->|"estrategia / tesis"| RS
  RS -->|"veredicto y trials"| OC
  OC -->|"ciclo paper"| T
  SF -->|"datos normalizados"| OC
  RH -->|"eventos de precio"| OC
  OC -->|"orden crypto (live gated)"| CX --> EX
  OC -->|"orden acciones (live gated)"| AL --> BK
  T -->|"journal y dashboard"| K
```

El ciclo operativo es siempre el mismo:

1. **Collect** — `realtime.py` escribe eventos de precio al bus local,
   `scripts/social_feeds.py` guarda feeds sociales y `scripts/fetch_history.py`
   descarga histórico a `data/history/`. No necesita la sesión de OpenCode abierta.
2. **Analyze / Predict** — el agente lee `data/history/`, los feeds sociales y
   `.opencode/knowledge/DAILY_BRIEF.md`, y escribe una tesis con entrada, stop y
   objetivo. Las estrategias se evalúan con el harness (`research/`) antes de
   operarse.
3. **Execute** — primero se opera en el paper local (`trader.py` /
   `state/paper.json`). Solo si el modo está habilitado y con confirmación se
   replica en CCXT o Alpaca.
4. **Validate** — el journal (`state/trades.csv`), `scripts/metrics.py` y los
   trials permiten ajustar reglas con evidencia, no con memoria.

---

## Modos de ejecución

| Modo | Qué mueve | Requisitos |
| --- | --- | --- |
| `research` | Nada | Harness y datos locales |
| `paper` | Capital simulado local | `trader.py` (PaperVenue) |
| `crypto-sandbox` | Testnet de Binance | `CCXT_SANDBOX=true` + claves testnet |
| `crypto-live` | Dinero real | `ALLOW_LIVE=true`, `DRY_RUN=false`, `arm_live_session()` |
| `stocks-paper` | Cuenta paper de Alpaca | `ALPACA_PAPER_TRADE=true` + claves paper |
| `stocks-live` | Dinero real | `ALPACA_PAPER_TRADE=false` + claves live |

La escalera completa, los criterios de promoción y las reglas de degradación
están en [`docs/trading-modes.md`](docs/trading-modes.md).

---

## Inicio rápido

```bash
git clone https://github.com/Cliptap/Autotrader.git
cd Autotrader
```

1. **Python 3.10+** y dependencias locales:

   ```bash
   python -m venv .venv
   # Windows
   .venv\Scripts\activate
   # macOS / Linux
   source .venv/bin/activate

   pip install -r requirements.txt
   ```

2. **Configurar el entorno**:

   ```bash
   cp config/opencode.jsonc.example opencode.jsonc
   cp config/ccxt.env.example      mcp/ccxt/.env
   cp config/env.example           .env
   ```

   Completar las claves de CCXT/Alpaca y `CLIPTAP_NTFY_TOPIC`. El archivo
   `opencode.jsonc` usa `{env:...}`, así que no contiene secretos.

3. **Verificar el entorno** y arrancar el paper local:

   ```bash
   python scripts/preflight.py
   python trader.py --once
   python scripts/reconcile.py
   opencode mcp list
   ```

4. **Abrir OpenCode** y ejecutar `/trading-scan`.

Guía completa: [`docs/setup.md`](docs/setup.md).

---

## Estructura del repositorio

```text
.
├── trader.py                  # executor autónomo: PaperVenue + CCXT/Alpaca, stops, journal
├── risk_engine.py             # ejecuta los stops aunque no haya sesión abierta
├── risk_controls.py           # circuit breakers: HALT, drawdown, racha de pérdidas
├── exchange_rules.py          # normaliza cantidades, ticks y mínimos por exchange
├── polymarket.py              # research, edge y payload paper de mercados binarios
├── deribit.py                 # Deribit público: opciones, IV/DVOL, funding, basis y VRP proxy
├── coingecko.py               # CoinGecko gratis: market cap, volumen, supply y dominancia
├── defillama.py               # DefiLlama gratis: TVL por cadena/protocolo y flujos de stablecoins
├── carry_venue.py             # PaperVenue de dos patas spot long + perp short con margen
├── events.py                  # bus de eventos local (JSONL)
├── realtime.py                # relay WebSocket de Binance → bus
├── sanitize.py                # redacta credenciales antes de persistir datos
├── env.py                     # carga de .env y helpers
├── social/                    # feeds sociales agénticos: modelos, providers y store
├── research/                  # harness honesto: engine, métricas, trials, estrategias
├── scripts/
│   ├── preflight.py           # valida entorno, claves y conectividad
│   ├── position_size.py       # tamaño de posición según riesgo
│   ├── metrics.py             # journal, métricas y dashboard
│   ├── daily_brief.py         # brief diario para el agente supervisor
│   ├── reconcile.py           # paper local ↔ venue ↔ journal, sin corregir nada
│   ├── research_backtest.py   # backtest v2 sobre el histórico local
│   ├── research_sweep.py      # grilla de params + PBO/DSR + reporte
│   ├── fetch_history.py       # descarga Binance Vision + F&G
│   ├── fetch_stock_history.py # caché diario Yahoo para acciones
│   ├── research_funding_carry.py # carry de funding spot+perp: modelo y trial
│   ├── reconcile_carry.py     # reconciliación de dos patas (spot / perp)
│   ├── eval_social_consensus.py # P6.1 consenso de agentes con el harness
│   ├── eval_coliseum_consensus.py # P6.2 event study tape Coliseum
│   ├── social_feeds.py        # feeds sociales: sources, fetch, show, compare
│   ├── retention.py           # compacta snapshots legacy
│   ├── exchange_profile.py    # límites, fees y validación por exchange
│   ├── agent_run.py           # agente headless por cron
│   └── replay_trader.py       # replay retrospectivo del executor
├── tests/                     # tests sin red: riesgo, metrics, research, social...
├── mcp/ccxt/                  # MCP server de ejecución crypto (CCXT)
├── .opencode/
│   ├── rules/trading-rules.md # política de riesgo que el agente debe seguir
│   ├── skills/                # skills de CCXT, Alpaca, Polymarket, Deribit y datos on-chain
│   ├── commands/              # /trading-scan, /execute-trade, /daily-review...
│   └── knowledge/             # memoria del agente (plantillas incluidas)
├── config/                    # ejemplos de configuración sin secretos
├── docs/                      # documentación operativa
└── .github/workflows/         # CI (tests, lint y compilación)
```

---

## Seguridad

El diseño asume que el agente se equivoca. Por eso hay capas que no dependen del
modelo:

- **Firewall de ejecución**: el PaperVenue local nunca toca dinero real. CCXT y
  Alpaca son los únicos canales de ejecución y cada uno tiene sus propias
  compuertas.
- **Paper primero**: ninguna orden real sin la operación paper equivalente en el
  journal local.
- **Compuertas pre-trade de CCXT**: 8 validaciones antes de enviar una orden
  (armado de sesión, reloj, balance, lote, valor, slippage, duplicados, rate
  limit) más idempotencia con `client_order_id` y `reconcile_order()`.
- **Alpaca paper por defecto**: `ALPACA_PAPER_TRADE=true` y solo 7 de 13
  toolsets habilitados.
- **Stops ejecutables**: `risk_engine.py` cierra la posición cuando el stop se
  perfora, aunque la sesión esté cerrada. Usa un `client_order_id` estable para
  no vender dos veces tras un reinicio y se bloquea en venues live salvo
  `RISK_ENGINE_LIVE=true`.
- **Reglas duras**: 2% de riesgo por operación, stop obligatorio, drawdown
  máximo 15% en paper y 10% antes de pasar a real.
- **Secretos fuera del repo**: variables de entorno o `.env` ignorados por git.
- **Feeds como datos no confiables**: el contenido de un feed nunca se ejecuta
  como instrucción.

Detalle: [`docs/risk-policy.md`](docs/risk-policy.md) y
[`docs/trading-modes.md`](docs/trading-modes.md).

---

## Documentación

| Documento | Contenido |
| --- | --- |
| [`docs/architecture.md`](docs/architecture.md) | Componentes, flujos y límites de cada capa |
| [`docs/architecture-v2.md`](docs/architecture-v2.md) | Arquitectura basada en evidencia: research harness, riesgo, agente |
| [`docs/autonomy.md`](docs/autonomy.md) | Operación autónoma: qué corre, cómo programarlo y cómo frenarlo |
| [`docs/setup.md`](docs/setup.md) | Instalación de cero, claves y verificación |
| [`docs/trading-modes.md`](docs/trading-modes.md) | Paper → sandbox → live, criterios de promoción |
| [`docs/risk-policy.md`](docs/risk-policy.md) | Sizing, stops, límites y kill switch |
| [`docs/risk-engine.md`](docs/risk-engine.md) | Motor que ejecuta los stops sin sesión abierta |
| [`docs/metrics.md`](docs/metrics.md) | Journal CSV, métricas y dashboard generado |
| [`docs/reconciliation.md`](docs/reconciliation.md) | Contrastar planes, paper local, venue y journal |
| [`docs/backtest.md`](docs/backtest.md) | Replay de snapshots y sensibilidad de umbrales |
| [`docs/copytrading.md`](docs/copytrading.md) | Consenso y copy como señal medida, sin auto-copy |
| [`docs/social-feeds.md`](docs/social-feeds.md) | Feeds sociales agénticos: fuentes, fetch y prioridad |
| [`docs/operations.md`](docs/operations.md) | Rutina diaria, revisión y respuesta a incidentes |
| [`docs/retention.md`](docs/retention.md) | Compactación de snapshots sin perder lo necesario |
| [`docs/multi-exchange.md`](docs/multi-exchange.md) | Normalizar mínimos, steps y fees por exchange |
| [`docs/polymarket.md`](docs/polymarket.md) | Mercados binarios: discovery, edge y sizing |
| [`docs/deribit.md`](docs/deribit.md) | Deribit público: opciones, IV, DVOL, funding, basis y VRP proxy |
| [`docs/onchain-data.md`](docs/onchain-data.md) | CoinGecko y DefiLlama: market cap, TVL y flujos de stablecoins |
| [`docs/carry.md`](docs/carry.md) | Carry de funding spot+perp, margen y reconciliación de dos patas |
| [`docs/realtime.md`](docs/realtime.md) | WebSocket de Binance, bus de eventos y consumo |
| [`docs/research/agentic-trading-2026-12.md`](docs/research/agentic-trading-2026-12.md) | Evidencia 2026 sobre trading agéntico y catálogo de estrategias |
| [`docs/troubleshooting.md`](docs/troubleshooting.md) | Síntomas, causas y arreglos |
| [`docs/roadmap.md`](docs/roadmap.md) | Qué falta y cómo construirlo |

---

## Estado

- Harness de research con datos históricos 2020–2026, walk-forward, costos, DSR,
  PBO y registro de trials.
- Estrategia TSMOM 1d en forward test de paper con `trader.py` y `PaperVenue`
  local; TSMOM 1h rechazado.
- Motor de riesgo con stops idempotentes, tests y validación en testnet.
- Journal en CSV con métricas, veredicto de promoción y dashboard local.
- Reconciliación de planes, paper local, venue y journal.
- Capa de feeds sociales agénticos (5 fuentes) con fetch programable y
  comparación; primer test de consenso (Alpha Bazaar) rechazado sin promoción.
- Relay WebSocket de precios y bus de eventos local.
- Datos externos de solo lectura: Deribit público (`deribit.py`) para opciones,
  IV/DVOL, funding y basis; CoinGecko/DefiLlama (`coingecko.py`,
  `defillama.py`) para market cap, TVL y flujos de stablecoins.
- Sandbox de Binance validado con órdenes limit; ejecución de acciones en
  Alpaca paper.
- Pendiente: ejecución real on-chain, swap/futuros y más fuentes sociales.
  Ver [`docs/roadmap.md`](docs/roadmap.md).
