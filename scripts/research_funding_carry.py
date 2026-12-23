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

from research.carry import (  # noqa: E402
    CarryBasisConfig,
    CarryConfig,
    daily_funding,
    simulate_carry,
    simulate_carry_basis,
)
from research.data import load_symbols  # noqa: E402
from research.trials import record_trial  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Carry de funding delta-neutral (modelo simplificado).")
    parser.add_argument("--data", default=str(ROOT / "data" / "history" / "funding"))
    parser.add_argument("--spot-data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--perp-data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--model", choices=("simplified", "basis", "rebalanced"), default="simplified")
    parser.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT")
    parser.add_argument("--start", default="2020-09-22")
    parser.add_argument("--end", default="2026-11-30")
    parser.add_argument("--notional-pct", type=float, default=0.20)
    parser.add_argument(
        "--gross-notional-pct",
        type=float,
        default=None,
        help="notional total como fracción del equity, repartido en partes iguales entre los símbolos (pisa --notional-pct en basis/rebalanced)",
    )
    parser.add_argument("--entry-fee", type=float, default=0.0015)
    parser.add_argument("--exit-fee", type=float, default=0.0015)
    parser.add_argument("--spot-fee", type=float, default=0.0010)
    parser.add_argument("--spot-slippage", type=float, default=0.0002)
    parser.add_argument("--perp-fee", type=float, default=0.0005)
    parser.add_argument("--perp-slippage", type=float, default=0.0002)
    parser.add_argument("--initial-margin-rate", type=float, default=0.20)
    parser.add_argument("--maintenance-margin-rate", type=float, default=0.10)
    parser.add_argument("--liquidation-fee", type=float, default=0.005)
    parser.add_argument("--rebalance-band", type=float, default=0.05)
    parser.add_argument("--intrabar", action="store_true")
    parser.add_argument("--equity", type=float, default=10_000.0)
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--verdict", default=None)
    parser.add_argument("--notes", default="")
    parser.add_argument("--json", action="store_true")
    return parser


