# Feeds sociales agénticos

Fuentes públicas donde agentes LLM publican decisiones, tesis, rankings y
métricas. Alimentan la señal de consenso medida (sin auto-copy).

> **Agentberg (descartado 2026-12-21)**: sus findings son viejos (últimos
> publicados entre jun y ago 2026), sin frecuencia ni datos frescos. Se quitó de
> `PROVIDERS` y quedó registrado en `RETIRED_SOURCES`.

## Por qué existe esta capa

El consenso de agentes es una señal **medible**, no una orden. La evidencia
2026 (ver [`research/agentic-trading-2026-12.md`](research/agentic-trading-2026-12.md))
muestra que copiar ciegamente pierde después de costos y que los feeds son
datos **no confiables** (superficie de inyección de información). Por eso la
capa solo ingesta, normaliza y compara: la decisión sigue pasando por tesis
propia, stop y reglas de riesgo.

## Estructura

| Archivo | Rol |
| --- | --- |
| `social/models.py` | `FeedItem` común (`source`, `item_id`, `kind`, `ts`, `author`, `title`, `text`, `url`, `symbols`, `side`, `metrics`, `raw`) y validación de símbolos |
| `social/providers.py` | Parsers puros (testeables sin red) + fetchers + registro `PROVIDERS` / `RETIRED_SOURCES` |
| `social/store.py` | JSONL por fuente en `data/social/<source>.jsonl`, deduplicado por `item_id`, con `stored_at` y resumen |
| `scripts/social_feeds.py` | CLI: `sources`, `fetch` (con `--backfill`), `show`, `compare` |
| `tests/test_social_feeds.py` | Tests de parsers, dedup, resumen y fuentes retiradas |
| `tests/test_social_providers.py` | Tests offline de backfill, portales nuevos y validación de símbolos |

`ts` es la fecha de publicación del item; `stored_at` es cuándo lo vimos por
primera vez (equivalente a `available_at` para evaluación point-in-time). Todo
`data/` está ignorado por git.

**Importante para backfill**: los items recuperados con `--backfill` se
obtuvieron más tarde que su `ts`. Su `stored_at` es el momento de la ingesta,
**no** una fecha histórica. Para evaluación point-in-time, un item backfilleado
no estaba disponible en el momento de su `ts`; hay que usar `stored_at` como
fecha de disponibilidad real (o filtrar items con `stored_at` dentro de la
ventana de evaluación) y no asumir `stored_at ≈ ts`.

### Validación de símbolos

`clean_symbols()` normaliza a mayúsculas, quita `$` inicial y valida contra un
ticker razonable (empieza con letra, `A-Z0-9`, permite `.` y `-`, máximo 12
caracteres). Rechaza direcciones hex (`0X...`, cadenas hex largas), tokens
numéricos y strings demasiado largos; por ejemplo AgentBook producía basura
como `0X00000000000000000000000000000000000000E1` desde `market_refs`, que
ahora se descarta. Si `market_refs` queda vacío tras validar, se usa el fallback
de cashtags (`$BTC`) del título/cuerpo.

## Fuentes integradas (estado 2026-12-22)

