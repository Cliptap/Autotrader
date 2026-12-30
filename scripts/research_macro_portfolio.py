#!/usr/bin/env python3
"""Macro risk-on + portfolio-vol target overlay on BTC/ETH/SOL/BNB 1d (P10.15).

Pre-registered card:
    research/hypotheses/macro-regime-portfolio-overlay-2026-12-30.md

Usage:
    python scripts/research_macro_portfolio.py
    python scripts/research_macro_portfolio.py --record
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
from research.macro_regime import (
    MacroRegimeParams,
    MacroRegimePortfolioStrategy,
    load_trend_by_day,
)
from research.metrics import (
    deflated_sharpe,
    kurtosis,
    performance,
    returns_from_equity,
    sharpe_per_period,
    skewness,
)
from research.trials import record_trial, trial_stats

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
START = date(2020, 9, 22)
END = date(2026, 12, 20)
FAMILY = "macro_regime_crypto_1d"


def load_series(data_dir: Path) -> dict[str, list]:
    raw = load_symbols(data_dir, SYMBOLS, "1d", market="spot")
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
    parser = argparse.ArgumentParser(description="Macro risk-on + portfolio vol target (P10.15).")
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--verdict", default=None)
    parser.add_argument("--notes", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    data_dir = Path(args.data)
    series = load_series(data_dir)
    params = MacroRegimeParams()
    spy_trend = load_trend_by_day(data_dir / "klines" / "stocks" / "SPY" / "1d.csv", params.spy_window)
    uup_trend = load_trend_by_day(data_dir / "klines" / "stocks" / "UUP" / "1d.csv", params.uup_window)
    strategy = MacroRegimePortfolioStrategy(SYMBOLS, spy_trend, uup_trend, params)
    config = Config(
        initial_cash=10_000.0,
        fee_rate=0.001,
        slippage=0.0005,
        max_weight=0.5,
        max_total_weight=1.0,
        rebalance_threshold=0.02,
    )
    result = run_backtest(series, strategy, config)
    metrics = performance(result.equity, 365.0)
    returns = returns_from_equity(result.equity)
    sr = sharpe_per_period(returns) or 0.0
    fees_total = sum(trade.fee for trade in result.trades)
    active_days = sum(1 for weights in result.weights if weights)
    average_gross = (
        sum(sum(weights.values()) for weights in result.weights) / len(result.weights)
        if result.weights
        else 0.0
    )

    benchmark_config = Config(
        initial_cash=10_000.0,
        fee_rate=0.001,
        slippage=0.0005,
        max_weight=1.0,
        max_total_weight=1.0,
        rebalance_threshold=0.0,
    )
    benchmark = run_backtest(series, buy_and_hold("BTCUSDT"), benchmark_config)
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
    bench_sharpe = benchmark_metrics.get("sharpe")
    passed_base = (
        (metrics.get("total_return") or -1) > 0
        and (metrics.get("sharpe") or 0) >= 1.0
        and (metrics.get("max_drawdown") or 1) < 0.15
        and dsr["dsr"] >= 0.95
    )
    beats_benchmark = bench_sharpe is not None and (metrics.get("sharpe") or 0) > bench_sharpe
    verdict = args.verdict or ("candidate" if passed_base and beats_benchmark else "reject")

    payload = {
        "family": FAMILY,
        "params": {
            "spy_window": params.spy_window,
            "uup_window": params.uup_window,
            "vol_window": params.vol_window,
            "vol_target": params.vol_target,
            "max_weight": params.max_weight,
            "max_total_weight": params.max_total_weight,
            "fee": config.fee_rate,
            "slippage": config.slippage,
            "rebalance_threshold": config.rebalance_threshold,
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
        "active_days": active_days,
        "average_gross": average_gross,
        "passed_base": passed_base,
        "beats_btc_benchmark": beats_benchmark,
        "benchmark": {
            "symbol": "BTCUSDT",
            "metrics": benchmark_metrics,
            "trades": len(benchmark.trades),
        },
        "verdict": verdict,
    }

    if args.record:
        trial = record_trial(
            hypothesis=(
                "P10.15: macro risk-on (SPY>SMA200, UUP<SMA200) + portfolio-vol target 10% "
                "long-only BTC/ETH/SOL/BNB spot 1d, next-open"
            ),
            params={
                "strategy": "macro_regime_portfolio",
                "spy_window": params.spy_window,
                "uup_window": params.uup_window,
                "vol_window": params.vol_window,
                "vol_target": params.vol_target,
                "max_weight": params.max_weight,
                "max_total_weight": params.max_total_weight,
                "fee": config.fee_rate,
                "slippage": config.slippage,
                "rebalance_threshold": config.rebalance_threshold,
            },
            data={
                "source": "binance_vision_spot+yahoo_stocks",
                "market": "spot",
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
                "active_days": active_days,
                "average_gross": average_gross,
                "benchmark_symbol": "BTCUSDT",
                "benchmark_total_return": benchmark_metrics.get("total_return"),
                "benchmark_sharpe_annual": bench_sharpe,
                "excess_return": (metrics.get("total_return") or 0)
                - (benchmark_metrics.get("total_return") or 0),
                "excess_sharpe": (metrics.get("sharpe") or 0) - (bench_sharpe or 0),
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
        f"Macro riesgo + vol cartera · {START} → {END} · {len(result.timeline)} barras · "
        f"ret {m['total_return']*100:+.2f}% · Sharpe {m['sharpe']:.2f} · "
        f"DD {m['max_drawdown']*100:.2f}% · trades {len(result.trades)} · fees ${fees_total:.2f} · "
        f"active_days {active_days}/{len(result.timeline)} · avg_gross {average_gross:.3f} · "
        f"DSR {dsr['dsr']:.3f} (N={n_trials})"
    )
    print(
        f"  benchmark BTC: ret {bm['total_return']*100:+.2f}% · Sharpe {bm['sharpe']:.2f} · "
        f"DD {bm['max_drawdown']*100:.2f}% · base={passed_base} beats_btc={beats_benchmark} → {verdict}"
    )
    if args.record:
        print("trial:", payload["trial_id"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
