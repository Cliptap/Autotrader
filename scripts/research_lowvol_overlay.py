#!/usr/bin/env python3
"""Low-vol crypto monthly strategy with daily portfolio drawdown overlay (P10.20).

Pre-registered card:
    research/hypotheses/lowvol-risk-overlay-2026-12-30.md

Usage:
    python scripts/research_lowvol_overlay.py
    python scripts/research_lowvol_overlay.py --record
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
from research.lowvol_overlay import simulate_overlay
from research.metrics import deflated_sharpe, performance
from research.strategies.lowvol import LowVol, LowVolParams
from research.trials import record_trial, trial_stats

SYMBOLS = [
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT",
    "DOGEUSDT", "DOTUSDT", "LINKUSDT", "LTCUSDT", "BCHUSDT", "AVAXUSDT",
]
START = date(2020, 9, 22)
END = date(2026, 12, 20)
FAMILY = "lowvol_crypto_1d"
TRIGGER = 0.10
RECOVERY = 0.05
DELEVERAGE = 0.5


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
    parser = argparse.ArgumentParser(description="Low-vol crypto + drawdown overlay (P10.20).")
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--verdict", default=None)
    parser.add_argument("--notes", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    data_dir = Path(args.data)
    series = load_series(data_dir)
    params = LowVolParams()
    strategy = LowVol(SYMBOLS, params)
    config = Config(
        initial_cash=10_000.0,
        fee_rate=0.001,
        slippage=0.0005,
        max_weight=params.max_weight,
        max_total_weight=params.max_total_weight,
        rebalance_threshold=0.02,
    )
    result = simulate_overlay(
        series,
        strategy,
        config,
        overlay_trigger=TRIGGER,
        overlay_recovery=RECOVERY,
        deleverage_factor=DELEVERAGE,
    )
    metrics = result["metrics"]
    returns = result["returns"]
    sr = result["sharpe_per_period"]
    fees_total = sum(trade.fee for trade in result["trades"])

    benchmark_config = Config(
        initial_cash=10_000.0,
        fee_rate=0.001,
        slippage=0.0005,
        max_weight=1.0,
        max_total_weight=1.0,
        rebalance_threshold=0.02,
    )
    benchmark = run_backtest({"BTCUSDT": series["BTCUSDT"]}, buy_and_hold("BTCUSDT"), benchmark_config)
    benchmark_metrics = performance(benchmark.equity, 365.0)

    family = trial_stats(ROOT / "research" / "trials.jsonl", family=FAMILY)
    n_trials = family["n"] + 1
    dsr = deflated_sharpe(
        sr,
        len(returns),
        result["skew"],
        result["kurt"],
        trials=max(n_trials, 1),
        trial_sr_variance=family["sharpe_variance"],
    )
    passed_base = (
        (metrics.get("total_return") or -1) > 0
        and (metrics.get("sharpe") or 0) >= 0.5
        and (metrics.get("max_drawdown") or 1) < 0.15
        and dsr["dsr"] >= 0.95
        and len(result["trades"]) < 2000
    )
    verdict = args.verdict or ("candidate" if passed_base else "reject")
    payload = {
        "family": FAMILY,
        "params": {
            "vol_window": params.vol_window,
            "top_k": params.top_k,
            "vol_target": params.vol_target,
            "max_weight": params.max_weight,
            "max_total_weight": params.max_total_weight,
            "overlay_trigger": TRIGGER,
            "overlay_recovery": RECOVERY,
            "deleverage_factor": DELEVERAGE,
            "fee": config.fee_rate,
            "slippage": config.slippage,
            "rebalance_threshold": config.rebalance_threshold,
        },
        "symbols": SYMBOLS,
        "bars": len(result["timeline"]),
        "metrics": metrics,
        "trades": len(result["trades"]),
        "fees_total": fees_total,
        "risk_off_days": result["risk_off_days"],
        "risk_off_switches": result["risk_off_switches"],
        "sharpe_per_period": sr,
        "dsr": dsr,
        "family_prior_n": family["n"],
        "family_trials_total": n_trials,
        "passed_base": passed_base,
        "benchmark": {"symbol": "BTCUSDT", "metrics": benchmark_metrics, "trades": len(benchmark.trades)},
        "verdict": verdict,
    }
    if args.record:
        trial = record_trial(
            hypothesis=(
                "P10.20: low-vol crypto monthly (P10.18) + daily portfolio drawdown overlay "
                "(DD>=10% -> gross 50%, recovery DD<=5%, next-open)"
            ),
            params={
                "strategy": "lowvol_drawdown_overlay",
                "vol_window": params.vol_window,
                "top_k": params.top_k,
                "vol_target": params.vol_target,
                "max_weight": params.max_weight,
                "max_total_weight": params.max_total_weight,
                "overlay_trigger": TRIGGER,
                "overlay_recovery": RECOVERY,
                "deleverage_factor": DELEVERAGE,
                "fee": config.fee_rate,
                "slippage": config.slippage,
                "rebalance_threshold": config.rebalance_threshold,
            },
            data={
                "source": "binance_vision",
                "market": "spot",
                "interval": "1d",
                "symbols": SYMBOLS,
                "bars": len(result["timeline"]),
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
                "skew": result["skew"],
                "kurt": result["kurt"],
                "trades": len(result["trades"]),
                "fees_total": fees_total,
                "risk_off_days": result["risk_off_days"],
                "risk_off_switches": result["risk_off_switches"],
                "benchmark_symbol": "BTCUSDT",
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
        f"Low-vol + overlay DD · {START} → {END} · {len(result['timeline'])} barras · "
        f"ret {m['total_return']*100:+.2f}% · Sharpe {m['sharpe']:.2f} · "
        f"DD {m['max_drawdown']*100:.2f}% · trades {len(result['trades'])} · fees ${fees_total:.2f} · "
        f"risk_off_days {result['risk_off_days']} · switches {result['risk_off_switches']} · "
        f"DSR {dsr['dsr']:.3f} (N={n_trials})"
    )
    print(
        f"  benchmark BTC: ret {bm['total_return']*100:+.2f}% · Sharpe {bm['sharpe']:.2f} · "
        f"DD {bm['max_drawdown']*100:.2f}% · base={passed_base} → {verdict}"
    )
    if args.record:
        print("trial:", payload.get("trial_id"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
