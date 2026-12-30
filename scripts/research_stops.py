#!/usr/bin/env python3
"""Dynamic stop-loss study on the TSMOM combined strategy (TSMOM crypto 1d).

Pre-registered card:
    research/hypotheses/tsmom-combined-dynamic-stop-2026-12-30.md

Usage:
    python scripts/research_stops.py
    python scripts/research_stops.py --record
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
from research.metrics import deflated_sharpe, performance
from research.stops import StopConfig, simulate_with_stop
from research.strategies.tsmom_combined import TsmomOverlayFunding
from research.strategies.tsmom_filters import TsmomFundingParams
from research.strategies.tsmom_overlay import TsmomOverlayParams
from research.trials import record_trial, trial_stats

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
START = date(2020, 9, 22)
END = date(2026, 12, 20)
FAMILY = "tsmom_crypto_1d"
BASELINE_TRIAL = "t-3eac3b52"


def load_series(data_dir: Path) -> dict[str, list]:
    raw = load_symbols(data_dir, SYMBOLS, "1d", market="spot")
    out = {}
    for symbol, bars in raw.items():
        out[symbol] = [
            bar
            for bar in bars
            if START <= datetime.fromtimestamp(bar.timestamp / 1000, tz=UTC).date() <= END
        ]
    return out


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


def _metrics_payload(metrics: dict) -> dict:
    return {
        "total_return": metrics.get("total_return"),
        "cagr": metrics.get("cagr"),
        "sharpe": metrics.get("sharpe"),
        "max_drawdown": metrics.get("max_drawdown"),
        "volatility": metrics.get("annual_volatility"),
    }


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="Stop loss dinámico sobre TSMOM combinado (2026-12-30).")
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--verdict", default=None)
    parser.add_argument("--notes", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    data_dir = Path(args.data)
    series = load_series(data_dir)
    strategy = build_strategy(data_dir)
    config = Config(
        initial_cash=10_000.0,
        fee_rate=0.001,
        slippage=0.0005,
        max_weight=0.5,
        max_total_weight=1.0,
        rebalance_threshold=0.02,
    )

    baseline_engine = run_backtest(series, strategy, config)
    baseline_metrics = performance(baseline_engine.equity, 365.0)
    no_stop = simulate_with_stop(series, strategy, config, StopConfig(mode="none"))
    # Hard validation: no-stop overlay must reproduce the engine curve exactly.
    max_diff = max(abs(a - b) for a, b in zip(baseline_engine.equity, no_stop["equity"]))
    if max_diff > 1e-6:
        print(f"error: no-stop simulator difiere del engine (max diff {max_diff})", file=sys.stderr)
        return 2

    baseline_sharpe_ref = round(float(baseline_metrics["sharpe"]), 2)
    baseline_dd_ref = round(float(baseline_metrics["max_drawdown"]), 4)
    family = trial_stats(ROOT / "research" / "trials.jsonl", family=FAMILY)
    variants = [
        ("fixed_8", StopConfig(mode="fixed", stop_pct=0.08)),
        ("trailing_8", StopConfig(mode="trailing", stop_pct=0.08)),
        ("atr14_x3", StopConfig(mode="atr", atr_window=14, atr_multiplier=3.0)),
    ]
    rows = []
    for name, stop_cfg in variants:
        result = simulate_with_stop(series, strategy, config, stop_cfg)
        metrics = result["metrics"]
        sr = result["sharpe_per_period"]
        dsr = deflated_sharpe(
            sr,
            len(result["returns"]),
            result["skew"],
            result["kurt"],
            trials=max(family["n"] + 1, 1),
            trial_sr_variance=family["sharpe_variance"],
        )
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
        verdict = "candidate" if (passed_base and dominates) else "reject"
        rows.append(
            {
                "name": name,
                "stop": stop_cfg,
                "result": result,
                "metrics": _metrics_payload(metrics),
                "sr_per_period": sr,
                "dsr": dsr,
                "passed_base": passed_base,
                "dominates": dominates,
                "trades": len(result["trades"]),
                "stops": len(result["stop_events"]),
                "verdict": args.verdict or verdict,
            }
        )

    payload = {
        "family": FAMILY,
        "baseline_trial": BASELINE_TRIAL,
        "baseline": _metrics_payload(baseline_metrics),
        "baseline_sharpe_ref": baseline_sharpe_ref,
        "baseline_dd_ref": baseline_dd_ref,
        "family_prior_n": family["n"],
        "family_prior_variance": family["sharpe_variance"],
        "variants": [
            {
                "name": row["name"],
                "mode": row["stop"].mode,
                "stop_pct": row["stop"].stop_pct if row["stop"].mode in ("fixed", "trailing") else None,
                "atr_window": row["stop"].atr_window if row["stop"].mode == "atr" else None,
                "atr_multiplier": row["stop"].atr_multiplier if row["stop"].mode == "atr" else None,
                "metrics": row["metrics"],
                "dsr": row["dsr"],
                "trades": row["trades"],
                "stops": row["stops"],
                "passed_base": row["passed_base"],
                "dominates_baseline": row["dominates"],
                "verdict": row["verdict"],
            }
            for row in rows
        ],
    }

    if args.record:
        recorded = []
        for row in rows:
            stop_cfg = row["stop"]
            trial = record_trial(
                hypothesis=(
                    f"P10.7: TSMOM combined (t-3eac3b52) + dynamic stop {row['name']} "
                    "(stop checked at close, next-open exit, blocked until signal resets)"
                ),
                params={
                    "strategy": "tsmom_overlay_funding_stop",
                    "stop_mode": stop_cfg.mode,
                    "stop_pct": stop_cfg.stop_pct if stop_cfg.mode in ("fixed", "trailing") else None,
                    "atr_window": stop_cfg.atr_window if stop_cfg.mode == "atr" else None,
                    "atr_multiplier": stop_cfg.atr_multiplier if stop_cfg.mode == "atr" else None,
                    "lookbacks": [20, 40, 80],
                    "vol_target": 0.10,
                    "funding_threshold": 0.0003,
                    "funding_multiplier": 0.5,
                    "fee": config.fee_rate,
                    "slippage": config.slippage,
                    "baseline_trial": BASELINE_TRIAL,
                },
                data={
                    "source": "binance_vision",
                    "market": "spot",
                    "interval": "1d",
                    "symbols": SYMBOLS,
                    "bars": len(row["result"]["timeline"]),
                    "start": START.isoformat(),
                    "end": END.isoformat(),
                },
                result={
                    "sharpe_per_period": row["sr_per_period"],
                    "sharpe_annual": row["metrics"]["sharpe"],
                    "max_drawdown": row["metrics"]["max_drawdown"],
                    "total_return": row["metrics"]["total_return"],
                    "dsr": row["dsr"]["dsr"],
                    "n_obs": len(row["result"]["returns"]),
                    "skew": row["result"]["skew"],
                    "kurt": row["result"]["kurt"],
                    "trades": row["trades"],
                    "stop_events": row["stops"],
                    "baseline_sharpe": baseline_metrics["sharpe"],
                    "baseline_max_drawdown": baseline_metrics["max_drawdown"],
                },
                verdict=row["verdict"],
                notes=args.notes,
                family=FAMILY,
            )
            recorded.append(trial["id"])
        payload["trial_ids"] = recorded

    if args.json:
        print(json.dumps(payload, indent=2, default=str))
        return 0

    print(
        f"TSMOM combinado + stops · {START} → {END} · baseline {BASELINE_TRIAL}: "
        f"ret {baseline_metrics['total_return']*100:+.2f}% Sharpe {baseline_metrics['sharpe']:.2f} "
        f"DD {baseline_metrics['max_drawdown']*100:.2f}% (validación no-stop diff={max_diff:.2e})"
    )
    print("familia previa: N=", family["n"], "varianza SR/per=", round(family["sharpe_variance"], 6))
    for row in rows:
        m = row["metrics"]
        print(
            f"  {row['name']:<12} ret {m['total_return']*100:+7.2f}% · Sharpe {m['sharpe']:5.2f} · "
            f"DD {m['max_drawdown']*100:5.2f}% · trades {row['trades']:4d} · stops {row['stops']:3d} · "
            f"DSR {row['dsr']['dsr']:.3f} · base={row['passed_base']} domina={row['dominates']} → {row['verdict']}"
        )
    if args.record:
        print("trials:", payload["trial_ids"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
