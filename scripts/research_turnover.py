#!/usr/bin/env python3
"""Turnover / rebalance-band study on TSMOM combined (P10.9).

Pre-registered card:
    research/hypotheses/tsmom-combined-turnover-2026-12-30.md

Evaluates three pre-registered configs against the validated daily/2% baseline:
threshold_5, monthly_2, monthly_5.

Usage:
    python scripts/research_turnover.py
    python scripts/research_turnover.py --record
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

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
START = date(2020, 9, 22)
END = date(2026, 12, 20)
FAMILY = "tsmom_crypto_1d"
BASELINE_TRIAL = "t-3eac3b52"
BASELINE_EXPECTED = {
    "total_return": 0.40503950287473933,
    "sharpe": 1.2434796044604077,
    "max_drawdown": 0.038243848581137184,
}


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


def evaluate(series: dict[str, list], strategy: TsmomOverlayFunding, config: Config) -> dict:
    result = run_backtest(series, strategy, config)
    metrics = performance(result.equity, 365.0)
    returns = returns_from_equity(result.equity)
    return {
        "result": result,
        "returns": returns,
        "metrics": metrics,
        "sharpe_per_period": sharpe_per_period(returns) or 0.0,
        "fees_total": sum(trade.fee for trade in result.trades),
        "trades": len(result.trades),
    }


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="TSMOM combinado turnover/frecuencia (P10.9).")
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--verdict", default=None)
    parser.add_argument("--notes", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    data_dir = Path(args.data)
    series = load_series(data_dir)
    strategy = build_strategy(data_dir)

    base_cfg = Config(
        initial_cash=10_000.0,
        fee_rate=0.001,
        slippage=0.0005,
        max_weight=0.5,
        max_total_weight=1.0,
        rebalance_threshold=0.02,
        rebalance_every="bar",
    )
    baseline = evaluate(series, strategy, base_cfg)
    for key, target in BASELINE_EXPECTED.items():
        got = baseline["metrics"].get(key)
        if got is None or abs(got - target) > 1e-6:
            print(f"error: baseline {key}={got!r}, esperado {target!r}", file=sys.stderr)
            return 2

    family = trial_stats(ROOT / "research" / "trials.jsonl", family=FAMILY)
    variants = [
        (
            "threshold_5",
            Config(
                initial_cash=10_000.0,
                fee_rate=0.001,
                slippage=0.0005,
                max_weight=0.5,
                max_total_weight=1.0,
                rebalance_threshold=0.05,
                rebalance_every="bar",
            ),
        ),
        (
            "monthly_2",
            Config(
                initial_cash=10_000.0,
                fee_rate=0.001,
                slippage=0.0005,
                max_weight=0.5,
                max_total_weight=1.0,
                rebalance_threshold=0.02,
                rebalance_every="month",
            ),
        ),
        (
            "monthly_5",
            Config(
                initial_cash=10_000.0,
                fee_rate=0.001,
                slippage=0.0005,
                max_weight=0.5,
                max_total_weight=1.0,
                rebalance_threshold=0.05,
                rebalance_every="month",
            ),
        ),
    ]
    # Conservative family correction: all three pre-registered configs count.
    n_trials = family["n"] + len(variants)
    rows = []
    for name, cfg in variants:
        out = evaluate(series, strategy, cfg)
        metrics = out["metrics"]
        dsr = deflated_sharpe(
            out["sharpe_per_period"],
            len(out["returns"]),
            skewness(out["returns"]),
            kurtosis(out["returns"]),
            trials=n_trials,
            trial_sr_variance=family["sharpe_variance"],
        )
        passed_base = (
            (metrics.get("total_return") or -1) > 0
            and (metrics.get("sharpe") or 0) >= 0.5
            and (metrics.get("max_drawdown") or 1) < 0.15
            and dsr["dsr"] >= 0.95
        )
        dominates = (
            (metrics.get("total_return") or -1) >= 0.40503950287473933 - 1e-9
            and (metrics.get("sharpe") or 0) >= 1.2434796044604077 - 1e-9
            and (metrics.get("max_drawdown") or 1) <= 0.038243848581137184 + 1e-9
        )
        lower_friction = (
            out["trades"] < baseline["trades"]
            and out["fees_total"] < baseline["fees_total"]
        )
        verdict = args.verdict or ("candidate" if passed_base and dominates and lower_friction else "reject")
        rows.append(
            {
                "name": name,
                "config": cfg,
                "out": out,
                "dsr": dsr,
                "passed_base": passed_base,
                "dominates": dominates,
                "lower_friction": lower_friction,
                "verdict": verdict,
            }
        )

    payload = {
        "family": FAMILY,
        "baseline_trial": BASELINE_TRIAL,
        "family_prior_n": family["n"],
        "family_trials_n": n_trials,
        "family_sharpe_variance": family["sharpe_variance"],
        "baseline": {
            "metrics": baseline["metrics"],
            "trades": baseline["trades"],
            "fees_total": baseline["fees_total"],
        },
        "variants": [
            {
                "name": row["name"],
                "rebalance_threshold": row["config"].rebalance_threshold,
                "rebalance_every": row["config"].rebalance_every,
                "metrics": row["out"]["metrics"],
                "sharpe_per_period": row["out"]["sharpe_per_period"],
                "trades": row["out"]["trades"],
                "fees_total": row["out"]["fees_total"],
                "dsr": row["dsr"],
                "passed_base": row["passed_base"],
                "dominates_baseline": row["dominates"],
                "lower_friction": row["lower_friction"],
                "verdict": row["verdict"],
            }
            for row in rows
        ],
    }

    if args.record:
        ids = []
        for row in rows:
            out = row["out"]
            metrics = out["metrics"]
            trial = record_trial(
                hypothesis=(
                    f"P10.9: TSMOM combined turnover reduction {row['name']} "
                    f"(threshold={row['config'].rebalance_threshold:.0%}, "
                    f"rebalance_every={row['config'].rebalance_every}; same signal/costs; "
                    "2020-09-22->2026-12-20)"
                ),
                params={
                    "strategy": "tsmom_overlay_funding",
                    "symbols": SYMBOLS,
                    "lookbacks": [20, 40, 80],
                    "vol_window": 30,
                    "vol_target": 0.10,
                    "max_weight": 0.5,
                    "max_total_weight": 1.0,
                    "funding_threshold": 0.0003,
                    "funding_multiplier": 0.5,
                    "rebalance_threshold": row["config"].rebalance_threshold,
                    "rebalance_every": row["config"].rebalance_every,
                    "fee": row["config"].fee_rate,
                    "slippage": row["config"].slippage,
                    "baseline_trial": BASELINE_TRIAL,
                },
                data={
                    "source": "binance_vision",
                    "market": "spot",
                    "interval": "1d",
                    "symbols": SYMBOLS,
                    "bars": len(out["result"].timeline),
                    "start": START.isoformat(),
                    "end": END.isoformat(),
                },
                result={
                    "sharpe_per_period": out["sharpe_per_period"],
                    "sharpe_annual": metrics.get("sharpe"),
                    "max_drawdown": metrics.get("max_drawdown"),
                    "total_return": metrics.get("total_return"),
                    "dsr": row["dsr"]["dsr"],
                    "n_obs": len(out["returns"]),
                    "trades": out["trades"],
                    "fees_total": out["fees_total"],
                    "baseline_sharpe": baseline["metrics"].get("sharpe"),
                    "baseline_max_drawdown": baseline["metrics"].get("max_drawdown"),
                    "baseline_total_return": baseline["metrics"].get("total_return"),
                    "baseline_trades": baseline["trades"],
                    "baseline_fees_total": baseline["fees_total"],
                },
                verdict=row["verdict"],
                notes=args.notes,
                family=FAMILY,
            )
            ids.append(trial["id"])
        payload["trial_ids"] = ids

    if args.json:
        print(json.dumps(payload, indent=2, default=str))
        return 0

    b = baseline["metrics"]
    print(
        f"TSMOM combinado turnover · {START} → {END} · baseline {BASELINE_TRIAL}: "
        f"ret {b['total_return']*100:+.2f}% Sharpe {b['sharpe']:.2f} DD {b['max_drawdown']*100:.2f}% "
        f"trades {baseline['trades']} fees ${baseline['fees_total']:.2f}"
    )
    print(
        f"familia previa: N={family['n']} var={family['sharpe_variance']:.6f} · "
        f"DSR con N={n_trials} (3 configs contadas)"
    )
    for row in rows:
        m = row["out"]["metrics"]
        print(
            f"  {row['name']:<12} ret {m['total_return']*100:+7.2f}% · Sharpe {m['sharpe']:5.2f} · "
            f"DD {m['max_drawdown']*100:5.2f}% · trades {row['out']['trades']:4d} · "
            f"fees ${row['out']['fees_total']:7.2f} · DSR {row['dsr']['dsr']:.3f} · "
            f"base={row['passed_base']} domina={row['dominates']} friccion={row['lower_friction']} "
            f"→ {row['verdict']}"
        )
    if args.record:
        print("trials:", payload["trial_ids"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
