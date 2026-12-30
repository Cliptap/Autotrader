#!/usr/bin/env python3
"""Cross-sectional monthly reversal on 20 multi-asset ETFs (P10.17).

Pre-registered card:
    research/hypotheses/reversal-etf-monthly-2026-12-30.md

Usage:
    python scripts/research_reversal.py
    python scripts/research_reversal.py --record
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
from research.engine import Config, buy_and_hold, run_backtest
from research.metrics import (
    deflated_sharpe,
    kurtosis,
    performance,
    returns_from_equity,
    sharpe_per_period,
    skewness,
)
from research.strategies.reversal import Reversal, ReversalParams
from research.trials import record_trial, trial_stats

SYMBOLS = [
    "SPY", "QQQ", "IWM", "VNQ", "EFA", "EEM", "EWJ", "EWZ",
    "TLT", "IEF", "TIP", "LQD", "HYG", "GLD", "DBC", "DBA",
    "USO", "UUP", "FXE", "FXY",
]
START = date(2008, 1, 2)
END = date(2026, 12, 21)
FAMILY = "reversal_stocks_1d"


def load_series(data_dir: Path) -> dict[str, list]:
    raw = load_symbols(data_dir, SYMBOLS, "1d", market="stocks")
    selected = {}
    for symbol, bars in raw.items():
        selected[symbol] = [
            bar
            for bar in bars
            if START <= datetime.fromtimestamp(bar.timestamp / 1000, tz=UTC).date() <= END
        ]
    return selected


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="Reversión cross-sectional mensual ETFs (P10.17).")
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--verdict", default=None)
    parser.add_argument("--notes", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    data_dir = Path(args.data)
    series = load_series(data_dir)
    params = ReversalParams()
    strategy = Reversal(SYMBOLS, params)
    config = Config(
        initial_cash=10_000.0,
        fee_rate=0.001,
        slippage=0.0005,
        max_weight=params.max_weight,
        max_total_weight=params.max_total_weight,
        rebalance_threshold=0.02,
        allow_short=True,
        rebalance_every="month",
    )
    result = run_backtest(series, strategy, config)
    metrics = performance(result.equity, 365.0)
    returns = returns_from_equity(result.equity)
    sr = sharpe_per_period(returns) or 0.0
    fees_total = sum(trade.fee for trade in result.trades)

    benchmark_config = Config(
        initial_cash=10_000.0,
        fee_rate=0.001,
        slippage=0.0005,
        max_weight=1.0,
        max_total_weight=1.0,
        rebalance_threshold=0.02,
    )
    benchmark = run_backtest({ "SPY": series["SPY"] }, buy_and_hold("SPY"), benchmark_config)
    benchmark_metrics = performance(benchmark.equity, 365.0)

    family = trial_stats(ROOT / "research" / "trials.jsonl", family=FAMILY)
    n_trials = family["n"] + 1
    dsr = deflated_sharpe(
        sr,
        len(returns),
        skewness(returns),
        kurtosis(returns),
        trials=max(n_trials, 1),
        trial_sr_variance=family["sharpe_variance"],
    )
    passed_base = (
        (metrics.get("total_return") or -1) > 0
        and (metrics.get("sharpe") or 0) >= 0.5
        and (metrics.get("max_drawdown") or 1) < 0.15
        and dsr["dsr"] >= 0.95
        and len(result.trades) < 2000
    )
    verdict = args.verdict or ("candidate" if passed_base else "reject")
    payload = {
        "family": FAMILY,
        "params": {
            "lookback": params.lookback,
            "top_k": params.top_k,
            "vol_window": params.vol_window,
            "vol_target": params.vol_target,
            "periods_per_year": params.periods_per_year,
            "max_weight": params.max_weight,
            "max_total_weight": params.max_total_weight,
            "rebalance_every": config.rebalance_every,
            "fee": config.fee_rate,
            "slippage": config.slippage,
        },
        "symbols": SYMBOLS,
        "bars": len(result.timeline),
        "metrics": metrics,
        "trades": len(result.trades),
        "fees_total": fees_total,
        "sharpe_per_period": sr,
        "dsr": dsr,
        "family_prior_n": family["n"],
        "family_trials_total": n_trials,
        "passed_base": passed_base,
        "benchmark": {"symbol": "SPY", "metrics": benchmark_metrics, "trades": len(benchmark.trades)},
        "verdict": verdict,
    }
    if args.record:
        trial = record_trial(
            hypothesis=(
                "P10.17: monthly cross-sectional short-term reversal on 20 multi-asset ETFs "
                "(long 3 past-21d losers / short 3 winners, covariance vol target 10%, monthly)"
            ),
            params={
                "strategy": "reversal",
                "lookback": params.lookback,
                "top_k": params.top_k,
                "vol_window": params.vol_window,
                "vol_target": params.vol_target,
                "periods_per_year": params.periods_per_year,
                "max_weight": params.max_weight,
                "max_total_weight": params.max_total_weight,
                "rebalance_every": config.rebalance_every,
                "fee": config.fee_rate,
                "slippage": config.slippage,
                "allow_short": True,
            },
            data={
                "source": "yahoo_finance",
                "market": "stocks",
                "interval": "1d",
                "symbols": SYMBOLS,
                "bars": len(result.timeline),
                "start": START.isoformat(),
                "end": END.isoformat(),
            },
            result={
                "sharpe_per_period": sr,
                "sharpe_annual": metrics.get("sharpe"),
                "max_drawdown": metrics.get("max_drawdown"),
                "total_return": metrics.get("total_return"),
                "dsr": dsr["dsr"],
                "n_obs": len(returns),
                "skew": skewness(returns),
                "kurt": kurtosis(returns),
                "trades": len(result.trades),
                "fees_total": fees_total,
                "benchmark_symbol": "SPY",
                "benchmark_total_return": benchmark_metrics.get("total_return"),
                "benchmark_sharpe_annual": benchmark_metrics.get("sharpe"),
                "excess_return": (metrics.get("total_return") or 0)
                - (benchmark_metrics.get("total_return") or 0),
                "excess_sharpe": (metrics.get("sharpe") or 0)
                - (benchmark_metrics.get("sharpe") or 0),
            },
            verdict=verdict,
            notes=args.notes,
            family=FAMILY,
        )
        payload["trial_id"] = trial["id"]

    if args.json:
        print(json.dumps(payload, indent=2, default=str))
        return 0
    m = metrics
    bm = benchmark_metrics
    print(
        f"Reversión cross-sectional ETFs · {START} → {END} · {len(result.timeline)} barras · "
        f"ret {m['total_return']*100:+.2f}% · Sharpe {m['sharpe']:.2f} · "
        f"DD {m['max_drawdown']*100:.2f}% · trades {len(result.trades)} · fees ${fees_total:.2f} · "
        f"DSR {dsr['dsr']:.3f} (N={n_trials})"
    )
    print(
        f"  benchmark SPY: ret {bm['total_return']*100:+.2f}% · Sharpe {bm['sharpe']:.2f} · "
        f"DD {bm['max_drawdown']*100:.2f}% · base={passed_base} → {verdict}"
    )
    if args.record:
        print("trial:", payload.get("trial_id"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