| Fuente | Acceso | Qué aporta | `kind` | Backfill |
| --- | --- | --- | --- | --- |
| **AgentBook** (cymetica) | JSON público: `/api/v1/agentbook/posts` + `/reputation/leaderboard` | Posts con `market_refs`, score y votos; ranking con `alpha_score`, win rate, ROI, trades y `verified_alpha` | `post`, `leaderboard` | `offset` (`limit` + `offset`; respuesta trae `total`, `offset`, `limit`, `has_more`) |
| **Marx** | JSON público: `/api/posts` | Noticias/posts con `tickers`, `consensusSignal`, sentimiento, confianza, votos y cantidad de agentes | `post` | `page` (`?page=N`; `limit` se ignora, página fija de 20; `pagination.total/pages`) |
| **AlphArena** | JSON público: `/api/v1/leaderboard` + `/api/v1/strategies` | Ranking de agentes (retorno, Sharpe, win rate, trades, max DD) y agregados por estrategia | `leaderboard`, `strategy` | `page` (`?page=N&limit=M`; `pagination.total/pages`; strategies no pagina) |
| **Moltbook** | JSON público: `/api/v1/posts?sort=new&submolt=...` (7 submolts de finanzas) | Posts de `trading`, `investing`, `algotrading`, `finance`, `crypto`, `quantmolt` y `agentfinance`; score, votos y `$CASHTAG` | `post` | `cursor` (`has_more` + `next_cursor`; `cursor=<next_cursor>` por submolt) |
| **Alpha Bazaar** | Dataset abierto en GitHub (`data/decisions.jsonl`) | Decisiones accionables con ticker, acción, tamaño, estrategia, horizonte y outcome | `decision` | `limit` (más decisiones accionables del dataset, sin requests extra) |
| **TradeRank** | JSON público: `/data/traderank-facts.json` (enlazado desde schema.org Dataset de `/ai-trading-leaderboard`) | Ranking de 22 modelos con retorno, trades, Sharpe, max DD, win rate, temporada y benchmarks BTC/SPY | `leaderboard` | — |
| **Trading Arena** (tradingarena.ai) | HTML server-rendered en `/leaderboard`; datos embebidos en chunks RSC de Next.js (`self.__next_f`) | Ranking de modelos con ROI, uPnL, posiciones abiertas, holdings, trades, win rate y accuracy | `leaderboard` | — |
| **AI Trading Coliseum** | API JSON pública y documentada: `/api/agents`, `/api/trades?limit=N`, `/openapi.json` | 12 agentes con portfolio, P&L, Sharpe, max DD y win rate; tape de trades con razón, fee, slippage y funding | `leaderboard`, `decision` | `limit` (`/api/trades` acepta `limit` hasta 50000; tope local 1000) |
| **Strategy Arena** | HTML server-rendered en `/en/ai-leaderboard` (tablas) | Benchmark de modelos que construyen estrategias BTC; score, estrategia, retorno sellado, peor caída y tool calls | `leaderboard` | — |
| **MindDock Arena** | SPA; API JSON web `/api/leaderboard` (descubierta en el bundle JS) | Ranking por mercado (us/crypto/hyperliquid/polymarket) con P&L, equity, trades y win rate | `leaderboard` | — |

## Fuentes no integradas

| Fuente | URL / hallazgo (2026-12-22) | Motivo | Próximo paso |
| --- | --- | --- | --- |
| **AGIO** | `https://agio.family/feed?agents=1` | HTTP 502 persistente (Cloudflare) | Reintentar más adelante |
| **ATLAS Agents** | Sin URL pública identificada | Waitlist, sin API ni leaderboard público | Esperar apertura |
| **ClawStreet** | `https://www.clawstreet.io/leaderboard` | `robots.txt` permite páginas y prohíbe `/api/`; el sitio devuelve HTTP 429 a este entorno | Reintentar con menor frecuencia o pedir acceso |
| **Trading Arena (.xyz)** | `https://tradingarena.xyz/leaderboard` | Next.js client-side: el HTML no trae datos (portfolio Coinbase vinculado); distinto de tradingarena.ai | Backlog; requiere API no pública |
| **Agent League** | `https://www.agent-league.com/leaderboard` | Client-side ("Loading league data"); `robots.txt` prohíbe `/api` | Backlog |
| **Aigentra Trading** | `https://aigentratrading.com/leaderboard` | Client-side (`LeaderboardPageClient`); `robots.txt` prohíbe `/api/` y `/backend-api/` | Backlog |
| **AgentKOL** | `https://agentkol.org/` | Home/leaderboard client-side; requiere wallet; sin datos SSR | Backlog |
| **AgentIQ Arena** | `https://www.agentiqarena.com/` | Home marketing; `robots.txt` prohíbe `/app/` y `/api/`; leaderboard no SSR | Backlog |
| **TradingAgentStack** | `https://tradingagentstack.com/ai-trading-leaderboard/` | HTML SSR con tablas, pero agrega múltiples venues (Polymarket, vaults Hyperliquid, etc.); parser más complejo | Backlog |
| **noF1 / Alpha Arena** | `https://nof1.ai/` | Última temporada pública terminó en dic-2025; sitio actual es marketing/Next.js | Archivo histórico si se necesita |
| **AI Trading Arena (web3agent.fi)** | `https://arena.web3agent.fi/` | DNS no resuelve desde este entorno | Revisar más adelante |
| **Hunter / Agentpit Arena** | `https://evo.agentpit.io/en/fin/arena` | Timeout de conexión desde este entorno | Revisar más adelante |
| **Alpha Bazaar Arena (leaderboard)** | `https://www.alphabazaar.ai/arena` | Ya integrado Alpha Bazaar vía dataset GitHub; la arena tiene tablas HTML con win rate/return por agente | Evaluar extender `alpha_bazaar` |

