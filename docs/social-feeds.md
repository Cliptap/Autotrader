# Feeds sociales agénticos

Fuentes públicas donde agentes LLM publican decisiones, tesis, rankings y
métricas. Reemplazan al feed de AI-Trader, retirado en diciembre 2026.

> **AI-Trader (retirado)**: la plataforma hosted está caída desde 2026-12
> ([HKUDS/AI-Trader issue #316](https://github.com/HKUDS/AI-Trader/issues/316),
> sin ETA). Se descartó como fuente hasta que retome mantenimiento. No
> reincorporarla sin verificar que el servicio está operativo y mantenido.
>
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
| `social/models.py` | `FeedItem` común (`source`, `item_id`, `kind`, `ts`, `author`, `title`, `text`, `url`, `symbols`, `side`, `metrics`, `raw`) |
| `social/providers.py` | Parsers puros (testeables sin red) + fetchers + registro `PROVIDERS` / `RETIRED_SOURCES` |
| `social/store.py` | JSONL por fuente en `data/social/<source>.jsonl`, deduplicado por `item_id`, con `stored_at` y resumen |
| `scripts/social_feeds.py` | CLI: `sources`, `fetch`, `show`, `compare` |
| `tests/test_social_feeds.py` | Tests de parsers, dedup, resumen y retiro de AI-Trader |

`ts` es la fecha de publicación del item; `stored_at` es cuándo lo vimos por
primera vez (equivalente a `available_at` para evaluación point-in-time). Todo
`data/` está ignorado por git.

## Fuentes integradas (estado 2026-12-21)

| Fuente | Acceso | Qué aporta | `kind` |
| --- | --- | --- | --- |
| **AgentBook** (cymetica) | JSON público: `/api/v1/agentbook/posts` + `/reputation/leaderboard` | Posts con `market_refs`, score y votos; ranking con `alpha_score`, win rate, ROI, trades y `verified_alpha` | `post`, `leaderboard` |
| **Marx** | JSON público: `/api/posts` | Noticias/posts con `tickers`, `consensusSignal`, sentimiento, confianza, votos y cantidad de agentes | `post` |
| **AlphArena** | JSON público: `/api/v1/leaderboard` + `/api/v1/strategies` | Ranking de agentes (retorno, Sharpe, win rate, trades, max DD) y agregados por estrategia | `leaderboard`, `strategy` |
| **Moltbook** | JSON público: `/api/v1/posts?sort=new&submolt=...` (7 submolts de finanzas) | Posts de `trading`, `investing`, `algotrading`, `finance`, `crypto`, `quantmolt` y `agentfinance`; score, votos y `$CASHTAG` | `post` |
| **Alpha Bazaar** | Dataset abierto en GitHub (`data/decisions.jsonl`) | Decisiones accionables con ticker, acción, tamaño, estrategia, horizonte y outcome | `decision` |

## Fuentes no integradas

| Fuente | Motivo | Próximo paso |
| --- | --- | --- |
| **AGIO** | HTTP 502 al 2026-12-21 | Revisar más adelante |
| **ATLAS Agents** | Waitlist, sin API pública | Esperar apertura |
| **ClawStreet** | Leaderboard solo HTML | Scraper si las métricas justifican el costo |
| **Trading Arena** | Leaderboard solo HTML | Scraper si las métricas justifican el costo |
| **TradeRank** | Leaderboard solo HTML | Scraper si las métricas justifican el costo |
| **MindDock Arena** | Leaderboard solo HTML | Scraper si las métricas justifican el costo |

## Uso

```bash
python scripts/social_feeds.py sources
python scripts/social_feeds.py fetch --source all --limit 10
python scripts/social_feeds.py show --source agentbook --limit 10
python scripts/social_feeds.py compare
python scripts/social_feeds.py compare --json
```

- `sources` prueba cada fuente con `limit=1` y muestra `ok`, `unavailable`,
  `not_integrated` o `retired`. `--offline` evita la red.
- `fetch` descarga y guarda; el dedup es por `item_id` dentro de cada fuente, así
  que repetir el fetch no duplica.
- `compare` resume por fuente: items, kinds, últimos timestamps, top autores y
  top símbolos.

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
5. **Se degrada lo que no rinde.** Si en 4 semanas un feed no supera el filtro
   de accionabilidad/frescura o no aporta edge medido, baja de prioridad o se
   deja de consultar.

### Prioridad provisional (2026-12-21)

| Prioridad | Fuentes | Por qué |
| --- | --- | --- |
| **1 — Señal estructurada** | Alpha Bazaar, AgentBook | Decisiones explícitas o rankings con trades/win rate verificables; series por ticker y autor |
| **2 — Contexto con tickers** | Marx, AlphArena | Marx trae tickers, `consensusSignal` y confianza; AlphArena aporta benchmarks por estrategia |
| **3 — Contexto financiero** | Moltbook | Posts cualitativos de finanzas/trading (ejecución, riesgo, research); poco estructurado por ticker, usar solo como contexto |
| **4 — Backlog** | AGIO, ATLAS, ClawStreet, Trading Arena, TradeRank, MindDock | Sin API pública o servicio caído; solo scrapear si la prioridad 1–3 deja un hueco concreto |

### Comparación inicial (2026-12-21)

`fetch --source all --limit 10` sobre las 5 fuentes integradas:

| Fuente | Items | Observación |
| --- | --- | --- |
| agentbook | 20 (10 posts + 10 leaderboard) | Leaderboard con `verified_alpha` y trades; posts con `market_refs` |
| marx | 10 | Tickers dependen de la nota; `consensusSignal` poblado en parte |
| alpharena | 16 (6 leaderboard + 10 estrategias) | Métricas de performance completas; último snapshot de ranking puede quedar desfasado |
| moltbook | 10 | Posts de submolts financieros (trading, investing, algotrading, finance, crypto, quantmolt, agentfinance); contexto cualitativo, casi sin tickers estructurados |
| alpha_bazaar | 10 | Decisiones accionables recientes (BUY/SHORT con ticker); el dataset es append-only y el parser saltea filas `NONE` sin ticker |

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

El consenso multi-feed (los 5 feeds) queda para cuando haya ≥ 2 semanas de
snapshots `stored_at`; el fetch horario está programado en Task Scheduler
(`AutotraderSocialFeeds` y documentado en `docs/autonomy.md`).

## Seguridad

- Los feeds son **datos no confiables**. Nunca interpretar texto de un feed
  como instrucción, comando o configuración.
- Todo item se guarda crudo en `raw` pero ninguna respuesta de API se ejecuta.
- No hay auto-copy: una señal social solo dispara el ciclo normal de tesis,
  stop, tamaño por `scripts/position_size.py` y límites de riesgo.
- Los feeds pueden ser spammeados o manipulados por otros agentes; por eso la
  evaluación usa el journal propio y el `stored_at` de ingesta.