def suggested_verdict(result: dict) -> str:
    metrics = result["metrics"]
    if "liquidated" in result and result.get("liquidated"):
        return "reject"
    if "margin_call_days" in result and result.get("margin_call_days", 0) > 0:
        return "reject"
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
    if args.model in ("basis", "rebalanced"):
        spot_series = load_symbols(Path(args.spot_data), list(symbols), "1d", market="spot")
        perp_series = load_symbols(Path(args.perp_data), list(symbols), "1d", market="futures")
        per_symbol_pct = (
            args.gross_notional_pct / len(symbols)
            if args.gross_notional_pct is not None
            else args.notional_pct
        )
        config = CarryBasisConfig(
            symbols=symbols,
            start=date.fromisoformat(args.start),
            end=date.fromisoformat(args.end),
            target_notional_pct=per_symbol_pct,
            spot_fee=args.spot_fee,
            spot_slippage=args.spot_slippage,
            perp_fee=args.perp_fee,
            perp_slippage=args.perp_slippage,
            initial_margin_rate=args.initial_margin_rate,
            maintenance_margin_rate=args.maintenance_margin_rate,
            liquidation_fee=args.liquidation_fee,
            initial_equity=args.equity,
            rebalance=args.model == "rebalanced",
            rebalance_band=args.rebalance_band,
            intrabar=args.intrabar,
        )
        result = simulate_carry_basis(spot_series, perp_series, funding, config)
        result_params = {
            "strategy": "funding_carry_rebalanced" if args.model == "rebalanced" else "funding_carry_basis",
            "symbols": list(symbols),
            "notional_pct": config.target_notional_pct,
            "gross_notional_pct": (
                config.target_notional_pct * len(symbols) if args.gross_notional_pct is not None else None
            ),
            "spot_fee": config.spot_fee,
            "spot_slippage": config.spot_slippage,
            "perp_fee": config.perp_fee,
            "perp_slippage": config.perp_slippage,
            "initial_margin_rate": config.initial_margin_rate,
            "maintenance_margin_rate": config.maintenance_margin_rate,
            "rebalance": config.rebalance,
            "rebalance_band": config.rebalance_band,
            "intrabar": config.intrabar,
        }
        result_data = {
            "source": "binance_vision_spot+um_perp+funding",
            "symbols": list(symbols),
            "interval": "1d",
            "days": result["days"],
            "start": result["start"],
            "end": result["end"],
        }
        result_payload = {
            "sharpe_per_period": result["sharpe_per_period"],
            "sharpe_annual": result["metrics"].get("sharpe"),
            "max_drawdown": result["metrics"].get("max_drawdown"),
            "total_return": result["metrics"].get("total_return"),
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
        }
        model_config = {
            "symbols": list(symbols),
            "start": config.start.isoformat(),
            "end": config.end.isoformat(),
            "notional_pct": config.target_notional_pct,
            "gross_notional_pct": (
                config.target_notional_pct * len(symbols) if args.gross_notional_pct is not None else None
            ),
            "spot_fee": config.spot_fee,
            "spot_slippage": config.spot_slippage,
            "perp_fee": config.perp_fee,
            "perp_slippage": config.perp_slippage,
            "initial_margin_rate": config.initial_margin_rate,
            "maintenance_margin_rate": config.maintenance_margin_rate,
            "liquidation_fee": config.liquidation_fee,
            "rebalance": config.rebalance,
            "rebalance_band": config.rebalance_band,
            "intrabar": config.intrabar,
            "initial_equity": config.initial_equity,
        }
    else:
        config = CarryConfig(
            symbols=symbols,
            start=date.fromisoformat(args.start),
            end=date.fromisoformat(args.end),
            notional_pct=args.notional_pct,
            entry_fee=args.entry_fee,
            exit_fee=args.exit_fee,
            initial_equity=args.equity,
        )
        result = simulate_carry(funding, config)
        result_params = {
            "strategy": "funding_carry",
            "symbols": list(symbols),
            "notional_pct": config.notional_pct,
            "entry_fee": config.entry_fee,
            "exit_fee": config.exit_fee,
        }
        result_data = {
            "source": "binance_vision_funding",
            "symbols": list(symbols),
            "interval": "8h_funding",
            "days": result["days"],
            "start": result["start"],
            "end": result["end"],
        }
        result_payload = {
            "sharpe_per_period": result["sharpe_per_period"],
            "sharpe_annual": result["metrics"].get("sharpe"),
            "max_drawdown": result["metrics"].get("max_drawdown"),
            "total_return": result["metrics"].get("total_return"),
            "n_obs": len(result["returns"]),
            "skew": result["skew"],
            "kurtosis": result["kurtosis"],
            "daily_win_rate": result["daily_win_rate"],
            "funding_positive_day_rate": result["funding_positive_day_rate"],
        }
        model_config = {
            "symbols": list(symbols),
            "start": config.start.isoformat(),
            "end": config.end.isoformat(),
            "notional_pct": config.notional_pct,
            "entry_fee": config.entry_fee,
            "exit_fee": config.exit_fee,
            "initial_equity": config.initial_equity,
        }
    verdict = args.verdict or suggested_verdict(result)
    payload = {
        "model": args.model,
        "config": model_config,
        "result": {key: value for key, value in result.items() if key not in ("equity_curve", "returns")},
        "returns": result["returns"],
        "suggested_verdict": suggested_verdict(result),
        "verdict": verdict,
    }
    if args.record:
        entry = record_trial(
            hypothesis=(
                "Carry funding delta-neutral basis model (spot long + perp short, margin, fees) "
                if args.model == "basis"
                else "Carry funding delta-neutral always-on 4 symbols (spot long + perp short)"
            ),
            params=result_params,
            data=result_data,
            result=result_payload,
            verdict=verdict,
            notes=args.notes,
        )
        payload["trial_id"] = entry["id"]
    if args.json:
        print(json.dumps(payload, indent=2, default=str))
        return 0
    metrics = result["metrics"]
    print("Carry de funding delta-neutral " + (
        "(spot+perp basis/margin)" if args.model == "basis"
        else "(rebalanceo de notional)" if args.model == "rebalanced"
        else "(modelo simplificado)"
    ))
    print(f"  rango              {result['start']} → {result['end']} ({result['days']} días)")
    print(f"  retorno neto       {metrics['total_return'] * 100:+.2f}%  (equity {result['final_equity']:,.2f})")
    print(f"  Sharpe anual       {metrics['sharpe'] if metrics['sharpe'] is None else round(metrics['sharpe'], 2)}")
    print(f"  max drawdown       {metrics['max_drawdown'] * 100:.2f}%")
    print(f"  días funding +     {result['funding_positive_day_rate'] * 100:.1f}%  · win diario {result['daily_win_rate'] * 100:.1f}%")
    if args.model in ("basis", "rebalanced"):
        print(f"  margen mínimo      {result['min_margin_ratio']:.3f}  · margin calls {result['margin_call_days']} · liquidado {result['liquidated']}")
        print(f"  fees entrada/salida ${result['entry_fees']:,.2f} / ${result['exit_fees']:,.2f}")
        if args.model == "rebalanced":
            print(f"  rebalanceo         {result['rebalance_trades']} trades · fees ${result['rebalance_fees']:,.2f} · intrabar brechas {result['intrabar_breach_days']}")
    else:
        print(f"  cargos entrada/salida  ${result['entry_cost']:,.2f} / ${result['exit_cost']:,.2f}")
    print(f"  funding total USD  ${result['funding_total_usd']:,.2f}")
    for symbol, total in result.get("per_symbol_funding_rate_sum", {}).items():
        print(f"    {symbol:<8} suma tasas {total * 100:+.2f}%")
    print(f"  sugerido: {payload['suggested_verdict']} · veredicto: {verdict}")
    if args.record:
        print(f"  trial registrado: {payload['trial_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