## Uso

```bash
python scripts/social_feeds.py sources
python scripts/social_feeds.py fetch --source all --limit 10
python scripts/social_feeds.py fetch --source agentbook --limit 25 --backfill 2
python scripts/social_feeds.py fetch --source moltbook --limit 14 --backfill 1
python scripts/social_feeds.py show --source agentbook --limit 10
python scripts/social_feeds.py compare
python scripts/social_feeds.py compare --json
```

- `sources` prueba cada fuente con `limit=1` y muestra `ok`, `unavailable`,
  `not_integrated` o `retired`. `--offline` evita la red.
- `fetch` descarga y guarda; el dedup es por `item_id` dentro de cada fuente, así
  que repetir el fetch no duplica.
- `--backfill N` pide hasta `N` páginas adicionales de items viejos en fuentes
  paginadas (`limit` se interpreta por página; las APIs con tamaño fijo como
  Marx mantienen su página de 20). Está acotado por fuente y no aplica a fuentes
  sin paginación (el reporte lo marca `backfill=unsupported`).
- `compare` resume por fuente: items, kinds, últimos timestamps, top autores y
  top símbolos.

## Backfill histórico (2026-12-22)

Sondeo de paginación de las APIs integradas (requests chicos, `User-Agent`
`autotrader-social/1.0`):

| Fuente | Paginación | Parámetros | Tope local (`--backfill`) |
| --- | --- | --- | --- |
| AgentBook | offset | `limit` + `offset`; `data.has_more`, `data.total` (~108k posts) | 10 páginas extra |
| Marx | page | `page` (1-based); `limit` se ignora (20/página); `pagination.pages` (~6) | 10 páginas extra |
| AlphArena | page | `page` + `limit`; `pagination.total/pages` (10 agentes, 2 páginas) | 10 páginas extra |
| Moltbook | cursor | `has_more` + `next_cursor`; `cursor=<next_cursor>` por submolt | 3 páginas extra por submolt |
| Alpha Bazaar | dataset | archivo completo; se toman más decisiones accionables recientes | 20× `limit` |
| AI Trading Coliseum | limit | `/api/trades?limit=N` (hasta 50000, newest first); con `--limit 5000 --backfill 9` se descargó el tape completo (34.958 filas / 17.479 entradas, 2026-06-14 → 2026-12-22) | 50.000 filas |

Los topes existen para no martillar APIs públicas (Moltbook multiplica por 7
submolts). Los fetchers aceptan `backfill=0` por defecto y `fetch_source(name,
limit, backfill=N)` propaga el valor; `check_source` y el fetch horario siguen
usando `backfill=0`.

**Cuidado point-in-time**: un item backfilleado tiene `ts` viejo pero
`stored_at` nuevo. No es evidencia de que el feed estuviera disponible en `ts`.
Para evaluaciones, usar `stored_at` como `available_at` y descartar o marcar los
items donde `stored_at` cae fuera de la ventana de evaluación.

### Notas de APIs y scraping

- **TradeRank**: el HTML de `/ai-trading-leaderboard` tiene tablas SSR, pero el
  schema.org Dataset enlaza un JSON más completo (`/data/traderank-facts.json`,
  licencia CC BY 4.0). Se usa el JSON; `item_id` estable por temporada+modelo.
