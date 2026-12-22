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
  Próxima variante: rebalanceo/cap de notional (ficha nueva).

```bash
python scripts/research_funding_carry.py --model simplified --notional-pct 0.25
python scripts/research_funding_carry.py --model basis --notional-pct 0.20 --json
```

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

## Límites

- Marcas diarias al cierre; no modela liquidaciones intrabar ni conversion
  margin/spot en un exchange específico (asume cuenta de margen cruzado con spot
  como colateral).
- No hay ejecución real conectada; el paper venue es el paso previo y la
  reconciliación de dos patas es obligatoria antes de cualquier modo live.
- Funding, basis y liquidación son específicos de cada exchange/mercado; los
  resultados con datos Binance no son universales.
