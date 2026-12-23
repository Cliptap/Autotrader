# Carry de funding (spot long + perp short)

Estrategia delta-neutral: compra spot y vende perpetuo por el mismo monto base
para cobrar funding positivo, sin dirección. El objetivo es un flujo chico y
frecuente; los riesgos reales son basis, margen/liquidación, fees de dos patas y
funding negativo.

## Research

- Modelo simplificado (`research/carry.py::simulate_carry`): solo funding,
  basis 0, sin margen; fue el primer trial (`t-b756ec05`).
- Modelo con basis/margen (`simulate_carry_basis`) usando:
  - spot 1d en `data/history/klines/spot/<SYM>/1d.csv`;
  - perp 1d en `data/history/klines/futures/<SYM>/1d.csv` (descargar con
    `python scripts/fetch_history.py --market perp ...`);
  - funding 8h en `data/history/funding/<SYM>.csv`.
- Entrada: apertura del primer día común; spot long + perp short misma cantidad
  base. Cuenta de margen cruzado: `equity = cash + spot + unrealized perp short`;
  margen inicial 20% y mantenimiento 10% del notional perp; si al cierre
  `equity < mantenimiento` se liquidan ambas patas. Funding diario con cierre
  perp del día anterior (sin lookahead).
- Ficha: [`research/hypotheses/carry-funding-basis-2026-12-22.md`](../research/hypotheses/carry-funding-basis-2026-12-22.md).
- Resultado basis/margen (`t-9dc52bda`): **rechazado** pese a +434.62%,
  Sharpe 3.95, funding $43,712: DD 22.85% y 355 días de margin call
  (margen mínimo 0.119 vs inicial 0.20). Reporte:
  [`research/reports/funding-carry-basis-2026-12-22.md`](../research/reports/funding-carry-basis-2026-12-22.md).
- Rebalanceo de notional (P8.4, [`carry-rebalanced-2026-12-22.md`](../research/hypotheses/carry-rebalanced-2026-12-22.md),
  trial `t-15378682` **candidato**): rebalanceo diario a 20% del equity actual
  por símbolo (banda 5%) corrige DD 22.85% → 13.01% y 355 → 0 margin calls.
  Retorno honesto +20.87% (~3.1% CAGR, Sharpe 0.94); sensibilidad intrabar
  (`t-f70295ca`) 0 brechas. Reporte:
  [`research/reports/funding-carry-rebalanced-2026-12-22.md`](../research/reports/funding-carry-rebalanced-2026-12-22.md).
- Universo ampliado a **11 perpetuos** (P8.7,
  [`carry-rebalanced-11-2026-12-23.md`](../research/hypotheses/carry-rebalanced-11-2026-12-23.md),
  trial `t-72368609` **candidato**): mismo gross 80% del equity repartido
  80%/11 ≈ 7.27% por símbolo; +40.67% (CAGR 5.68%), Sharpe **3.32**, DD
  **6.41%**, funding $5,259.68, 0 margin calls, margen 1.207, intrabar 0
  brechas. Reporte:
  [`research/reports/funding-carry-rebalanced-11-2026-12-23.md`](../research/reports/funding-carry-rebalanced-11-2026-12-23.md).

```bash
python scripts/research_funding_carry.py --model simplified --notional-pct 0.25
python scripts/research_funding_carry.py --model basis --notional-pct 0.20 --json
python scripts/research_funding_carry.py --model rebalanced --symbols BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT,ADAUSDT,BCHUSDT,DOGEUSDT,DOTUSDT,LINKUSDT,LTCUSDT,XRPUSDT \
  --gross-notional-pct 0.80
```

`--gross-notional-pct` reparte un gross total como fracción del equity en partes
iguales entre los N símbolos; `--notional-pct` sigue siendo el porcentaje por
símbolo (default 0.20).

## Paper venue (dos patas)

`carry_venue.py` implementa `CarryPaperVenue` con estado JSON (default
`state/carry_paper.json`), fees/slippage por pata, margen inicial/mantenimiento,
devengo de funding y liquidación forzada. No coloca órdenes reales.

```python
from carry_venue import CarryPaperVenue

venue = CarryPaperVenue("state/carry_paper.json")
venue.open_pair("BTCUSDT", notional=2_000, spot_price=50000, perp_price=50050)
venue.accrue_funding("BTCUSDT", rate=0.0001, perp_price=50050)
status = venue.margin_status({"BTCUSDT": 50000}, {"BTCUSDT": 50050})
# status["margin_ratio"], status["breach"], status["margin_call"]
```