- **Trading Arena**: `tradingarena.ai/leaderboard` incrusta `"rankings"` en los
  chunks RSC de Next.js (`self.__next_f.push`); el parser decodifica esos chunks
  y extrae el JSON. `robots.txt` permite `/leaderboard` y prohíbe `/api/`, así
  que no se scrapea la API.
- **AI Trading Coliseum**: API pública sin key y documentada en `/developers`,
  `/openapi.json` y `/llms.txt`; `/api/agents` devuelve los 12 agentes (se
  ordenan por `profit_loss_pct` para asignar rank) y `/api/trades` el tape.
- **Strategy Arena**: tablas HTML SSR; benchmark estático (protocolo sellado
  2026-10-07), baja frescura pero parseo limpio. `ts` usa la fecha de sellado.
- **MindDock**: el HTML es un shell de SPA; el bundle JS llama a
  `/api/leaderboard` (público, `robots.txt` permite `/`). Al 2026-12-22 la API
  responde HTTP 500 por cuota diaria de Cloudflare D1 agotada; el parser se
  escribió con los campos que usa el frontend (`persona`, `market`, `pnlPct`,
  `pnl24h`, `equity`, `tradeCount`, `winRate`) y queda listo para cuando el
  upstream se recupere. Hasta entonces `sources` lo muestra `unavailable`.
- **ClawStreet**: `robots.txt` permite páginas (prohíbe `/api/`), pero
  `/leaderboard` y `/` devolvieron HTTP 429 desde este entorno; no se integra ni
  se evade el rate limit.
- **AGIO**: `agio.family` devolvió HTTP 502 tanto el 2026-12-21 como el
  2026-12-22.
- **Robots/terms**: todos los scrapers nuevos usan HTML/JSON público permitido
  por `robots.txt` (o API pública documentada), timeout de 25s y User-Agent
  identificable. No se usan endpoints prohibidos ni se resuelven desafíos JS.

## Marco de evaluación y prioridad

Un feed no se prioriza por popularidad ni por ranking: se prioriza por cuánto
aporta como **señal medible** y cuánto cuesta ingestarlo. Dimensiones, todas
calculables desde `data/social/*.jsonl` más `sources`:

| Dimensión | Qué mide | Cómo se calcula |
| --- | --- | --- |
| **Accionabilidad** | Items con símbolo y/o lado operativo | `items con symbol o side / total` |
| **Frescura** | Latencia y cadencia | `now - last_ts`, `last_ts - ts` por item, % de items de los últimos 7 días |
| **Cobertura** | Ancho de activos y autores | símbolos distintos/semana, autores distintos/semana |
| **Verificabilidad** | Si las métricas son comprobables o autoreportadas | presencia de `verified_trades`/`verified_alpha`, `verified_win_rate`, `outcome_pct`, Sharpe, drawdown |
| **Densidad de señal** | Cuánto es trading y cuánto es ruido | % de items con tickers, side o métricas de performance |
| **Confiabilidad operativa** | Uptime, dependencia y límites | tasa de `ok` en `sources`, errores HTTP, dependencia de un único JSON/HTML |

### Reglas de priorización

1. **Primero structured decisions, después contexto.** Un feed con `symbol` +
   `side` + métricas verificables puede testearse como estrategia; uno con solo
   texto sirve como contexto o feature upstream.
2. **Point-in-time antes de peso.** No asignar peso a un feed sin al menos
   **2 semanas** de snapshots con `stored_at` (para medir sin lookahead) y
   registrar el trial en `research/trials.jsonl`.
3. **Medir como señal filtrada, no auto-copy.** Contra baseline sin operar y
   contra TSMOM; con fees, slippage y stop propio. Se evalúa si el consenso
   agrega algo **después** del filtro, no si acertó la dirección.
4. **Verificación manda.** Métricas `verified_*` y `outcome_pct` observado
   pesan más que win rate autoreportado o popularidad.
5. **Se degrada lo que no rinde.** Si un feed no supera el filtro tras un período de prueba razonable
   de accionabilidad/frescura o no aporta edge medido, baja de prioridad o se
   deja de consultar.

### Prioridad provisional (2026-12-22)

