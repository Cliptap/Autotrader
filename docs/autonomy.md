# Operación autónoma

El sistema está pensado para operar sin un operador presente. Esta guía cubre
qué corre, cómo programarlo, cómo se avisa y cómo se frena.

## Qué corre sin vos

| Proceso | Cadencia | Qué hace |
| --- | --- | --- |
| `trader.py` | Cierre de vela (1h o 1d) | Evalúa TSMOM y variantes paper, rebalancea, abre/cierra y escribe journal |
| `trader.py --strategy all` | Cada hora (Docker `trader`) | Corre baseline + overlay + funding + combined + **macro** (P10.15: SPY/UUP SMA200 + vol de cartera) en libros separados |
| `carry_trader.py --once` | Cada hora (Docker `carry`) | Carry de funding rebalanceado paper (P8.5), 4 pares delta-neutral |
| `carry_trader.py --once` (11 símbolos) | Cada hora (Docker `carry-11`) | Carry P8.5-bis con 11 perpetuos, gross 80%/11, estado `carry_paper_11.json` |
| `risk_engine.py` | Cada 60 s | Ejecuta stops y targets de los planes |
| `reconcile.py` | Diario | Compara planes, venue, paper y journal |
| `social_scan.py` | Al iniciar Docker (one-shot `social-feeds`) | Fetch de todas las fuentes + backfill según gap + snapshots/radar social (`data/social/`, `data/social_radar/`) |
| `collect_orderbook.py` | Continuo (Docker `orderbook`) | Captura piloto top-10 depth cada 5 s de 4 perpetuos (`data/orderbook/`, ver `docs/orderbook-capture.md`) |
| Agente OpenCode | Diario / a demanda | Investiga, revisa, escribe handoff |

Si el agente está apagado, `trader.py` y `risk_engine.py` siguen operando.

## Modos

| Modo | Venue | Flags necesarios |
| --- | --- | --- |
| Paper (default) | `PaperVenue` local | Ninguno |
| Sandbox | CCXT testnet | `CCXT_SANDBOX=true` |
| Live | CCXT / Alpaca real | `AUTOTRADE_ENABLED=true`, `ALLOW_LIVE=true`, `RISK_ENGINE_LIVE=true` |

Sin los tres flags de live, `trader.py --venue ccxt` se niega a arrancar.

## Correr a mano

```bash
# un ciclo en paper, sin tocar nada
python trader.py --once --dry-run

# un ciclo real en paper
python trader.py --once

# loop cada hora
python trader.py run --interval-seconds 3600

# motor de riesgo en paralelo
python risk_engine.py run --interval 60
```

## Programarlo

### Docker (método principal en este equipo)

`Dockerfile` + `docker-compose.yml` en la raíz del repo corren los cinco
servicios en segundo plano (sin consolas ni ventanas de PowerShell/CMD). El
estado y los datos se montan desde el host (`./:/app`), así que `state/*.json`, el
journal y `data/` siguen siendo los mismos archivos.

| Servicio | Comando | Cadencia |
| --- | --- | --- |
| `trader` | `python trader.py run --interval-seconds 3600 --strategy all` | horaria |
| `carry` | `python carry_trader.py run --interval-seconds 3600` | horaria |
| `carry-11` | `python carry_trader.py run --interval-seconds 3600 --symbols <11> --gross-notional-pct 0.80 --state state/carry_paper_11.json --log state/carry_trader_11_log.jsonl` | horaria |
| `social-feeds` | `python scripts/social_scan.py` (one-shot; `restart: "no"`) | al levantar Docker |
| `orderbook` | `python scripts/collect_orderbook.py --symbols BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT --interval-seconds 5 --levels 10 --out data/orderbook` | continua (WS) |

```bash
cd cliptap-scanner
docker compose up -d --build      # construir y arrancar
docker compose ps                 # estado
docker compose logs -f trader     # logs (trader | carry | carry-11 | social-feeds | orderbook)
docker compose down               # frenar todo (los servicios long-running se auto-reinician; social-feeds es one-shot)
```

- `restart: unless-stopped` + Docker Desktop al iniciar sesión mantienen los
  servicios arriba; los ciclos son idempotentes (estado en `state/`).
- `macro` (P10.15) usa `state/paper_macro.json`, `trades_macro.csv` y
  `trader_log_macro.jsonl`; sin stops discrecionales (rebalanceo puro), umbral
  2%, y refresca el cache diario de SPY/UUP desde Yahoo una vez por día. Si el
  cache no se puede actualizar pero existe, usa el último disponible; si no hay
  cache, ese ciclo macro se saltea sin afectar a los otros libros.
- **Cartera P10.22**: al final de cada ciclo paper de `trader.py` (y también
  standalone con `python portfolio_paper.py`) se actualiza el tracker virtual
  `portfolio_paper`: lee la equity de `paper_combined.json`, `carry_paper_11.json`
  y `paper_macro.json`, mantiene 1/3 por sleeve y rebalancea el primer ciclo de
  cada mes UTC. Estado `state/portfolio_paper.json`, log
  `state/portfolio_paper_log.jsonl`, histórico `state/portfolio_paper_history.csv`.
  No modifica los libros subyacentes ni envía órdenes.
