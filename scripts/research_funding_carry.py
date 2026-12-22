#!/usr/bin/env python3
"""Funding carry research backtest (delta-neutral simplified model).

Preregistered card:
    research/hypotheses/carry-funding-2026-12-22.md

Usage:
    python scripts/research_funding_carry.py
    python scripts/research_funding_carry.py --json
    python scripts/research_funding_carry.py --record --verdict reject --notes "..."
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from research.carry import CarryConfig, daily_funding, simulate_carry  # noqa: E402
from research.trials import record_trial  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Carry de funding delta-neutral (modelo simplificado).")
    parser.add_argument("--data", default=str(ROOT / "data" / "history" / "funding"))
    parser.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT")
    parser.add_argument("--start", default="2020-09-22")
    parser.add_argument("--end", default="2026-11-30")
    parser.add_argument("--notional-pct", type=float, default=0.25)
    parser.add_argument("--entry-fee", type=float, default=0.0015)
    parser.add_argument("--exit-fee", type=float, default=0.0015)
    parser.add_argument("--equity", type=float, default=10_000.0)
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--verdict", default=None)
    parser.add_argument("--notes", default="")
    parser.add_argument("--json", action="store_true")
    return parser


def suggested_verdict(result: dict) -> str:
    metrics = result["metrics"]
    return (
        "candidate"
        if metrics.get("total_return", 0) > 0
        and (metrics.get("sharpe") or 0) >= 0.5
        and (metrics.get("max_drawdown") or 1) < 0.15
        and result["funding_positive_day_rate"] >= 0.55
        else "reject"
    )


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    symbols = tuple(item.strip().upper() for item in args.symbols.split(",") if item.strip())
    config = CarryConfig(
        symbols=symbols,
        start=date.fromisoformat(args.start),
        end=date.fromisoformat(args.end),
        notional_pct=args.notional_pct,
        entry_fee=args.entry_fee,
        exit_fee=args.exit_fee,
        initial_equity=args.equity,
    )
    funding = daily_funding(Path(args.data), symbols)
    result = simulate_carry(funding, config)
    verdict = args.verdict or suggested_verdict(result)
    payload = {
        "config": {
            "symbols": list(symbols),
            "start": config.start.isoformat(),
            "end": config.end.isoformat(),
            "notional_pct": config.notional_pct,
            "entry_fee": config.entry_fee,
            "exit_fee": config.exit_fee,
            "initial_equity": config.initial_equity,
        },
        "result": {key: value for key, value in result.items() if key not in ("equity_curve", "returns")},
        "returns": result["returns"],
        "suggested_verdict": suggested_verdict(result),
        "verdict": verdict,
    }
    if args.record:
        entry = record_trial(
            hypothesis="Carry funding delta-neutral always-on 4 symbols (spot long + perp short)",
            params={
                "strategy": "funding_carry",
                "symbols": list(symbols),
                "notional_pct": config.notional_pct,
                "entry_fee": config.entry_fee,
                "exit_fee": config.exit_fee,
            },
            data={
                "source": "binance_vision_funding",
                "symbols": list(symbols),
                "interval": "8h_funding",
                "days": result["days"],
                "start": result["start"],
                "end": result["end"],
            },
            result={
                "sharpe_per_period": result["sharpe_per_period"],
                "sharpe_annual": result["metrics"].get("sharpe"),
                "max_drawdown": result["metrics"].get("max_drawdown"),
                "total_return": result["metrics"].get("total_return"),
                "n_obs": len(result["returns"]),
                "skew": result["skew"],
                "kurtosis": result["kurtosis"],
                "daily_win_rate": result["daily_win_rate"],
                "funding_positive_day_rate": result["funding_positive_day_rate"],
            },
            verdict=verdict,
            notes=args.notes,
        )
        payload["trial_id"] = entry["id"]
    if args.json:
        print(json.dumps(payload, indent=2, default=str))
        return 0
    metrics = result["metrics"]
    print("Carry de funding delta-neutral (modelo simplificado)")
    print(f"  rango              {result['start']} → {result['end']} ({result['days']} días)")
    print(f"  retorno neto       {metrics['total_return'] * 100:+.2f}%  (equity {result['final_equity']:,.2f})")
    print(f"  Sharpe anual       {metrics['sharpe'] if metrics['sharpe'] is None else round(metrics['sharpe'], 2)}")
    print(f"  max drawdown       {metrics['max_drawdown'] * 100:.2f}%")
    print(f"  días funding +     {result['funding_positive_day_rate'] * 100:.1f}%  · win diario {result['daily_win_rate'] * 100:.1f}%")
    print(f"  cargos entrada/salida  ${result['entry_cost']:,.2f} / ${result['exit_cost']:,.2f}")
    print(f"  funding total USD  ${result['funding_total_usd']:,.2f}")
    for symbol, total in result["per_symbol_funding_rate_sum"].items():
        print(f"    {symbol:<8} suma tasas {total * 100:+.2f}%")
    print(f"  sugerido: {payload['suggested_verdict']} · veredicto: {verdict}")
    if args.record:
        print(f"  trial registrado: {payload['trial_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