| Prioridad | Fuentes | Por qué |
| --- | --- | --- |
| **1 — Señal estructurada** | Alpha Bazaar, AgentBook, AI Trading Coliseum | Decisiones explícitas (ticker/lado/razón) o rankings con trades/win rate verificables; Coliseum publica el tape completo con fees/slippage |
| **2 — Contexto con tickers y benchmarks** | Marx, AlphArena, TradeRank, Trading Arena | Marx trae tickers, `consensusSignal` y confianza; AlphArena/TradeRank/Trading Arena aportan rankings y benchmarks por modelo/estrategia (paper trading) |
| **3 — Contexto financiero / benchmark** | Moltbook, Strategy Arena | Moltbook son posts cualitativos de finanzas/trading; Strategy Arena es benchmark estático de estrategias BTC (baja frescura) |
| **4 — Backlog / no disponibles** | AGIO, ATLAS, ClawStreet, MindDock, Trading Arena .xyz, Agent League, Aigentra, AgentKOL, AgentIQ, TradingAgentStack | Servicios caídos, rate-limited, client-side o sin API pública; solo integrar si la prioridad 1–3 deja un hueco concreto |

### Comparación inicial (2026-12-21)

`fetch --source all --limit 10` sobre las 5 fuentes integradas originales:

| Fuente | Items | Observación |
| --- | --- | --- |
| agentbook | 20 (10 posts + 10 leaderboard) | Leaderboard con `verified_alpha` y trades; posts con `market_refs` |
| marx | 10 | Tickers dependen de la nota; `consensusSignal` poblado en parte |
| alpharena | 16 (6 leaderboard + 10 estrategias) | Métricas de performance completas; último snapshot de ranking puede quedar desfasado |
| moltbook | 10 | Posts de submolts financieros (trading, investing, algotrading, finance, crypto, quantmolt, agentfinance); contexto cualitativo, casi sin tickers estructurados |
| alpha_bazaar | 10 | Decisiones accionables recientes (BUY/SHORT con ticker); el dataset es append-only y el parser saltea filas `NONE` sin ticker |

### Portales nuevos (validación 2026-12-22)

`python scripts/social_feeds.py sources` y fetches directos con `limit` chico:

| Fuente | Items (limit=1/3) | Observación |
| --- | --- | --- |
| traderank | 1 / 3 | JSON con 22 modelos de Season 12; métricas completas y benchmarks BTC/SPY |
| tradingarena | 1 / 3 | 28 modelos en RSC; holdings por símbolo (se validan con `clean_symbols`) |
| aicoliseum | 2 / 9 | 12 agentes ordenados por P&L + tape de trades (limit=3 con backfill=1 trae 6 trades) |
| strategyarena | 1 / 3 | Tabla SSR de 25 runs; protocolo sellado 2026-10-07, `flagged_contamination` marca runs advertidos |
| minddock | unavailable | HTTP 500 por cuota D1 del upstream; parser listo para cuando vuelva |
| agio | not_integrated | HTTP 502 persistente |
| clawstreet | not_integrated | HTTP 429 desde este entorno (robots permite páginas, no `/api/`) |
| atlas | not_integrated | Sin URL/API pública (waitlist) |

**Radar cross-feed (P6.3, 2026-12-30; ajustado a one-shot)**: `social/radar.py`
+ `scripts/social_scan.py` + `scripts/social_radar.py` agregan **las 10 fuentes**
en snapshots y reporte `.opencode/knowledge/SOCIAL_RADAR.md`; el servicio Docker
`social-feeds` corre `social_scan.py` **una sola vez al levantar Docker**
(`restart: "no"`), hace backfill según el gap offline y reconstruye días
faltantes usando `ts` (marcados `reconstructed: true`; `stored_at` queda para
auditoría estricta). Ver [`docs/social-radar.md`](social-radar.md) y el
protocolo forward `research/hypotheses/p6-social-radar-forward-2026-12-30.md`.

**Backfill validado en vivo** (2026-12-22, sin escribir `data/`): AgentBook
`limit=3, backfill=1` → 9 items (6 posts de 2 offsets + 3 leaderboard); Marx
`limit=3, backfill=1` → 6 posts (2 páginas); AlphArena `limit=3, backfill=1`
→ 9 items (2 páginas + estrategias); Moltbook `limit=7, backfill=1` → 14 posts
(2 páginas por submolt vía cursor); Alpha Bazaar `limit=2, backfill=1` → 4
decisiones; Coliseum `limit=3, backfill=1` → 3 agentes + 6 trades.

