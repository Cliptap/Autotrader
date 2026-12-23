#!/usr/bin/env python3
"""Evaluate the $100 micro-capital TSMOM spot strategy (P10.6).

Pre-registered card: research/hypotheses/tsmom-micro-100-2026-12-23.md

Usage:
    python scripts/research_micro.py
    python scripts/research_micro.py --record --verdict candidate --notes "..."
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from research.data import load_funding, load_symbols  # noqa: E402
from research.micro import MicroConfig, btc_benchmark, simulate_micro  # noqa: E402
from research.strategies.tsmom_combined import TsmomOverlayFunding  # noqa: E402
from research.strategies.tsmom_filters import TsmomFundingParams  # noqa: E402
from research.strategies.tsmom_overlay import TsmomOverlayParams  # noqa: E402
from research.trials import record_trial  # noqa: E402

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
START = date(2020, 9, 22)
END = date(2026, 12, 20)
FAMILY = "tsmom_crypto_1d_micro"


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


def load_series(data_dir: Path) -> dict[str, list]:
    raw = load_symbols(data_dir, SYMBOLS, "1d", market="spot")
    selected = {}
    for symbol, bars in raw.items():
        selected[symbol] = [
            bar
            for bar in bars
            if START <= datetime.fromtimestamp(bar.timestamp / 1000, tz=timezone.utc).date() <= END
        ]
    return selected


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="TSMOM micro-capital $100 spot (P10.6).")
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--initial-cash", type=float, default=100.0)
    parser.add_argument("--max-position", type=float, default=10.0)
    parser.add_argument("--min-notional", type=float, default=5.0)
    parser.add_argument("--fee", type=float, default=0.001)
    parser.add_argument("--slippage", type=float, default=0.0005)
    parser.add_argument("--stop-pct", type=float, default=0.08)
    parser.add_argument("--target-r", type=float, default=2.0)
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--verdict", default=None)
    parser.add_argument("--notes", default="")
    parser.add_argument("--json", action="store_true")
    return parser


def suggested_verdict(result: dict, benchmark: dict) -> str:
    metrics = result["metrics"]
    bench_sharpe = benchmark["metrics"].get("sharpe")
    ok = (
        metrics.get("total_return", -1) > 0
        and (metrics.get("sharpe") or 0) >= 0.5
        and (metrics.get("max_drawdown") or 1) < 0.15
        and result["dsr"] >= 0.95
        and bench_sharpe is not None
        and (metrics.get("sharpe") or 0) > bench_sharpe
    )
    return "candidate" if ok else "reject"


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    data_dir = Path(args.data)
    series = load_series(data_dir)
    strategy = build_strategy(data_dir)
    cfg = MicroConfig(
        initial_cash=args.initial_cash,
        max_position_dollars=args.max_position,
        min_notional=args.min_notional,
        fee_rate=args.fee,
        slippage=args.slippage,
        stop_pct=args.stop_pct,
        target_r=args.target_r,
    )
    result = simulate_micro(series, strategy, cfg)
    benchmark = btc_benchmark(series, cfg)
    verdict = args.verdict or suggested_verdict(result, benchmark)
    metrics = result["metrics"]
    bench_metrics = benchmark["metrics"]
    payload = {
        "family": FAMILY,
        "symbols": SYMBOLS,
        "start": START.isoformat(),
        "end": END.isoformat(),
        "config": {
            "initial_cash": cfg.initial_cash,
            "max_position_dollars": cfg.max_position_dollars,
            "min_notional": cfg.min_notional,
            "fee_rate": cfg.fee_rate,
            "slippage": cfg.slippage,
            "stop_pct": cfg.stop_pct,
            "target_r": cfg.target_r,
        },
        "metrics": metrics,
        "trades": result["trades_count"],
        "fees_total": result["fees_total"],
        "final_equity": result["final_equity"],
        "dsr": result["dsr"],
        "psr_zero": result["psr_zero"],
        "sharpe_per_period": result["sharpe_per_period"],
        "skew": result["skew"],
        "kurt": result["kurt"],
        "benchmark": {
            "symbol": "BTCUSDT",
            "final_equity": benchmark["final_equity"],
            "metrics": bench_metrics,
            "excess_return": (metrics.get("total_return") or 0) - (bench_metrics.get("total_return") or 0),
            "excess_sharpe": (metrics.get("sharpe") or 0) - (bench_metrics.get("sharpe") or 0),
        },
        "suggested_verdict": suggested_verdict(result, benchmark),
        "verdict": verdict,
    }
    if args.record:
        trial_result = {
            "sharpe_per_period": result["sharpe_per_period"],
            "sharpe_annual": metrics.get("sharpe"),
            "max_drawdown": metrics.get("max_drawdown"),
            "total_return": metrics.get("total_return"),
            "dsr": result["dsr"],
            "n_obs": len(result["returns"]),
            "skew": result["skew"],
            "kurt": result["kurt"],
            "trades": result["trades_count"],
            "fees_total": result["fees_total"],
            "final_equity": result["final_equity"],
            "benchmark_symbol": "BTCUSDT",
            "benchmark_total_return": bench_metrics.get("total_return"),
            "benchmark_sharpe_annual": bench_metrics.get("sharpe"),
            "excess_return": payload["benchmark"]["excess_return"],
            "excess_sharpe": payload["benchmark"]["excess_sharpe"],
        }
        entry = record_trial(
            hypothesis=(
                "P10.6: $100 micro-capital TSMOM combined spot (4 symbols), max $10/asset, "
                "min order $5, stop 8%/target 16%, next-open execution, fee+slippage"
            ),
            params={
                "strategy": "tsmom_overlay_funding_micro",
                "initial_cash": cfg.initial_cash,
                "max_position_dollars": cfg.max_position_dollars,
                "min_notional": cfg.min_notional,
                "fee": cfg.fee_rate,
                "slippage": cfg.slippage,
                "stop_pct": cfg.stop_pct,
                "target_r": cfg.target_r,
                "lookbacks": [20, 40, 80],
                "funding_threshold": 0.0003,
                "funding_multiplier": 0.5,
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
            result=trial_result,
            verdict=verdict,
            notes=args.notes,
            family=FAMILY,
        )
        payload["trial_id"] = entry["id"]

    if args.json:
        print(json.dumps(payload, indent=2, default=str))
        return 0

    print("TSMOM combinado micro-capital $100 spot (P10.6)")
    print(f"  rango {START} → {END} · {len(result['timeline'])} barras · {result['trades_count']} trades · fees ${result['fees_total']:.2f}")
    print(
        f"  retorno neto {metrics['total_return'] * 100:+.2f}% · equity final ${result['final_equity']:.2f} · "
        f"Sharpe {metrics['sharpe'] if metrics['sharpe'] is None else round(metrics['sharpe'], 2)} · "
        f"max DD {metrics['max_drawdown'] * 100:.2f}% · vol {metrics['annual_volatility'] * 100:.2f}%"
    )
    print(f"  DSR (familia {FAMILY}, N=1) {result['dsr']:.3f} · PSR {result['psr_zero']:.3f}")
    print(
        f"  benchmark BTC $100: retorno {bench_metrics['total_return'] * 100:+.2f}% · "
        f"Sharpe {bench_metrics['sharpe'] if bench_metrics['sharpe'] is None else round(bench_metrics['sharpe'], 2)} · "
        f"max DD {bench_metrics['max_drawdown'] * 100:.2f}%"
    )
    print(f"  exceso retorno {payload['benchmark']['excess_return'] * 100:+.2f}% · exceso Sharpe {payload['benchmark']['excess_sharpe']:+.2f}")
    print(f"  sugerido: {payload['suggested_verdict']} · veredicto: {verdict}")
    if args.record:
        print(f"  trial registrado: {payload['trial_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
