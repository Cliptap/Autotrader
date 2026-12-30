#!/usr/bin/env python3
"""Portfolio-level risk overlay study on 11-symbol carry (P10.10).

Pre-registered card:
    research/hypotheses/carry-risk-overlay-2026-12-30.md

Compares the validated 11-symbol rebalanced carry baseline (t-72368609) against
two pre-registered overlays: equity drawdown de-risking (dd_4_2) and realized
volatility de-risking (vol_3_25). Both cut target gross from 80% to 40% when
risk-off and restore it when the risk measure recovers.

Usage:
    python scripts/research_carry_overlay.py
    python scripts/research_carry_overlay.py --record
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from research.carry import (
    CarryBasisConfig,
    daily_funding,
    simulate_carry_basis,
)
from research.data import load_symbols
from research.metrics import (
    deflated_sharpe,
    kurtosis,
    skewness,
)
from research.trials import record_trial, trial_stats

SYMBOLS = (
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "BNBUSDT",
    "ADAUSDT",
    "BCHUSDT",
    "DOGEUSDT",
    "DOTUSDT",
    "LINKUSDT",
    "LTCUSDT",
    "XRPUSDT",
)
START = date(2020, 9, 22)
END = date(2026, 11, 30)
FAMILY = "funding_carry_crypto_1d"
BASELINE_TRIAL = "t-72368609"
BASELINE_EXPECTED = {
    "total_return": 0.40670722055492026,
    "sharpe": 3.3224482788860286,
    "max_drawdown": 0.06407591141660877,
    "funding_positive_day_rate": 0.7303769401330377,
    "margin_call_days": 0,
    "liquidated": False,
}


def base_config() -> CarryBasisConfig:
    return CarryBasisConfig(
        symbols=SYMBOLS,
        start=START,
        end=END,
        target_notional_pct=0.80 / len(SYMBOLS),
        spot_fee=0.0010,
        spot_slippage=0.0002,
        perp_fee=0.0005,
        perp_slippage=0.0002,
        initial_margin_rate=0.20,
        maintenance_margin_rate=0.10,
        liquidation_fee=0.005,
        initial_equity=10_000.0,
        rebalance=True,
        rebalance_band=0.05,
        intrabar=False,
    )


def load_data(data_dir: Path):
    funding = daily_funding(data_dir / "funding", SYMBOLS)
    spot = load_symbols(data_dir, list(SYMBOLS), "1d", market="spot")
    perp = load_symbols(data_dir, list(SYMBOLS), "1d", market="futures")
    return spot, perp, funding


def simulate(config: CarryBasisConfig, spot, perp, funding) -> dict:
    return simulate_carry_basis(spot, perp, funding, config)


def with_overlay(base: CarryBasisConfig, **overrides) -> CarryBasisConfig:
    values = dict(base.__dict__)
    values.update(overrides)
    return CarryBasisConfig(**values)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="Carry 11 portfolio risk overlay (P10.10).")
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--verdict", default=None)
    parser.add_argument("--notes", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    data_dir = Path(args.data)
    spot, perp, funding = load_data(data_dir)

    base = base_config()
    baseline = simulate(base, spot, perp, funding)
    for key, target in BASELINE_EXPECTED.items():
        got = baseline["metrics"].get(key, baseline.get(key))
        if isinstance(target, bool):
            if got is not target:
                print(f"error: baseline {key}={got!r}, esperado {target!r}", file=sys.stderr)
                return 2
        elif got is None or abs(float(got) - float(target)) > 1e-9:
            print(f"error: baseline {key}={got!r}, esperado {target!r}", file=sys.stderr)
            return 2

    family = trial_stats(ROOT / "research" / "trials.jsonl", family=FAMILY)
    variants = [
        (
            "dd_4_2",
            with_overlay(
                base,
                risk_overlay="drawdown",
                drawdown_trigger=0.04,
                drawdown_recovery=0.02,
                deleverage_factor=0.5,
            ),
            "drawdown 4% -> gross 40%, restore at 2% drawdown",
        ),
        (
            "vol_3_25",
            with_overlay(
                base,
                risk_overlay="vol",
                vol_window=20,
                vol_trigger=0.03,
                vol_recovery=0.025,
                deleverage_factor=0.5,
            ),
            "20d realized vol 3.0% -> gross 40%, restore at 2.5%",
        ),
    ]
    n_trials = family["n"] + len(variants)
    rows = []
    for name, config, description in variants:
        result = simulate(config, spot, perp, funding)
        metrics = result["metrics"]
        dsr = deflated_sharpe(
            result["sharpe_per_period"],
            len(result["returns"]),
            skewness(result["returns"]),
            kurtosis(result["returns"]),
            trials=n_trials,
            trial_sr_variance=family["sharpe_variance"],
        )
        passed_base = (
            (metrics.get("total_return") or -1) > 0
            and (metrics.get("sharpe") or 0) >= 0.5
            and (metrics.get("max_drawdown") or 1) < 0.15
            and result["funding_positive_day_rate"] >= 0.55
            and not result["liquidated"]
            and result["margin_call_days"] == 0
        )
        improves = (
            (metrics.get("sharpe") or 0) > BASELINE_EXPECTED["sharpe"] + 1e-9
            or (metrics.get("max_drawdown") or 1) < BASELINE_EXPECTED["max_drawdown"] - 1e-9
        )
        verdict = args.verdict or ("candidate" if passed_base and improves else "reject")
        rows.append(
            {
                "name": name,
                "description": description,
                "config": config,
                "result": result,
                "dsr": dsr,
                "passed_base": passed_base,
                "improves_baseline": improves,
                "verdict": verdict,
            }
        )

    def summary(result: dict, dsr: dict | None = None) -> dict:
        out = {
            "metrics": result["metrics"],
            "sharpe_per_period": result["sharpe_per_period"],
            "final_equity": result["final_equity"],
            "funding_total_usd": result["funding_total_usd"],
            "funding_positive_day_rate": result["funding_positive_day_rate"],
            "daily_win_rate": result["daily_win_rate"],
            "skew": result["skew"],
            "kurtosis": result["kurtosis"],
            "min_margin_ratio": result["min_margin_ratio"],
            "margin_call_days": result["margin_call_days"],
            "liquidated": result["liquidated"],
            "rebalance_fees": result["rebalance_fees"],
            "rebalance_trades": result["rebalance_trades"],
            "risk_overlay": result.get("risk_overlay"),
            "risk_off_days": result.get("risk_off_days"),
            "risk_off_switches": result.get("risk_off_switches"),
        }
        if dsr is not None:
            out["dsr"] = dsr
        return out

    payload = {
        "family": FAMILY,
        "baseline_trial": BASELINE_TRIAL,
        "family_prior_n": family["n"],
        "family_trials_n": n_trials,
        "family_sharpe_variance": family["sharpe_variance"],
        "baseline": summary(baseline) | {"days": baseline["days"], "start": baseline["start"], "end": baseline["end"]},
        "variants": [
            {
                "name": row["name"],
                "description": row["description"],
                **summary(row["result"], row["dsr"]),
                "passed_base": row["passed_base"],
                "improves_baseline": row["improves_baseline"],
                "verdict": row["verdict"],
            }
            for row in rows
        ],
    }

    if args.record:
        ids = []
        for row in rows:
            result = row["result"]
            metrics = result["metrics"]
            config = row["config"]
            trial = record_trial(
                hypothesis=(
                    f"P10.10: 11-symbol rebalanced carry + portfolio risk overlay {row['name']} "
                    f"({row['description']}); same carry/fees/margin; 2020-09-22->2026-11-30"
                ),
                params={
                    "strategy": "funding_carry_rebalanced",
                    "symbols": list(SYMBOLS),
                    "notional_pct": config.target_notional_pct,
                    "gross_notional_pct": config.target_notional_pct * len(SYMBOLS),
                    "spot_fee": config.spot_fee,
                    "spot_slippage": config.spot_slippage,
                    "perp_fee": config.perp_fee,
                    "perp_slippage": config.perp_slippage,
                    "initial_margin_rate": config.initial_margin_rate,
                    "maintenance_margin_rate": config.maintenance_margin_rate,
                    "liquidation_fee": config.liquidation_fee,
                    "rebalance": config.rebalance,
                    "rebalance_band": config.rebalance_band,
                    "risk_overlay": config.risk_overlay,
                    "drawdown_trigger": config.drawdown_trigger if config.risk_overlay == "drawdown" else None,
                    "drawdown_recovery": config.drawdown_recovery if config.risk_overlay == "drawdown" else None,
                    "vol_window": config.vol_window if config.risk_overlay == "vol" else None,
                    "vol_trigger": config.vol_trigger if config.risk_overlay == "vol" else None,
                    "vol_recovery": config.vol_recovery if config.risk_overlay == "vol" else None,
                    "deleverage_factor": config.deleverage_factor,
                    "baseline_trial": BASELINE_TRIAL,
                },
                data={
                    "source": "binance_vision_spot+um_perp+funding",
                    "market": "spot+perp",
                    "interval": "1d",
                    "symbols": list(SYMBOLS),
                    "days": result["days"],
                    "start": result["start"],
                    "end": result["end"],
                },
                result={
                    "sharpe_per_period": result["sharpe_per_period"],
                    "sharpe_annual": metrics.get("sharpe"),
                    "max_drawdown": metrics.get("max_drawdown"),
                    "total_return": metrics.get("total_return"),
                    "dsr": row["dsr"]["dsr"],
                    "n_obs": len(result["returns"]),
                    "skew": result["skew"],
                    "kurtosis": result["kurtosis"],
                    "daily_win_rate": result["daily_win_rate"],
                    "funding_positive_day_rate": result["funding_positive_day_rate"],
                    "liquidated": result["liquidated"],
                    "liquidation_day": result["liquidation_day"],
                    "min_margin_ratio": result["min_margin_ratio"],
                    "margin_call_days": result["margin_call_days"],
                    "rebalance_fees": result["rebalance_fees"],
                    "rebalance_trades": result["rebalance_trades"],
                    "intrabar_breach_days": result["intrabar_breach_days"],
                    "entry_fees": result["entry_fees"],
                    "exit_fees": result["exit_fees"],
                    "funding_total_usd": result["funding_total_usd"],
                    "risk_overlay": result["risk_overlay"],
                    "risk_off_days": result["risk_off_days"],
                    "risk_off_switches": result["risk_off_switches"],
                    "baseline_sharpe": baseline["metrics"].get("sharpe"),
                    "baseline_max_drawdown": baseline["metrics"].get("max_drawdown"),
                    "baseline_total_return": baseline["metrics"].get("total_return"),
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
        f"Carry 11 overlay · {START} → {END} · baseline {BASELINE_TRIAL}: "
        f"ret {b['total_return']*100:+.2f}% Sharpe {b['sharpe']:.2f} DD {b['max_drawdown']*100:.2f}% "
        f"fees rebal ${baseline['rebalance_fees']:.2f} · margin calls {baseline['margin_call_days']}"
    )
    print(
        f"familia previa: N={family['n']} var={family['sharpe_variance']:.6f} · "
        f"DSR diagnóstico con N={n_trials}"
    )
    for row in rows:
        r = row["result"]
        m = r["metrics"]
        print(
            f"  {row['name']:<10} ret {m['total_return']*100:+7.2f}% · Sharpe {m['sharpe']:5.2f} · "
            f"DD {m['max_drawdown']*100:5.2f}% · funding+ {r['funding_positive_day_rate']*100:5.1f}% · "
            f"switches {r['risk_off_switches']:2d} days {r['risk_off_days']:4d} · "
            f"margin calls {r['margin_call_days']} · fees ${r['rebalance_fees']:.2f} · "
            f"DSR {row['dsr']['dsr']:.3f} · base={row['passed_base']} mejora={row['improves_baseline']} "
            f"→ {row['verdict']}"
        )
    if args.record:
        print("trials:", payload["trial_ids"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
