# Instalación

Guía completa para levantar el entorno desde cero. Al final hay una checklist
para verificar que nada quedó a medias.

## Requisitos

| Componente | Versión | Para qué |
| --- | --- | --- |
| Python | 3.10+ | Executor, research, MCP de CCXT, scripts |
| [OpenCode](https://opencode.ai/docs/) | última | Agente |
| [uv](https://docs.astral.sh/uv/) | última | Ejecutar el MCP de Alpaca con `uvx` |
| Git | cualquiera | Clonar el repo |
| [ntfy](https://ntfy.sh) (app móvil) | — | Notificaciones push |
| Cuenta Alpaca paper | gratis | Acciones y ETF |
| Cuenta Binance testnet | gratis | Sandbox crypto |

---

## 1. Clonar e instalar dependencias

```bash
git clone https://github.com/Cliptap/Autotrader.git
cd Autotrader

python -m venv .venv
```

Activar el entorno:

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
source .venv/bin/activate
```

Instalar dependencias del entorno local:

```bash
pip install -r requirements.txt
```

El MCP de CCXT tiene sus propias dependencias (no se instalan acá):

```bash
pip install -r mcp/ccxt/requirements.txt
```

---

## 2. Crear la configuración base

```bash
cp config/opencode.jsonc.example opencode.jsonc
cp config/ccxt.env.example      mcp/ccxt/.env
cp config/env.example           .env
```

`opencode.jsonc` no contiene secretos: usa `{env:VARIABLE}`. Los valores reales
van en variables de entorno o en los archivos `.env`, que están en `.gitignore`.

---

## 3. Cuenta paper local (PaperVenue)

No hay que registrar ninguna cuenta remota: el paper trading vive en
`state/paper.json` y se opera con `trader.py` (fills simulados, fees, slippage,
stops y journal en `state/trades.csv`).

```bash
python trader.py --once
python scripts/reconcile.py
```

Capital inicial por defecto: $10,000 simulados. Para correrlo cada hora, ver
[`docs/autonomy.md`](autonomy.md).

---

## 4. Variables de entorno

| Variable | Obligatoria | Default | Usada por |
| --- | --- | --- | --- |
| `CLIPTAP_NTFY_TOPIC` | No | `cliptap-alerts` | notificaciones de `trader.py` |
| `ALPACA_API_KEY` | Para acciones | — | MCP de Alpaca |
| `ALPACA_SECRET_KEY` | Para acciones | — | MCP de Alpaca |
| `ALPACA_PAPER_TRADE` | No | `true` | MCP de Alpaca |
| `ALPACA_TOOLSETS` | No | 7 toolsets | MCP de Alpaca |
| `CCXT_*` | Para crypto | ver abajo | MCP de CCXT (lee `mcp/ccxt/.env`) |
| `AUTOTRADE_ENABLED` | No | `false` | `trader.py` (bloqueo live) |
| `ALLOW_LIVE` | No | `false` | `trader.py` (bloqueo live) |
| `RISK_ENGINE_LIVE` | No | `false` | `risk_engine.py` (venues live) |
| `RISK_POLL_INTERVAL` | No | `60` | `risk_engine.py` |

Configurarlas de forma persistente:

```powershell
# Windows: aplica a procesos nuevos
setx CLIPTAP_NTFY_TOPIC "cliptap-alerts"
setx ALPACA_API_KEY "PK..."
setx ALPACA_SECRET_KEY "..."
```

```bash
# macOS / Linux (~/.zshrc o ~/.bashrc)
export CLIPTAP_NTFY_TOPIC="cliptap-alerts"
export ALPACA_API_KEY="PK..."
export ALPACA_SECRET_KEY="..."
```

Alternativa sin variables globales: reemplazar `{env:ALPACA_API_KEY}` por
`{file:secrets/alpaca_api_key}` en `opencode.jsonc` y guardar cada valor en un
archivo dentro de `secrets/` (ignorado por git).

---

## 5. Configurar el MCP de crypto (CCXT)

### Sandbox (recomendado para empezar)

1. Crear claves en <https://testnet.binance.vision> (gratis, sin depósito).
2. Editar `mcp/ccxt/.env`:

```dotenv
CCXT_EXCHANGE=binance
CCXT_SANDBOX=true
CCXT_API_KEY=clave_testnet
CCXT_SECRET=secreto_testnet

ALLOW_LIVE=false
DRY_RUN=true
MAX_ORDER_VALUE_USD=100
MIN_NOTIONAL_USD=10
MAX_SLIPPAGE_PCT=1.0
CLOCK_MAX_DRIFT_MS=5000
DEDUP_WINDOW_SECONDS=30
RATE_LIMIT_ORDER_SEC=2.0
```

3. Verificar la conexión:

```bash
python mcp/ccxt/server.py --healthcheck
```

4. Ver las reglas reales del exchange y validar la cantidad:

```bash
python scripts/exchange_profile.py profile --symbol BTC/USDT
python scripts/exchange_profile.py check --symbol BTC/USDT --qty 0.0002 --price 60000
```

Los límites completos y las 8 compuertas están en
[`docs/trading-modes.md`](trading-modes.md). Para operar en otro exchange, ver
[`docs/multi-exchange.md`](multi-exchange.md).

### Live

No se configura hasta cumplir los criterios de promoción. Cuando llegue el
momento, se cambian las claves y se habilitan `ALLOW_LIVE=true` y
`DRY_RUN=false`. Aun así, cada sesión real requiere `arm_live_session()`.

---

## 6. Configurar el MCP de acciones (Alpaca)

1. Crear cuenta paper en <https://app.alpaca.markets/paper/dashboard/overview>.
2. Generar claves (paper).
3. Exportarlas como `ALPACA_API_KEY` y `ALPACA_SECRET_KEY`.
4. Dejar `ALPACA_PAPER_TRADE=true`.

`opencode.jsonc` lanza el servidor con:

```jsonc
"alpaca": {
  "type": "local",
  "command": ["uvx", "alpaca-mcp-server"],
  "environment": {
    "ALPACA_API_KEY": "{env:ALPACA_API_KEY}",
    "ALPACA_SECRET_KEY": "{env:ALPACA_SECRET_KEY}",
    "ALPACA_PAPER_TRADE": "{env:ALPACA_PAPER_TRADE}",
    "ALPACA_TOOLSETS": "trading,account,stock-data,positions,assets,watchlists,news"
  }
}
```

Si `uvx` no está instalado: `pip install uv` o seguir
<https://docs.astral.sh/uv/getting-started/installation/>.

---

## 7. Configurar las notificaciones

1. Instalar la app de ntfy en el teléfono y suscribirse al topic
   (por defecto `cliptap-alerts`). Usar un topic difícil de adivinar: cualquiera
   que lo conozca puede leer las alertas.
2. Definir `CLIPTAP_NTFY_TOPIC` en `.env` o en el entorno. `trader.py` envía
   notificaciones de compras, ventas y errores a ese topic.

Las tareas programadas (paper trader y fetch social) están documentadas en
[`docs/autonomy.md`](autonomy.md).

---

## 8. Datos históricos y feeds sociales

Descargar el histórico de research y los feeds sociales:

```bash
python scripts/fetch_history.py --help
python scripts/social_feeds.py sources
python scripts/social_feeds.py fetch --source all --limit 25
python scripts/social_feeds.py compare
```

Los datos quedan en `data/` (ignorado por git). Para programarlos, ver
[`docs/autonomy.md`](autonomy.md) y [`docs/social-feeds.md`](social-feeds.md).

---

## 9. Motor de riesgo

El motor cierra posiciones cuando el stop se perfora, aunque no haya sesión
abierta. Se instala como servicio para que se reinicie solo.

```bash
python risk_engine.py check
python risk_engine.py run --once --dry-run
```

Programarlo al iniciar el sistema (Task Scheduler en Windows, systemd en Linux)
está detallado en [`risk-engine.md`](risk-engine.md#programarlo).

Abrir posiciones reales sin el motor corriendo es operar sin stop.

---

## 10. Journal y métricas

Crear el journal y generar el primer dashboard:

```bash
python scripts/metrics.py init
python scripts/metrics.py report
python scripts/metrics.py dashboard --out .opencode/knowledge/DASHBOARD.md
```

A partir de ahí, cada operación cerrada agrega una fila a `state/trades.csv`
(formato en `config/trades.example.csv`). El dashboard es un artefacto generado
y está en `.gitignore`.

Detalle: [`docs/metrics.md`](metrics.md).

---

## 11. Retención de snapshots

Los snapshots crudos crecen sin límite. Compactarlos conserva precios y conteos
de señales en resolución horaria y diaria:

```bash
python scripts/retention.py           # dry-run: muestra el plan
python scripts/retention.py --apply   # ejecuta
```

Programalo mensualmente. Detalle: [`docs/retention.md`](retention.md).

---

## 12. Tiempo real (opcional)

Para intradía, el polling de 5 minutos no alcanza. El relay mantiene un socket
abierto y escribe al bus local:

```bash
python realtime.py --source binance --once --dry-run   # probar
python realtime.py --source binance --live            # precio en vivo
python events.py tail --follow                        # consumir
```

Detalle: [`docs/realtime.md`](realtime.md).

---

## 13. Verificar

```bash
python scripts/preflight.py
```

Revisa versión de Python, dependencias, configuración, secretos y conectividad
con Binance y Alpaca. Sale con código 1 si algo bloquea la operación.

Luego, dentro de OpenCode:

```text
/mcps          # ccxt y alpaca deben figurar como conectados
```

```bash
opencode mcp list
```

Y un primer ciclo de lectura:

```text
/trading-scan
```

Debe devolver posiciones, régimen de mercado y candidatos, sin ejecutar nada.

---

## Checklist

- [ ] `python scripts/preflight.py` sin errores
- [ ] `opencode mcp list` muestra `ccxt` y `alpaca` conectados
- [ ] `python trader.py --once` actualiza `state/paper.json`
- [ ] Alpaca responde `get_clock` y el mercado está abierto o en cola
- [ ] `python mcp/ccxt/server.py --healthcheck` reporta modo SANDBOX
- [ ] `python -m pytest -q` pasa
- [ ] `python risk_engine.py check` sin planes inválidos
- [ ] el motor de riesgo está programado y corriendo
- [ ] `python scripts/metrics.py report` calcula métricas sin errores
- [ ] el dashboard se regenera y muestra la cuenta paper local
- [ ] `python scripts/reconcile.py` no reporta errores
- [ ] `python scripts/social_feeds.py fetch --source all --limit 5` funciona
- [ ] `python scripts/retention.py` informa un plan coherente
- [ ] `python polymarket.py markets --limit 3` devuelve mercados
- [ ] `python realtime.py --source binance --once --dry-run` recibe un tick
- [ ] `python events.py stats` reporta eventos
- [ ] `.env`, `mcp/ccxt/.env` y `secrets/` no aparecen en `git status`
- [ ] `/trading-scan` corre de punta a punta sin ejecutar órdenes
