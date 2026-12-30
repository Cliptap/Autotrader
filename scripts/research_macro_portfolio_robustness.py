#!/usr/bin/env python3
"""Robustness checks for the P10.15 macro regime + portfolio vol candidate.

Pre-registered card:
    research/hypotheses/macro-regime-portfolio-robustness-2026-12-30.md

Diagnostic only: validates t-a5029a4a under 2x/3x costs and three chronological
subperiods. No parameter search and no new trial.

Usage:
    python scripts/research_macro_portfolio_robustness.py
    python scripts/research_macro_portfolio_robustness.py --json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from research.data import load_symbols
from research.engine import Config, run_backtest
from research.macro_regime import (
    MacroRegimeParams,
    MacroRegimePortfolioStrategy,
    load_trend_by_day,
)
from research.metrics import performance

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
START = date(2020, 9, 22)
END = date(2026, 12, 20)
BLOCKS = [
    ("A", date(2020, 9, 22), date(2022, 9, 21)),
    ("B", date(2022, 9, 22), date(2024, 9, 21)),
    ("C", date(2024, 9, 22), date(2026, 12, 20)),
]
EXPECTED = {
    "total_return": 0.559212385603532,
    "sharpe": 1.214370722573815,
    "max_drawdown": 0.06841316941957291,
    "trades": 231,
    "fees_total": 149.71169193788836,
}


def _day(timestamp_ms: int) -> date:
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC).date()


def load_series(data_dir: Path) -> dict[str, list]:
    raw = load_symbols(data_dir, SYMBOLS, "1d", market="spot")
    return {
        symbol: [bar for bar in bars if START <= _day(bar.timestamp) <= END]
        for symbol, bars in raw.items()
    }


def build_strategy(data_dir: Path, params: MacroRegimeParams) -> MacroRegimePortfolioStrategy:
    spy_trend = load_trend_by_day(data_dir / "klines" / "stocks" / "SPY" / "1d.csv", params.spy_window)
    uup_trend = load_trend_by_day(data_dir / "klines" / "stocks" / "UUP" / "1d.csv", params.uup_window)
    return MacroRegimePortfolioStrategy(SYMBOLS, spy_trend, uup_trend, params)


def run_variant(series, strategy, cost_mult: float) -> dict:
    config = Config(
        initial_cash=10_000.0,
        fee_rate=0.001 * cost_mult,
        slippage=0.0005 * cost_mult,
        max_weight=0.5,
        max_total_weight=1.0,
        rebalance_threshold=0.02,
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
    }


def block_metrics(data: dict, start: date, end: date) -> dict:
    equity = data["result"].equity
    timeline = data["result"].timeline
    indices = [i for i, ts in enumerate(timeline) if start <= _day(ts) <= end]
    if not indices:
        return {"start": start.isoformat(), "end": end.isoformat(), "bars": 0}
    i0, i1 = indices[0], indices[-1]
    segment = equity[max(0, i0 - 1) : i1 + 1]
    slice_metrics = performance(segment, 365.0)
    trades = sum(1 for trade in data["result"].trades if start <= _day(trade.timestamp) <= end)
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


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="Robustez P10.15 macro + vol cartera (P10.16).")
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    data_dir = Path(args.data)
    series = load_series(data_dir)
    params = MacroRegimeParams()
    strategy = build_strategy(data_dir, params)
    base = run_variant(series, strategy, 1.0)
    checks = {
        "total_return": base["metrics"].get("total_return"),
        "sharpe": base["metrics"].get("sharpe"),
        "max_drawdown": base["metrics"].get("max_drawdown"),
        "trades": base["trades"],
        "fees_total": base["fees_total"],
    }
    for key, target in EXPECTED.items():
        got = checks[key]
        if got is None or abs(float(got) - float(target)) > 1e-9:
            print(f"error: base {key}={got!r}, esperado {target!r}", file=sys.stderr)
            return 2

    stress = {}
    for label, mult in (("x2", 2.0), ("x3", 3.0)):
        data = run_variant(series, strategy, mult)
        metrics = data["metrics"]
        gates = {
            "positive": (metrics.get("total_return") or -1) > 0,
            "sharpe": (metrics.get("sharpe") or 0) >= (0.8 if label == "x2" else 0.5),
            "drawdown": (metrics.get("max_drawdown") or 1) < 0.15,
        }
        gates["passed"] = all(gates.values())
        stress[label] = {**compact(data), "gates": gates}

    blocks = []
    for label, start, end in BLOCKS:
        b = block_metrics(base, start, end)
        blocks.append(
            {
                "block": label,
                "start": start.isoformat(),
                "end": end.isoformat(),
                **b,
                "positive": (b.get("total_return") or -1) > 0,
                "dd_below_15": (b.get("max_drawdown") if b.get("max_drawdown") is not None else 1) < 0.15,
                "sharpe_ge_05": (b.get("sharpe") or 0) >= 0.5,
            }
        )
    blocks_passed = (
        all(row["positive"] and row["dd_below_15"] for row in blocks)
        and sum(1 for row in blocks if row["sharpe_ge_05"]) >= 2
    )
    all_passed = all(stress[label]["gates"]["passed"] for label in ("x2", "x3")) and blocks_passed
    payload = {
        "candidate_trial": "t-a5029a4a",
        "range": [START.isoformat(), END.isoformat()],
        "base": compact(base),
        "cost_stress": stress,
        "blocks": blocks,
        "blocks_passed": blocks_passed,
        "verdict": "apto_para_paper" if all_passed else "no_apto_para_paper",
    }
    if args.json:
        print(json.dumps(payload, indent=2, default=str))
        return 0

    b = base["metrics"]
    print(
        f"P10.15 robustez · {START} → {END} · base ret {b['total_return']*100:+.2f}% "
        f"Sharpe {b['sharpe']:.2f} DD {b['max_drawdown']*100:.2f}% trades {base['trades']} "
        f"fees ${base['fees_total']:.2f}"
    )
    for label in ("x2", "x3"):
        row = stress[label]
        print(
            f"  costos {label}: ret {row['total_return']*100:+.2f}% Sharpe {row['sharpe']:.2f} "
            f"DD {row['max_drawdown']*100:.2f}% fees ${row['fees_total']:.2f} "
            f"pass={row['gates']['passed']}"
        )
    for row in blocks:
        print(
            f"  bloque {row['block']} {row['start']}→{row['end']}: ret {row['total_return']*100:+.2f}% "
            f"Sharpe {row['sharpe']:.2f} DD {row['max_drawdown']*100:.2f}% "
            f"trades {row['trades']} sharpe>=0.5={row['sharpe_ge_05']}"
        )
    print(f"  bloques pasan={blocks_passed} → veredicto: {payload['verdict']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
