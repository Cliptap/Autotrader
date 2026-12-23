#!/usr/bin/env python3
"""P6.1: evaluate agent consensus (Alpha Bazaar) with the research harness.

Pre-registered hypothesis card:
    research/hypotheses/p6-consensus-alpha-bazaar.md

Usage:
    python scripts/eval_social_consensus.py
    python scripts/eval_social_consensus.py --json
    python scripts/eval_social_consensus.py --record --verdict pending
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from research.data import load_symbols  # noqa: E402
from research.engine import Config, buy_and_hold, run_backtest  # noqa: E402
from research.metrics import (  # noqa: E402
    deflated_sharpe,
    kurtosis,
    performance,
    returns_from_equity,
    sharpe_per_period,
    skewness,
)
from research.strategies.consensus import AgentConsensus, ConsensusParams, events_from_items  # noqa: E402
from research.stocks import sync_stock_history  # noqa: E402
from research.trials import record_trial, trial_stats  # noqa: E402
from social import providers  # noqa: E402


def _date_of_ms(timestamp: int) -> date:
    return datetime.fromtimestamp(timestamp / 1000, tz=timezone.utc).date()


def _summarize(result, periods_per_year: float, stats: dict) -> dict:
    metrics = performance(result.equity, periods_per_year)
    returns = returns_from_equity(result.equity)
    sr = sharpe_per_period(returns) or 0.0
    dsr = deflated_sharpe(
        sr,
        len(returns),
        skewness(returns),
        kurtosis(returns),
        trials=max(stats["n"] + 1, 1),
        trial_sr_variance=stats["sharpe_variance"],
    )
    buys = sum(1 for trade in result.trades if trade.side == "buy")
    sells = sum(1 for trade in result.trades if trade.side == "sell")
    return {
        "metrics": metrics,
        "sharpe_per_period": sr,
        "dsr": dsr,
        "n_obs": len(returns),
        "skew": skewness(returns),
        "kurt": kurtosis(returns),
        "fills": len(result.trades),
        "buys": buys,
        "sells": sells,
    }


def _print_report(payload: dict) -> None:
    strategy = payload["strategy"]
    benchmark = payload["benchmark"]
    metrics = strategy["metrics"]
    bench_metrics = benchmark["metrics"]
    print("P6.1 consenso de agentes — Alpha Bazaar")
    print(f"  período            {payload['period']['start']} → {payload['period']['end']} "
          f"({payload['period']['bars']} barras)")
    print(f"  fuente             {payload['source']}")
    print(f"  símbolos           {len(payload['symbols']['tradeable'])} operables "
          f"({len(payload['symbols']['data_errors'])} con error de datos)")
    print(f"  señales            {payload['signals']['days']} días con señal · "
          f"{payload['signals']['ticker_days']} ticker-días")
    print(f"  fills              {strategy['fills']} ({strategy['buys']} compras, {strategy['sells']} ventas)")
    print(f"  retorno neto       {metrics['total_return'] * 100:+.2f}%  (SPY {bench_metrics['total_return'] * 100:+.2f}%)")
    print(f"  Sharpe anual       {metrics['sharpe'] if metrics['sharpe'] is None else round(metrics['sharpe'], 2)} "
          f" (SPY {bench_metrics['sharpe'] if bench_metrics['sharpe'] is None else round(bench_metrics['sharpe'], 2)})")
    print(f"  max drawdown       {metrics['max_drawdown'] * 100:.2f}%  "
          f"(SPY {bench_metrics['max_drawdown'] * 100:.2f}%)")
    print(f"  DSR                {strategy['dsr']['dsr']:.3f}  (trials registrados: {payload['trials_before']})")
    if payload["symbols"]["data_errors"]:
        print("  errores de datos:")
        for symbol, error in payload["symbols"]["data_errors"].items():
            print(f"    {symbol}: {error}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="P6.1: consenso de agentes con el harness de research.")
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--start", default=None, help="ISO date; default = primera fecha de decisión")
    parser.add_argument("--end", default=None, help="ISO date; default = hoy UTC")
    parser.add_argument("--window-days", type=int, default=5)
    parser.add_argument("--min-agents", type=int, default=2)
    parser.add_argument("--max-positions", type=int, default=5)
    parser.add_argument("--position-weight", type=float, default=0.20)
    parser.add_argument("--fee", type=float, default=0.0005)
    parser.add_argument("--slippage", type=float, default=0.0005)
    parser.add_argument("--cash", type=float, default=10_000.0)
    parser.add_argument("--refresh", action="store_true", help="re-descargar barras de acciones")
    parser.add_argument("--record", action="store_true", help="registrar el trial en research/trials.jsonl")
    parser.add_argument("--verdict", default="pending")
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

    items = providers.fetch_alpha_bazaar(0)
    events = events_from_items(items)
    if not events:
        print("error: Alpha Bazaar no devolvió decisiones accionables", file=sys.stderr)
        return 1
    params = ConsensusParams(
        window_days=args.window_days,
        min_agents=args.min_agents,
        max_positions=args.max_positions,
        position_weight=args.position_weight,
    )
    strategy = AgentConsensus(events, params)

    signal_dates = sorted({event.day for event in events})
    signal_tickers = sorted({ticker for day in signal_dates for ticker in strategy.active_tickers(day)})
    start = date.fromisoformat(args.start) if args.start else min(signal_dates)
    end = date.fromisoformat(args.end) if args.end else datetime.now(timezone.utc).date()

    data_dir = Path(args.data)
    fetch_report = sync_stock_history(
        [*signal_tickers, "SPY"], data_dir, start, end, refresh=args.refresh
    )
    data_errors = {symbol: value for symbol, value in fetch_report.items() if isinstance(value, str)}
    tradeable = [symbol for symbol in signal_tickers if symbol not in data_errors]
    if "SPY" in data_errors:
        print(f"error: sin datos de SPY para el benchmark: {data_errors['SPY']}", file=sys.stderr)
        return 1
    if not tradeable:
        print("error: ningún ticker con señal tiene datos de precio", file=sys.stderr)
        return 1

    loaded = load_symbols(data_dir, [*tradeable, "SPY"], "1d", market="stocks")
    series = {
        symbol: [bar for bar in loaded[symbol] if _date_of_ms(bar.timestamp) >= start]
        for symbol in tradeable
    }
    spy_bars = [bar for bar in loaded["SPY"] if _date_of_ms(bar.timestamp) >= start]

    stats = trial_stats(family="social_consensus")
    periods_per_year = 252.0
    config = Config(
        initial_cash=args.cash,
        fee_rate=args.fee,
        slippage=args.slippage,
        max_weight=params.position_weight,
        max_total_weight=1.0,
        rebalance_threshold=0.001,
    )
    result = run_backtest(series, strategy, config)

    benchmark_config = Config(
        initial_cash=args.cash,
        fee_rate=args.fee,
        slippage=args.slippage,
        max_weight=1.0,
        max_total_weight=1.0,
        rebalance_threshold=0.001,
    )
    benchmark_result = run_backtest({"SPY": spy_bars}, buy_and_hold("SPY"), benchmark_config)

    available = set(series)
    signal_days = 0
    ticker_days = 0
    for timestamp in result.timeline:
        active = strategy.active_tickers(_date_of_ms(timestamp), available)
        if active:
            signal_days += 1
            ticker_days += len(active)

    strategy_summary = _summarize(result, periods_per_year, stats)
    benchmark_summary = _summarize(benchmark_result, periods_per_year, stats)
    payload = {
        "source": "alpha_bazaar",
        "period": {
            "start": _date_of_ms(result.timeline[0]).isoformat(),
            "end": _date_of_ms(result.timeline[-1]).isoformat(),
            "bars": len(result.timeline),
        },
        "params": params.__dict__,
        "costs": {"fee": args.fee, "slippage": args.slippage},
        "symbols": {"tradeable": tradeable, "data_errors": data_errors},
        "signals": {"days": signal_days, "ticker_days": ticker_days},
        "strategy": strategy_summary,
        "benchmark": {"symbol": "SPY", **benchmark_summary},
        "family": "social_consensus",
        "trials_before": stats["n"],
    }

    if args.record:
        entry = record_trial(
            hypothesis=(
                "P6.1: >=2 distinct agents BUY same US ticker within 5 calendar days "
                "(Alpha Bazaar), long-only up to 5 x 20%, net of costs, beats SPY"
            ),
            params={
                "window_days": params.window_days,
                "min_agents": params.min_agents,
                "max_positions": params.max_positions,
                "position_weight": params.position_weight,
                "fee": args.fee,
                "slippage": args.slippage,
            },
            data={
                "source": "alpha_bazaar+yahoo",
                "symbols": tradeable,
                "interval": "1d",
                "bars": len(result.timeline),
                "start": payload["period"]["start"],
                "end": payload["period"]["end"],
            },
            result={
                "sharpe_per_period": strategy_summary["sharpe_per_period"],
                "sharpe_annual": strategy_summary["metrics"].get("sharpe"),
                "max_drawdown": strategy_summary["metrics"].get("max_drawdown"),
                "dsr": strategy_summary["dsr"]["dsr"],
                "n_obs": strategy_summary["n_obs"],
                "skew": strategy_summary["skew"],
                "kurt": strategy_summary["kurt"],
                "total_return": strategy_summary["metrics"].get("total_return"),
                "spy_total_return": benchmark_summary["metrics"].get("total_return"),
                "spy_sharpe_annual": benchmark_summary["metrics"].get("sharpe"),
                "fills": strategy_summary["fills"],
                "sells": strategy_summary["sells"],
            },
            verdict=args.verdict,
            notes=args.notes,
            family="social_consensus",
        )
        payload["trial_id"] = entry["id"]

    if args.json:
        print(json.dumps(payload, indent=2, default=str))
    else:
        _print_report(payload)
        if args.record:
            print(f"  trial registrado    {payload['trial_id']} · veredicto {args.verdict}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