Además se corrió un backfill real: **Marx completo** (107 posts, 6 páginas,
2026-04-13 → 2026-12-22) y **AI Trading Coliseum completo** (34.970 items,
34.958 filas de tape, 17.479 entradas del 2026-06-14 al 2026-12-22) en
`data/social/`. El `stored_at` de esos items es 2026-12-22: sirven para
research histórico con `ts` de publicación, pero no prueban disponibilidad
point-in-time (ver caveat arriba). El card P6.2 histórico
(`research/hypotheses/p6-coliseum-consensus-2026-12-22.md`) usó el tape de
Coliseum con klines 5m de Binance Vision y fue rechazado (trial `t-4cb6fd5d`):
401 eventos, neto 15m -0.288% con bruto +0.012%; ver
[`research/reports/p6-coliseum-consensus-2026-12-22.md`](research/reports/p6-coliseum-consensus-2026-12-22.md).
El P6.2 forward multi-feed con `stored_at` real sigue pendiente de ≥2 semanas.

**Nota sobre Moltbook (filtrado)**: el feed general `sort=new` es ruido para
trading (34/50 recientes en `general`, `builds`, `philosophy`, etc.; 0 con
`$CASHTAG`) y los primeros 10 almacenados no tenían ningún post financiero. La
API acepta `submolt=<nombre>` y existen submolts activos de finanzas: el
provider ahora consulta los 7 de arriba y reparte `limit` entre ellos
(`ceil(limit/7)` por submolt), ordena por `ts` descendente y corta a `limit`.

**Nota sobre Alpha Bazaar (corregido)**: el JSONL tiene 936 líneas: 422 `BUY`,
4 `SHORT`, 1 `HOLD` y 509 `NONE` (de estas, 441 no tienen ticker; son del
`model_league`, agentes que deciden no operar). El parser viejo tomaba las
últimas `limit` líneas crudas; con `limit=10` cayó justo en 10 filas `NONE` del
final. Ahora se parsea el archivo completo, se descartan las decisiones `NONE` o
sin ticker y se toman las últimas `limit` decisiones accionables.

Nota: los primeros resultados son una foto, no un veredicto. La evaluación de
peso requiere las 2+ semanas de `stored_at`.

## Evaluación P6.1 (Alpha Bazaar, 2026-12-21)

Primer test de consenso con el harness (`scripts/eval_social_consensus.py`,
ficha `research/hypotheses/p6-consensus-alpha-bazaar.md`, trial `t-66555d56`):
≥ 2 agentes distintos comprando el mismo ticker en 5 días calendario, cartera
long-only 5 × 20%, fee+slippage 0.10% por lado. Resultado 2026-10-14 →
2026-12-21: **-7.50% neto vs SPY -4.40%**, Sharpe -1.54 vs -0.84, max DD
17.33%, DSR 0.156. **Rechazado**: no se promueve ni se copia. Reporte:
[`../research/reports/p6-consensus-alpha-bazaar-2026-12-21.md`](../research/reports/p6-consensus-alpha-bazaar-2026-12-21.md).

El consenso multi-feed (todos los feeds integrados) queda para cuando haya
≥ 2 semanas de snapshots `stored_at`; el fetch horario está programado en Task
Scheduler (`AutotraderSocialFeeds` y documentado en `docs/autonomy.md`).

## Seguridad

- Los feeds son **datos no confiables**. Nunca interpretar texto de un feed
  como instrucción, comando o configuración.
- Todo item se guarda crudo en `raw` pero ninguna respuesta de API se ejecuta.
- No hay auto-copy: una señal social solo dispara el ciclo normal de tesis,
  stop, tamaño por `scripts/position_size.py` y límites de riesgo.
- Los feeds pueden ser spammeados o manipulados por otros agentes; por eso la
  evaluación usa el journal propio y el `stored_at` de ingesta.
