#!/usr/bin/env python3
"""Robustness checks for the threshold_5 TSMOM combined candidate (P10.11).

Pre-registered card:
    research/hypotheses/tsmom-threshold5-robustness-2026-12-30.md

Diagnostic only: no parameter search and no new trial. Stress-tests baseline
(2% band, t-3eac3b52) and candidate (5% band, t-72092593) under 2x/3x costs and
three chronological subperiods.

Usage:
    python scripts/research_threshold5_robustness.py
    python scripts/research_threshold5_robustness.py --json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from research.data import load_funding, load_symbols
from research.engine import Config, run_backtest
from research.metrics import performance
from research.strategies.tsmom_combined import TsmomOverlayFunding
from research.strategies.tsmom_filters import TsmomFundingParams
from research.strategies.tsmom_overlay import TsmomOverlayParams

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
START = date(2020, 9, 22)
END = date(2026, 12, 20)
BLOCKS = [
    ("A", date(2020, 9, 22), date(2022, 9, 21)),
    ("B", date(2022, 9, 22), date(2024, 9, 21)),
    ("C", date(2024, 9, 22), date(2026, 12, 20)),
]
BASELINE_EXPECTED = {
    "total_return": 0.40503950287473933,
    "sharpe": 1.2434796044604077,
    "max_drawdown": 0.038243848581137184,
    "trades": 825,
    "fees_total": 1008.7920516018502,
}
CANDIDATE_EXPECTED = {
    "total_return": 0.4204675207148456,
    "sharpe": 1.2810492772185387,
    "max_drawdown": 0.03409659560298087,
    "trades": 592,
    "fees_total": 912.7037214205948,
}


def _day(timestamp_ms: int) -> date:
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC).date()


def load_series(data_dir: Path) -> dict[str, list]:
    raw = load_symbols(data_dir, SYMBOLS, "1d", market="spot")
    return {
        symbol: [
            bar
            for bar in bars
            if START <= _day(bar.timestamp) <= END
        ]
        for symbol, bars in raw.items()
    }


def build_strategy(data_dir: Path) -> TsmomOverlayFunding:
    funding = {symbol: load_funding(data_dir / "funding" / f"{symbol}.csv") for symbol in SYMBOLS}
    return TsmomOverlayFunding(
        SYMBOLS,
        overlay_params=TsmomOverlayParams(
            lookbacks=(20, 40, 80),
            vol_window=30,
            target_vol=0.10,
            periods_per_year=365.0,
            max_weight=0.5,
            max_total_weight=1.0,
        ),
        funding_by_symbol=funding,
        funding_params=TsmomFundingParams(
            threshold=0.0003,
            window_ms=86_400_000,
            exposure_multiplier=0.5,
        ),
    )


def run_variant(series, strategy, threshold: float, cost_mult: float) -> dict:
    config = Config(
        initial_cash=10_000.0,
        fee_rate=0.001 * cost_mult,
        slippage=0.0005 * cost_mult,
        max_weight=0.5,
        max_total_weight=1.0,
        rebalance_threshold=threshold,
    )
    result = run_backtest(series, strategy, config)
    metrics = performance(result.equity, 365.0)
    return {
        "result": result,
        "metrics": metrics,
        "trades": len(result.trades),
        "fees_total": sum(trade.fee for trade in result.trades),
        "fee_rate": config.fee_rate,
        "slippage": config.slippage,
        "threshold": threshold,
    }


def block_metrics(data: dict, start: date, end: date) -> dict:
    equity = data["result"].equity
    timeline = data["result"].timeline
    indices = [i for i, ts in enumerate(timeline) if start <= _day(ts) <= end]
    if not indices:
        return {"start": start.isoformat(), "end": end.isoformat(), "bars": 0}
    i0, i1 = indices[0], indices[-1]
    start_index = max(0, i0 - 1)
    segment = equity[start_index : i1 + 1]
    slice_metrics = performance(segment, 365.0)
    trades = sum(
        1 for trade in data["result"].trades if start <= _day(trade.timestamp) <= end
    )
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "bars": i1 - i0 + 1,
        "total_return": segment[-1] / segment[0] - 1.0 if segment[0] else 0.0,
        "sharpe": slice_metrics.get("sharpe"),
        "max_drawdown": slice_metrics.get("max_drawdown"),
        "trades": trades,
    }


def compact(data: dict) -> dict:
    metrics = data["metrics"]
    return {
        "total_return": metrics.get("total_return"),
        "cagr": metrics.get("cagr"),
        "sharpe": metrics.get("sharpe"),
        "max_drawdown": metrics.get("max_drawdown"),
        "volatility": metrics.get("annual_volatility"),
        "trades": data["trades"],
        "fees_total": data["fees_total"],
        "fee_rate": data["fee_rate"],
        "slippage": data["slippage"],
    }


def validate(name: str, data: dict, expected: dict) -> None:
    metrics = data["metrics"]
    checks = {
        "total_return": metrics.get("total_return"),
        "sharpe": metrics.get("sharpe"),
        "max_drawdown": metrics.get("max_drawdown"),
        "trades": data["trades"],
        "fees_total": data["fees_total"],
    }
    for key, target in expected.items():
        got = checks[key]
        if got is None or abs(float(got) - float(target)) > 1e-9:
            raise ValueError(f"{name} {key}={got!r}, esperado {target!r}")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="Robustez threshold_5 TSMOM combinado (P10.11).")
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    data_dir = Path(args.data)
    series = load_series(data_dir)
    strategy = build_strategy(data_dir)

    base = run_variant(series, strategy, 0.02, 1.0)
    cand = run_variant(series, strategy, 0.05, 1.0)
    validate("baseline", base, BASELINE_EXPECTED)
    validate("candidate", cand, CANDIDATE_EXPECTED)

    cost_stress = {}
    for label, mult in (("x2", 2.0), ("x3", 3.0)):
        b = run_variant(series, strategy, 0.02, mult)
        c = run_variant(series, strategy, 0.05, mult)
        cost_stress[label] = {"baseline": compact(b), "candidate": compact(c)}

    blocks = []
    for label, start, end in BLOCKS:
        b = block_metrics(base, start, end)
        c = block_metrics(cand, start, end)
        blocks.append({"block": label, "start": start.isoformat(), "end": end.isoformat(), "baseline": b, "candidate": c})

    eps = 1e-9
    cost_gates = {}
    for label in ("x2", "x3"):
        b = cost_stress[label]["baseline"]
        c = cost_stress[label]["candidate"]
        cost_gates[label] = {
            "candidate_positive": (c["total_return"] or 0) > 0,
            "candidate_sharpe_ge_baseline": (c["sharpe"] or -1) >= (b["sharpe"] or 0) - eps,
            "candidate_dd_le_baseline": (c["max_drawdown"] or 1) <= (b["max_drawdown"] or 0) + eps,
            "baseline_sharpe": b["sharpe"],
            "candidate_sharpe": c["sharpe"],
            "baseline_max_drawdown": b["max_drawdown"],
            "candidate_max_drawdown": c["max_drawdown"],
        }
        cost_gates[label]["passed"] = all(
            cost_gates[label][key]
            for key in ("candidate_positive", "candidate_sharpe_ge_baseline", "candidate_dd_le_baseline")
        )

    block_rows = []
    for row in blocks:
        b = row["baseline"]
        c = row["candidate"]
        good_ret = (c.get("total_return") or -1) > 0
        good_dd = (c.get("max_drawdown") if c.get("max_drawdown") is not None else 1) < 0.15
        beats_sharpe = (c.get("sharpe") or -1) >= (b.get("sharpe") or 0) - eps
        block_rows.append(
            {
                **row,
                "candidate_positive": good_ret,
                "candidate_dd_below_15": good_dd,
                "candidate_sharpe_ge_baseline": beats_sharpe,
            }
        )
    block_gate = (
        all(row["candidate_positive"] and row["candidate_dd_below_15"] for row in block_rows)
        and sum(1 for row in block_rows if row["candidate_sharpe_ge_baseline"]) >= 2
    )
    all_passed = all(cost_gates[label]["passed"] for label in ("x2", "x3")) and block_gate
    payload = {
        "candidate_trial": "t-72092593",
        "baseline_trial": "t-3eac3b52",
        "range": [START.isoformat(), END.isoformat()],
        "base": {"baseline": compact(base), "candidate": compact(cand)},
        "cost_stress": cost_stress,
        "blocks": block_rows,
        "gates": {"cost_stress": cost_gates, "blocks_passed": block_gate},
        "verdict": "apto_para_paper" if all_passed else "no_apto_para_paper",
    }
    if args.json:
        print(json.dumps(payload, indent=2, default=str))
        return 0

    b = base["metrics"]
    c = cand["metrics"]
    print(
        f"threshold_5 robustez · {START} → {END} · "
        f"baseline 2%: ret {b['total_return']*100:+.2f}% Sharpe {b['sharpe']:.2f} DD {b['max_drawdown']*100:.2f}%"
    )
    print(
        f"  candidato 5%: ret {c['total_return']*100:+.2f}% Sharpe {c['sharpe']:.2f} "
        f"DD {c['max_drawdown']*100:.2f}% trades {cand['trades']} fees ${cand['fees_total']:.2f}"
    )
    for label in ("x2", "x3"):
        bs = cost_stress[label]["baseline"]
        cs = cost_stress[label]["candidate"]
        print(
            f"  costos {label}: baseline ret {bs['total_return']*100:+.2f}% Sharpe {bs['sharpe']:.2f} "
            f"DD {bs['max_drawdown']*100:.2f}% | candidato ret {cs['total_return']*100:+.2f}% "
            f"Sharpe {cs['sharpe']:.2f} DD {cs['max_drawdown']*100:.2f}% | pass={cost_gates[label]['passed']}"
        )
    for row in block_rows:
        bs = row["baseline"]
        cs = row["candidate"]
        print(
            f"  bloque {row['block']} {row['start']}→{row['end']}: baseline ret {bs['total_return']*100:+.2f}% "
            f"Sharpe {bs['sharpe']:.2f} DD {bs['max_drawdown']*100:.2f}% | candidato ret "
            f"{cs['total_return']*100:+.2f}% Sharpe {cs['sharpe']:.2f} DD {cs['max_drawdown']*100:.2f}% "
            f"beats_sharpe={row['candidate_sharpe_ge_baseline']}"
        )
    print(f"  bloques pasan={block_gate} → veredicto: {payload['verdict']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