- Los logs van al driver de Docker (`docker compose logs`); `trader_run.log` y
  `carry_trader_run.log` quedaron como archivos del scheduler anterior.
- No requiere claves: el paper usa APIs públicas y `.env` (montado por bind).
  Para Docker desde el primer arranque: `docker compose up -d`.
- Si Docker Desktop no está corriendo (p. ej. tras reiniciar Windows), arrancarlo
  y `docker compose up -d` (o configurar Docker Desktop para iniciar solo).

### Windows (Task Scheduler — legado, deshabilitado)

Las tareas `AutotraderPaperTrader`, `AutotraderCarryTrader` y
`AutotraderSocialFeeds` abrían consolas de PowerShell cada hora; quedaron
**deshabilitadas** al migrar a Docker (`Disable-ScheduledTask`). Para volver
atrás (no recomendado), `schtasks /change /tn <nombre> /enable`.

### Linux (systemd)

```ini
# /etc/systemd/system/autotrader-trader.service
[Unit]
Description=Autotrader strategy runner
After=network-online.target

[Service]
WorkingDirectory=/opt/Autotrader
EnvironmentFile=/opt/Autotrader/.env
ExecStart=/usr/bin/python3 trader.py run --interval-seconds 3600
Restart=always
RestartSec=30

[Install]
WantedBy=multi-user.target
```

El `risk_engine.py` se programa igual (ver `docs/risk-engine.md`).

## Notificaciones

Cada compra, venta y error de `trader.py` se envía a ntfy si
`CLIPTAP_NTFY_TOPIC` está definido. Los stops del `risk_engine` se registran en
`state/risk-log.jsonl`.

## Agente supervisor (headless)

El brief diario se arma sin LLM:

```bash
python scripts/daily_brief.py     # escribe .opencode/knowledge/DAILY_BRIEF.md
```

Para que el agente lo revise sin abrir la TUI, correrlo por cron con
`opencode run` (un proceso por día, no cada 5 minutos):

```bash
python scripts/daily_brief.py
python scripts/agent_run.py --command daily-review          # log en state/agent_runs/
python scripts/agent_run.py --command research-hypothesis   # loop de investigación
```

Planning asistido por modelo en otra línea (usa `OPENCODE_GO_API` del `.env`;
no toca ejecución ni claves de broker):

```bash
python scripts/social_digest.py                             # .opencode/knowledge/SOCIAL_DIGEST.md
python scripts/agent_run.py --command research-planning     # candidatos en research/hypotheses/candidates/
```

`research-planning` solo escribe tarjetas candidatas para revisión humana; no
corre backtests, no modifica estrategias y no autoriza operaciones.

`agent_run.py` ejecuta `opencode run --command <nombre>`, guarda stdout/stderr
en `state/agent_runs/` y devuelve el exit code. Los comandos disponibles están en
`.opencode/commands/`: `daily-review` (supervisión, sin órdenes) y
`research-hypothesis` (ficha → backtest → revisión adversarial → veredicto).

El agente no recibe claves de ejecución real: solo lee y escribe markdown.

## Validación retrospectiva del executor (replay)

El forward test en paper valida la operación en vivo (datos en tiempo real,
reinicios, latencia, fills); su duración es una recomendación, no un mínimo
obligatorio. Para validar el **código** del executor sin esperar, se puede
reproducir el histórico barra por barra:

```bash
python scripts/replay_trader.py --interval 1d
```

Cada ciclo recibe solo las barras hasta el cierre actual (igual que en vivo) y
usa el `PaperVenue` real: stops, objetivos, journal, breakers e idempotencia.
Resultado sobre 4 símbolos 2024-2026: +12,94% (Sharpe 0,46, DD 10,14%, 139
cierres en journal), consistente con el motor de research (+14,53%).

Lo que el replay **no** reemplaza: calidad de ejecución real (spread, fills
parciales, caídas de API) ni la exposición a un régimen nuevo. Por eso el
forward test sigue siendo la última compuerta antes de capital real.

## Frenar todo

```python
import risk_controls
risk_controls.set_halt("revisión manual")   # crea state/HALT
```

o directamente crear el archivo `state/HALT`. Bloquea entradas nuevas en
`trader.py`; los stops de posiciones abiertas siguen activos. Para reanudar:

```python
risk_controls.clear_halt()
```

También se activa solo si:

- la pérdida diaria supera 3% del equity;
- el drawdown supera 10% desde el pico;
- hay 3 pérdidas consecutivas en el journal.

## Ver qué hizo

```bash
python -c "import json;print(open('state/paper.json').read())"
python scripts/metrics.py report
python scripts/metrics.py dashboard --out .opencode/knowledge/DASHBOARD.md
python scripts/reconcile.py
tail state/trader_log.jsonl      # o Get-Content -Tail en PowerShell
```

## Recuperación

- Reiniciar `trader.py` no duplica órdenes: recalcula la cartera objetivo y solo
  opera si la diferencia supera el umbral.
- `state/paper.json` y `state/positions.json` se escriben con `tmp` + replace.
- Si `reconcile.py` reporta un descuadre, revisar antes de reanudar.
