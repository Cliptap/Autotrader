#!/usr/bin/env python3
"""VRP feasibility study from Deribit DVOL vs realized variance (P10.3).

Pre-registered card: research/hypotheses/deribit-vrp-2026-12-23.md

Usage:
    python scripts/research_vrp.py
    python scripts/research_vrp.py --json
    python scripts/research_vrp.py --record --verdict candidate --notes "..."
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from research.data import load_symbols  # noqa: E402
from research.trials import record_trial  # noqa: E402
from research.vrp import (  # noqa: E402
    closes_by_day,
    evaluate_vrp,
    load_dvol_csv,
    suggested_verdict,
)

DEFAULT_START = date(2021, 3, 24)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Proxy sintético de VRP con DVOL (Deribit).")
    parser.add_argument("--dvol-dir", default=str(ROOT / "data" / "history" / "deribit"))
    parser.add_argument("--price-data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--assets", default="BTC,ETH")
    parser.add_argument("--start", default=DEFAULT_START.isoformat())
    parser.add_argument("--cycle-days", type=int, default=30)
    parser.add_argument("--cost-points", type=float, default=2.0)
    parser.add_argument("--family", default="deribit_vrp_crypto")
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--verdict", default=None)
    parser.add_argument("--notes", default="")
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    assets = [item.strip().upper() for item in args.assets.split(",") if item.strip()]
    dvol_by_currency = {}
    closes = {}
    price_symbols = [f"{asset}USDT" for asset in assets]
    bars_by_symbol = load_symbols(args.price_data, price_symbols, "1d", market="spot")
    for asset in assets:
        dvol_by_currency[asset] = load_dvol_csv(Path(args.dvol_dir) / f"dvol_{asset}.csv")
        closes[asset] = closes_by_day(bars_by_symbol[f"{asset}USDT"])

    start = date.fromisoformat(args.start)
    evaluation = evaluate_vrp(
        dvol_by_currency,
        closes,
        start=start,
        cycle_days=args.cycle_days,
        cost_points=args.cost_points,
    )
    verdict = args.verdict or suggested_verdict(evaluation)
    portfolio = evaluation["portfolio"]["stats"]
    payload = {
        "family": args.family,
        "assets": assets,
        "start": args.start,
        "cycle_days": args.cycle_days,
        "cost_points": args.cost_points,
        "suggested_verdict": suggested_verdict(evaluation),
        "verdict": verdict,
        "portfolio": evaluation["portfolio"],
        "per_asset": {
            currency: {"stats": data["stats"], "first": data["windows"][0] if data["windows"] else None}
            for currency, data in evaluation["per_asset"].items()
        },
        "sensitivity": evaluation["sensitivity"],
    }

    if args.record:
        n_obs = portfolio.get("n", 0)
        result_payload = {
            "sharpe_per_period": portfolio.get("sharpe_per_period", 0.0),
            "sharpe_annual": portfolio.get("sharpe_annual", 0.0),
            "mean_net_points": portfolio.get("mean_net", 0.0),
            "hit_rate_net": portfolio.get("hit_rate_net", 0.0),
            "max_drawdown_points": portfolio.get("max_drawdown_points", 0.0),
            "worst_cycle": portfolio.get("worst_cycle", 0.0),
            "n_obs": n_obs,
            "skew": portfolio.get("skew", 0.0),
            "kurt": portfolio.get("kurtosis", 0.0),
            "dsr": portfolio.get("dsr_single_trial", 0.0),
            "per_asset": {c: d["stats"] for c, d in evaluation["per_asset"].items()},
        }
        windows = [
            {"start": w["start"].isoformat(), "dvol": w["dvol"], "rv": w["rv"], "net": w["net"]}
            for w in next(iter(evaluation["per_asset"].values()))["windows"]
        ]
        entry = record_trial(
            hypothesis=(
                "P10.3: synthetic short 30d variance VRP proxy (DVOL strike vs subsequent "
                "realized variance) on BTC/ETH, 50/50 portfolio, cost 2 vol points/cycle"
            ),
            params={
                "strategy": "deribit_vrp",
                "cycle_days": args.cycle_days,
                "cost_points": args.cost_points,
                "start": args.start,
            },
            data={
                "source": "deribit_dvol+binance_spot",
                "interval": f"{args.cycle_days}d_cycle",
                "symbols": assets,
                "start": evaluation["start"],
                "end": max((w["maturity"] for w in next(iter(evaluation["per_asset"].values()))["windows"]), default=args.start).isoformat()
                if evaluation["per_asset"]
                else args.start,
                "windows": windows,
            },
            result=result_payload,
            verdict=verdict,
            notes=args.notes,
            family=args.family,
        )
        payload["trial_id"] = entry["id"]

    if args.json:
        print(json.dumps(payload, indent=2, default=str))
        return 0

    print("VRP proxy — short 30d variance vs DVOL (synthetic, no option chain)")
    print(f"  rango inicio {evaluation['start']} · ciclo {evaluation['cycle_days']}d · costo {evaluation['cost_points']:.1f} vol pts")
    for currency, data in evaluation["per_asset"].items():
        s = data["stats"]
        print(
            f"  {currency}: n={s['n']} mean net={s['mean_net']:+.2f} pts · hit={s['hit_rate_net']*100:.1f}% · "
            f"Sharpe={s['sharpe_annual']:.2f} · gat={s['max_drawdown_points']:.1f} pts · peor={s['worst_cycle']:+.1f}"
        )
    print(
        f"  cartera 50/50: n={portfolio['n']} mean net={portfolio['mean_net']:+.2f} pts · hit={portfolio['hit_rate_net']*100:.1f}% · "
        f"Sharpe={portfolio['sharpe_annual']:.2f} · DSR(1 trial)={portfolio['dsr_single_trial']:.3f} · "
        f"gat={portfolio['max_drawdown_points']:.1f} pts · peor={portfolio['worst_cycle']:+.1f}"
    )
    print("  sensibilidad costo (cartera): " + " · ".join(
        f"c={key.split('_')[1]} mean={val['mean_net']:+.2f} Sharpe={val['sharpe_annual']:.2f}"
        for key, val in evaluation["sensitivity"].items()
    ))
    print(f"  sugerido: {payload['suggested_verdict']} · veredicto: {verdict}")
    if args.record:
        print(f"  trial registrado: {payload['trial_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
