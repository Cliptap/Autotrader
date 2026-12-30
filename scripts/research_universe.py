#!/usr/bin/env python3
"""TSMOM combined universe expansion study (P10.8).

Pre-registered card:
    research/hypotheses/tsmom-universe-12-2026-12-30.md

Compares the validated 4-symbol TSMOM combined baseline against the same
strategy on 12 liquid spot symbols, holding every other parameter fixed.

Usage:
    python scripts/research_universe.py
    python scripts/research_universe.py --record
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
from research.metrics import (
    deflated_sharpe,
    kurtosis,
    performance,
    returns_from_equity,
    sharpe_per_period,
    skewness,
)
from research.strategies.tsmom_combined import TsmomOverlayFunding
from research.strategies.tsmom_filters import TsmomFundingParams
from research.strategies.tsmom_overlay import TsmomOverlayParams
from research.trials import record_trial, trial_stats

BASE_SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
EXPANDED_SYMBOLS = [
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "BNBUSDT",
    "XRPUSDT",
    "ADAUSDT",
    "DOGEUSDT",
    "DOTUSDT",
    "LINKUSDT",
    "LTCUSDT",
    "BCHUSDT",
    "AVAXUSDT",
]
START = date(2020, 9, 22)
END = date(2026, 12, 20)
FAMILY = "tsmom_crypto_1d"
BASELINE_TRIAL = "t-3eac3b52"


def load_series(data_dir: Path, symbols: list[str]) -> dict[str, list]:
    raw = load_symbols(data_dir, symbols, "1d", market="spot")
    selected = {}
    for symbol, bars in raw.items():
        selected[symbol] = [
            bar
            for bar in bars
            if START <= datetime.fromtimestamp(bar.timestamp / 1000, tz=UTC).date() <= END
        ]
    return selected


def build_strategy(data_dir: Path, symbols: list[str]) -> TsmomOverlayFunding:
    funding = {symbol: load_funding(data_dir / "funding" / f"{symbol}.csv") for symbol in symbols}
    return TsmomOverlayFunding(
        symbols,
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


def evaluate(data_dir: Path, symbols: list[str], config: Config) -> dict:
    series = load_series(data_dir, symbols)
    strategy = build_strategy(data_dir, symbols)
    result = run_backtest(series, strategy, config)
    metrics = performance(result.equity, 365.0)
    returns = returns_from_equity(result.equity)
    sr = sharpe_per_period(returns) or 0.0
    fees = sum(trade.fee for trade in result.trades)
    return {
        "symbols": symbols,
        "result": result,
        "returns": returns,
        "metrics": metrics,
        "sharpe_per_period": sr,
        "fees_total": fees,
        "bars": len(result.timeline),
    }


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="TSMOM combinado universo 12 spot (P10.8).")
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--verdict", default=None)
    parser.add_argument("--notes", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    data_dir = Path(args.data)

    config = Config(
        initial_cash=10_000.0,
        fee_rate=0.001,
        slippage=0.0005,
        max_weight=0.5,
        max_total_weight=1.0,
        rebalance_threshold=0.02,
    )
    family = trial_stats(ROOT / "research" / "trials.jsonl", family=FAMILY)
    baseline = evaluate(data_dir, BASE_SYMBOLS, config)
    expanded = evaluate(data_dir, EXPANDED_SYMBOLS, config)

    expected = {"total_return": 0.40503950287473933, "sharpe": 1.2434796044604077, "max_drawdown": 0.038243848581137184}
    for key, target in expected.items():
        got = baseline["metrics"].get(key)
        if got is None or abs(got - target) > 1e-6:
            print(f"error: baseline {key}={got!r}, esperado {target!r}", file=sys.stderr)
            return 2

    n_trials = max(family["n"] + 1, 1)
    dsr = deflated_sharpe(
        expanded["sharpe_per_period"],
        len(expanded["returns"]),
        skewness(expanded["returns"]),
        kurtosis(expanded["returns"]),
        trials=n_trials,
        trial_sr_variance=family["sharpe_variance"],
    )
    metrics = expanded["metrics"]
    passed_base = (
        (metrics.get("total_return") or -1) > 0
        and (metrics.get("sharpe") or 0) >= 0.5
        and (metrics.get("max_drawdown") or 1) < 0.15
        and dsr["dsr"] >= 0.95
    )
    dominates = (
        (metrics.get("sharpe") or 0) >= 1.24 - 1e-9
        and (metrics.get("max_drawdown") or 1) <= 0.0382 + 1e-9
    )
    verdict = args.verdict or ("candidate" if passed_base and dominates else "reject")

    payload = {
        "family": FAMILY,
        "baseline_trial": BASELINE_TRIAL,
        "family_prior_n": family["n"],
        "family_sharpe_variance": family["sharpe_variance"],
        "baseline": {
            "symbols": BASE_SYMBOLS,
            "bars": baseline["bars"],
            "metrics": baseline["metrics"],
            "trades": len(baseline["result"].trades),
            "fees_total": baseline["fees_total"],
        },
        "expanded": {
            "symbols": EXPANDED_SYMBOLS,
            "bars": expanded["bars"],
            "metrics": metrics,
            "sharpe_per_period": expanded["sharpe_per_period"],
            "trades": len(expanded["result"].trades),
            "fees_total": expanded["fees_total"],
            "dsr": dsr,
            "passed_base": passed_base,
            "dominates_baseline": dominates,
            "verdict": verdict,
        },
    }

    if args.record:
        trial = record_trial(
            hypothesis=(
                "P10.8: TSMOM combined universe expansion from 4 to 12 liquid spot symbols "
                "(same signal/overlay/funding/costs; next-open; 2020-09-22->2026-12-20)"
            ),
            params={
                "strategy": "tsmom_overlay_funding",
                "universe": "12_spot",
                "symbols": EXPANDED_SYMBOLS,
                "lookbacks": [20, 40, 80],
                "vol_window": 30,
                "vol_target": 0.10,
                "max_weight": 0.5,
                "max_total_weight": 1.0,
                "funding_threshold": 0.0003,
                "funding_multiplier": 0.5,
                "rebalance_threshold": 0.02,
                "fee": config.fee_rate,
                "slippage": config.slippage,
                "baseline_trial": BASELINE_TRIAL,
            },
            data={
                "source": "binance_vision",
                "market": "spot",
                "interval": "1d",
                "symbols": EXPANDED_SYMBOLS,
                "bars": expanded["bars"],
                "start": START.isoformat(),
                "end": END.isoformat(),
            },
            result={
                "sharpe_per_period": expanded["sharpe_per_period"],
                "sharpe_annual": metrics.get("sharpe"),
                "max_drawdown": metrics.get("max_drawdown"),
                "total_return": metrics.get("total_return"),
                "dsr": dsr["dsr"],
                "n_obs": len(expanded["returns"]),
                "trades": len(expanded["result"].trades),
                "fees_total": expanded["fees_total"],
                "baseline_sharpe": baseline["metrics"].get("sharpe"),
                "baseline_max_drawdown": baseline["metrics"].get("max_drawdown"),
                "baseline_total_return": baseline["metrics"].get("total_return"),
            },
            verdict=verdict,
            notes=args.notes,
            family=FAMILY,
        )
        payload["trial_id"] = trial["id"]

    if args.json:
        print(json.dumps(payload, indent=2, default=str))
        return 0

    b = baseline["metrics"]
    e = metrics
    print(
        f"TSMOM combinado universo 12 spot · {START} → {END} · baseline {BASELINE_TRIAL}: "
        f"ret {b['total_return']*100:+.2f}% Sharpe {b['sharpe']:.2f} DD {b['max_drawdown']*100:.2f}% "
        f"trades {len(baseline['result'].trades)}"
    )
    print(
        f"  ampliado 12: ret {e['total_return']*100:+.2f}% · Sharpe {e['sharpe']:.2f} · "
        f"DD {e['max_drawdown']*100:.2f}% · trades {len(expanded['result'].trades)} · "
        f"fees ${expanded['fees_total']:.2f} · DSR {dsr['dsr']:.3f} (N={n_trials}) · "
        f"base={passed_base} domina={dominates} → {verdict}"
    )
    if args.record:
        print("trial:", payload["trial_id"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