## Reconciliación de dos patas

La pata spot y la pata perp pueden divergir (fees, fills parciales, transferencias,
liquidación). `reconcile_two_leg()` compara el estado local contra snapshots de
saldos spot y cantidades cortas en perp, y reporta:

| Hallazgo | Severidad |
| --- | --- |
| `spot_missing_at_venue` / `perp_missing_at_venue` | error |
| `spot_extra_at_venue` / `perp_extra_at_venue` | error |
| `spot_qty_mismatch` / `perp_qty_mismatch` | error |
| `leg_imbalance` / `venue_leg_imbalance` | error |

```bash
python scripts/reconcile_carry.py \
  --spot-file state/spot_leg.json --perp-file state/perp_leg.json
python scripts/reconcile_carry.py \
  --spot-json '{"BTCUSDT": 0.02}' --perp-json '{"BTCUSDT": 0.02}' --json
```

## Paper forward (P8.5)

`carry_trader.py` corre el carry rebalanceado en paper con `CarryPaperVenue`
(`state/carry_paper.json`) y datos públicos de Binance (spot ticker, perp
`premiumIndex` mark price y funding 8h; sin claves, sin órdenes reales).
Nota: el forward en curso usa **4 pares (20% cada uno)**; la variante de 11
símbolos (`t-72368609`, 80%/11) es candidata y corresponde a P8.5-bis (no se
cambia el forward en curso sin evaluarlo).

Ciclo (`--once`, horario vía servicio Docker `carry` en `docker-compose.yml`):

1. abre los 4 pares (spot long + perp short) a 20% del equity cada uno si está plano;
2. devenga funding desde el último settlement 8h procesado (nunca histórico);
3. rebalancea el notional **una vez por día UTC** a 20% del equity actual (banda 5%, `rebalance_pair`);
4. chequea margen cruzado y **liquida** si `equity < margen de mantenimiento`;
5. self-check de dos patas (`reconcile_two_leg`) y persiste.

```bash
python carry_trader.py --once              # un ciclo
python carry_trader.py --once --dry-run    # sin tocar estado
python carry_trader.py run --interval-seconds 3600
python scripts/reconcile_carry.py --state state/carry_paper.json --json
```

El estado (`state/carry_paper.json`) guarda `spot`/`perp` con qty idéntica,
`cash`, `funding_collected`, `last_funding_time` y `last_rebalance_day`. El log
de acciones va a `state/carry_trader_log.jsonl`. La salida del proceso va a
`docker compose logs carry` (el scheduler anterior escribía `state/carry_trader_run.log`).

- **Stop / riesgo**: al ser delta-neutral, el riesgo duro es la liquidación por
  margen (mantenimiento 10% del notional perp = ~8% del equity), no un stop
  direccional. El rebalanceo diario mantiene el margen en ~1.25x equity.
- **Límites del paper forward**: rebalanceo en el primer ciclo del día UTC (no
  en el cierre exacto); funding sobre el mark perp actual (no el mark del
  instante del settlement); `last_funding_time` avanza globalmente (si un fetch
  falla, ese símbolo puede perder un settlement y recuperarlo al siguiente
  ciclo dentro de la ventana de lookback).

### P8.5-bis — carry de 11 perpetuos en paper (desde 2026-12-23)

Servicio Docker `carry-11` con el mismo `carry_trader.py`/`carry_venue.py` pero
estado aparte `state/carry_paper_11.json` y log `state/carry_trader_11_log.jsonl`:

```bash
python carry_trader.py --once \
  --symbols BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT,ADAUSDT,BCHUSDT,DOGEUSDT,DOTUSDT,LINKUSDT,LTCUSDT,XRPUSDT \
  --gross-notional-pct 0.80 --state state/carry_paper_11.json \
  --log state/carry_trader_11_log.jsonl
```

- 11 pares abiertos, gross 80% del equity repartido 80%/11 ≈ 7.27% por símbolo,
  margen inicial ~1.25x; corre en paralelo al forward de 4 pares sin compartir
  estado para comparar ambas curvas.
- `reconcile_carry.py --state state/carry_paper_11.json` para el chequeo local.

## Límites

- Marcas diarias al cierre; no modela liquidaciones intrabar ni conversion
  margin/spot en un exchange específico (asume cuenta de margen cruzado con spot
  como colateral).
- No hay ejecución real conectada; el paper venue es el paso previo y la
  reconciliación de dos patas es obligatoria antes de cualquier modo live.
- Funding, basis y liquidación son específicos de cada exchange/mercado; los
  resultados con datos Binance no son universales.
