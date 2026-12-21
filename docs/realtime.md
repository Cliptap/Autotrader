# Tiempo real

El collector hace polling cada 5 minutos. Para decisiones de swing alcanza; para
intradía, no. Un stop que se ejecuta 4 minutos tarde no es un stop: es una
donación.

`realtime.py` mantiene sockets abiertos y escribe eventos normalizados en
`state/events.jsonl`. El agente los lee cuando los necesita; no hay daemon
mágico ni broker de mensajes.

## Fuentes

| Fuente | Auth | Contenido |
| --- | --- | --- |
| `binance` | Ninguna | `bookTicker`: mejor bid/ask y tamaño en cada nivel |

Binance arranca en **testnet** por defecto (`--live` para mainnet).

## Uso

```bash
# precio en vivo (una sola lectura, para probar)
python realtime.py --source binance --once --dry-run

# BTC y ETH a mainnet, escribiendo al bus
python realtime.py --source binance --symbols BTC/USDT,ETH/USDT --live
```

Salida de una lectura en testnet:

```json
{
  "source": "binance",
  "type": "book_ticker",
  "symbol": "BTC/USDT",
  "native": "BTCUSDT",
  "bid": 60590.2,
  "ask": 60590.21,
  "bid_qty": 39.02,
  "ask_qty": 5.13,
  "exchange_ts": 22010576
}
```

## El bus

Un archivo JSONL, una línea por evento:

```json
{"ts": "2026-11-27T00:17:52.996+00:00", "source": "binance", "type": "book_ticker",
 "symbol": "BTC/USDT", "bid": 60590.2, "ask": 60590.21, "bid_qty": 39.02, "ask_qty": 5.13}
```

Herramientas:

```bash
python events.py tail --limit 20     # últimos eventos
python events.py tail --follow       # seguir en vivo (como tail -f)
python events.py stats               # cantidad, tamaño y último evento
```

Rotación automática a `events.jsonl.1` al pasar `EVENTS_MAX_MB` (default 20 MB).
El bus está en `.gitignore`: es estado local, no se versiona.

## Cómo lo usa el agente

Antes de decidir, el agente puede leer el estado más reciente del mercado sin
esperar el refresh de datos:

```text
python events.py tail --limit 30
```

Y si necesita esperar un movimiento puntual:

```text
python realtime.py --source binance --symbols BTC/USDT --duration 600
python events.py tail --limit 50
```

El relay de precio y el fetch programado de feeds sociales son complementarios:
uno cubre el precio intradía y el otro el contexto de agentes.

## Correrlo como servicio

### Windows

```powershell
$action  = New-ScheduledTaskAction -Execute "python" `
  -Argument "realtime.py --source binance --live" -WorkingDirectory "C:\ruta\Autotrader"
$trigger = New-ScheduledTaskTrigger -AtStartup
$set     = New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "AutotraderRealtime" -Action $action -Trigger $trigger -Settings $set
```

### Linux

```ini
# /etc/systemd/system/autotrader-realtime.service
[Unit]
Description=Autotrader realtime relay
After=network-online.target

[Service]
WorkingDirectory=/opt/Autotrader
EnvironmentFile=/opt/Autotrader/.env
ExecStart=/usr/bin/python3 realtime.py --source binance --live
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

El relay reconecta con backoff exponencial (1 s hasta 60 s) ante cualquier
corte de socket.

## Seguridad

El relay no requiere claves: usa el stream público de Binance. No ejecuta
órdenes ni escribe credenciales en el bus. Todo payload externo debe tratarse
como dato no confiable (`sanitize.scrub_secrets` está disponible para redactar
campos sensibles antes de persistir).

## Límites

- **Solo Binance** como fuente de precio. Agregar otro exchange es sumar un
  parser y una URL; la estructura ya está.
- **Sin ejecución.** El relay no ordena nada: observa.
- **Sin lógica de señales.** No decide cuándo alertar; eso lo hace el agente o
  el trader. Un relay que "interpreta" es un bot escondido.
- **Geografía.** Binance puede bloquear el stream según el país; si no conecta,
  probar testnet o usar otro exchange.

## Pendiente

- WebSocket del CLOB de Polymarket (precio de outcomes en vivo).
- Alertas por umbral de precio desde el relay (sin ejecutar).
- Compresión/rotación más fina del bus (hoy rota un solo archivo).
