# Datos on-chain y market cap: CoinGecko + DefiLlama (gratis)

Dos módulos de solo lectura para un frente de flujos / market cap:

- `coingecko.py`: market cap, volumen, supply, dominancia global y un resumen de
  series de precio/mcap/volumen (`/coins/{id}/market_chart`).
- `defillama.py`: TVL por cadena y protocolo, cambios de TVL y flujos de supply
  de stablecoins (total o por cadena).

No requieren API key. `COINGECKO_API_KEY` es opcional (demo key de CoinGecko):
si está en `.env`, `coingecko.py` la envía en `x-cg-demo-api-key` para tener
límites más cómodos. DefiLlama gratuito ignora keys.

## Camino rápido

```bash
cd cliptap-scanner

python coingecko.py global
python coingecko.py markets --top 10
python coingecko.py markets --ids bitcoin,ethereum --json
python coingecko.py chart --id bitcoin --days 30

python defillama.py chains --limit 10
python defillama.py chain --name Ethereum --days 30
python defillama.py protocol --slug aave --days 30
python defillama.py stablecoins --limit 10
python defillama.py stablecoin-flows --days 30
python defillama.py stablecoin-flows --chain Ethereum --days 30
```

`chart`, `chain`, `protocol` y `stablecoin-flows` aceptan `--series` para
incluir una serie downsampleada (máx. 120 puntos) en el JSON. `--json` devuelve
el resumen normalizado en todos los comandos.

## CoinGecko

| Comando | Endpoint | Qué aporta |
| --- | --- | --- |
| `global` | `/global` | market cap total USD, volumen 24h, cambio 24h, dominancia top 8 |
| `markets --top N` / `--ids a,b` | `/coins/markets` | price, mcap, rank, volumen 24h, cambios 24h/7d/30d, supply circulante/total/máx, FDV, `volume_to_mcap` |
| `chart --id bitcoin --days N` | `/coins/{id}/market_chart` | resumen de cambio de precio, mcap y volumen del período, rango y `volume_to_mcap` |

`volume_to_mcap = total_volume / market_cap` (0.01–0.10 es actividad normal;
valores altos suelen indicar estrés o activos chicos). El resumen del chart
compara el primer y último punto de la serie; `high_price` y `low_price` son los
extremos de precios observados.

CoinGecko **no** da flujos netos de exchanges ni transfers on-chain; para eso
haría falta un indexador/explorador o datos de otro proveedor. Este módulo cubre
market cap, volumen y supply.

## DefiLlama

| Comando | Endpoint | Qué aporta |
| --- | --- | --- |
| `chains` | `/chains` | ranking de cadenas por TVL actual |
| `chain --name Ethereum` | `/v2/historicalChainTvl/{chain}` | TVL actual y cambios 1d/7d/30d/ventana |
| `protocol --slug aave` | `/protocol/{slug}` | TVL actual, cambios y contexto (categoría, cadenas, mcap) |
| `stablecoins` | `/stablecoins?includePrices=true` | stablecoins ordenadas por supply valuada |
| `stablecoin-flows [--chain X]` | `/stablecoincharts/all` o `/stablecoincharts/{chain}` | supply total USD y cambios 1d/7d/30d/ventana |

Notas de implementación:

- `/protocol/{slug}` devuelve un JSON grande con `chainTvls`; `defillama.py`
  pide gzip y parsea solo el histórico top-level `tvl`
  (`totalLiquidityUSD`), ignorando el desglose por cadena.
- `stablecoin-flows` suma los valores numéricos de `totalCirculatingUSD` de
  cada punto (todas las pegs en USD). El cambio del supply es un proxy de
  **mint/burn neto**; no distingue transfers entre cadenas (el total global no
  cambia por un bridge, el supply por cadena sí).
- Los cambios de TVL incluyen **efecto precio** y cambios de valuación, no son
  flujos puros de capital. Para leer "entradas/salidas" usar TVL y supply de
  stablecoins en conjunto y aclarar la limitación en la tesis.
- Si el histórico es más corto que la ventana pedida, el cambio usa el primer
  punto disponible y marca `"covered": false`.

## Rate limits y manejo de errores

- Ambos módulos usan `urllib` de la stdlib (sin dependencias nuevas).
- HTTP 429/5xx se reintenta hasta 2 veces con backoff corto; si persiste, el CLI
  sale con código 1 y un mensaje claro. En CoinGecko un 429 sugiere configurar
  `COINGECKO_API_KEY`.
- Los datos son en vivo: si se usan en una investigación reproducible, guardar
  el JSON (`--json --series > snapshot.json`) y referenciar fecha/hora.

## Uso en research (serie guardada)

`python scripts/fetch_onchain_history.py` baja el supply total de stablecoins a
`data/history/onchain/stablecoin_supply.csv` (`timestamp,available_at,total_usd`,
timestamps en ms UTC). El CLI de research la consume con
`--strategy stablecoin_flow --stablecoin-file <csv>` (ver `docs/backtest.md`).
Primera ficha: `research/hypotheses/stablecoin-flows-2026-12-23.md` (rechazada
por DD y DSR; `t-a67ad684`).

## Flujo para research de flujos

1. `coingecko.py global` / `markets` para contexto de régimen y dominancia.
2. `defillama.py chains` y `stablecoin-flows --days 30` para ver si el capital
   estable entra o sale del ecosistema.
3. Bajar a un protocolo o cadena concreto (`protocol`, `chain`) y contrastar
   con `coingecko.py chart` del token o del mercado.
4. Escribir ficha con evidencia contraria (el TVL puede subir solo por precio,
   el supply de stablecoins puede crecer por emisión centralizada) y evaluar en
   el harness antes de paper. Ningún comando de este módulo opera.
