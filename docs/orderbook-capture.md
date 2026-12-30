# Captura piloto de order book (P10.4)

Piloto de **solo lectura** para acumular datos de microestructura antes de
plantear una ficha de investigación (maker/reversión con libro real, impacto).
No es una estrategia ni coloca órdenes.

## Qué captura

- Fuente: WebSocket público de Binance USDⓈ-M Futures
  `wss://fstream.binance.com/stream?streams=<sym>@depth10@100ms/...` (sin
  claves). Streams parciales de profundidad (top 10 niveles por lado) que
  Binance publica cada 100 ms.
- Símbolos: **BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT** (perpetuos USDT-M).
- Muestreo: el colector recibe el stream a 100 ms y **guarda un snapshot cada
  5 segundos** por símbolo (`--interval-seconds 5`). No guarda los 100 ms
  completos (almacenamiento ~10× menor); sirve para viabilidad de spread,
  profundidad, imbalance y retornos a horizontes >= 5 s, no para colas de
  órdenes/HFT.
- Rotación: un archivo `.csv.gz` por símbolo y día UTC.

## Servicio Docker

`docker-compose.yml` → servicio `orderbook`:

```yaml
orderbook:
  command: >-
    python scripts/collect_orderbook.py
    --symbols BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT
    --interval-seconds 5 --levels 10 --out data/orderbook
```

```bash
cd cliptap-scanner
docker compose up -d          # ya queda levantado con el resto
docker compose logs -f orderbook
python scripts/collect_orderbook.py --max-seconds 15   # smoke test local
```

## Formato de datos

Ruta: `data/orderbook/<SYMBOL>/<YYYY-MM-DD>.csv.gz` (UTC; `data/` está ignorado
por git). Cada fila es un **miembro gzip independiente** (append-safe: el
archivo se puede leer aunque el día siga abierto y sobrevive a cortes), por lo
que se lee con `gzip.open` / `pandas.read_csv(..., compression="gzip")`; el
header aparece una sola vez al inicio del archivo (primer miembro).

Columnas (44 para `levels=10`):

| Columnas | Contenido |
| --- | --- |
| `timestamp_ms` | Timestamp local de recepción (ms UTC) cuando se muestreó |
| `event_time_ms` | `E` del evento Binance (ms UTC; en este entorno llegó ~150-200 ms antes que el reloj local) |
| `transaction_time_ms` | `T` del evento (ms UTC) |
| `last_update_id` | `u` (id de libro del snapshot) |
| `bid_px_0`, `bid_qty_0` … `bid_px_9`, `bid_qty_9` | Mejores 10 bids, ordenados de mayor a menor precio |
| `ask_px_0`, `ask_qty_0` … `ask_px_9`, `ask_qty_9` | Mejores 10 asks, ordenados de menor a mayor precio |

Los niveles faltantes se rellenan con celdas vacías. Ejemplo de lectura:

```python
import gzip, csv, glob
for path in glob.glob("data/orderbook/BTCUSDT/2026-12-23.csv.gz"):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    best_bid = float(rows[-1]["bid_px_0"]); best_ask = float(rows[-1]["ask_px_0"])
```

## Volumen y límites

- ~17,280 filas/día/símbolo (4 símbolos → ~69k filas/día); con gzip por fila
  ~9-12 MB/día (~300-360 MB/mes) en `data/orderbook/`.
- `timestamp_ms` es reloj local (NTP de Windows); `event_time_ms` es el reloj
  de Binance. En el entorno local `timestamp_ms - event_time_ms` fue ~150-170 ms.
- No guarda profundidad más allá de 10 niveles ni la cola de órdenes; para
  evaluar fills reales de maker haría falta un diseño más fino (L2 diff +
  secuencia de updates, o niveles/velocidad mayores).
- No hace falta para el piloto poner una retención automática; si el disco
  crece, borrar días viejos o mover a otro volumen.
- El stream puede caerse: el colector reintenta con backoff (5→60 s); al
  reconectar abre nuevos miembros gzip en el mismo archivo diario.

## Análisis de viabilidad (tooling listo 2026-12-30)

```bash
python scripts/analyze_orderbook.py
# escribe research/reports/orderbook-pilot-2026-12-30.md
```

`research/orderbook.py` lee los `.csv.gz`, calcula spread/depth/imbalance y
mide IC exploratorio de imbalance vs retorno futuro del mid a 5s/30s/60s/300s.
Primer reporte con solo 3 días (23, 24 y 30-dic; **sin ficha ni trial**):
BTC/ETH/BNB spread mediano 0.02–0.22 bps, SOL 1.68 bps; depth top-10 mediano
$88k–$3.76M; 0 libros cruzados. Imbalance muestra IC positivo a 5s (0.13–0.26)
que decae a 30s–5min (0.03–0.13); el movimiento medio absoluto a 5s es
0.86–1.27 bps, por debajo de fees taker típicas (~4 bps), así que el interés
está en maker/spread capture y hay que esperar 4–6 semanas. Próximo paso:
repetir el análisis con más días, evaluar costos maker/taker y recién entonces
escribir ficha pre-registrada de microestructura.
