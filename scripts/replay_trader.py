#!/usr/bin/env python3
"""Replay the autonomous executor (trader.run_cycle) over historical bars.

Walks the historical store one bar at a time. Each cycle sees only the bars up
to the current close, exactly like the live runner. This validates the
operational path (stops, targets, journal, breakers, idempotent rebalancing)
in minutes instead of waiting weeks; it does not replace the forward paper test
for live execution quality.

Usage:
    python scripts/replay_trader.py --interval 1d
"""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from research.data import load_klines  # noqa: E402
from research.engine import Config, align_bars, run_backtest  # noqa: E402
from research.metrics import performance  # noqa: E402
from trader import PaperVenue, Paths, TraderConfig, build_strategy, run_cycle  # noqa: E402

PERIODS = {"1h": 8760.0, "1d": 365.0}


def load_series(data_dir: Path, symbols: list[str], interval: str) -> dict[str, list]:
    series = {}
    for symbol in symbols:
        base = symbol.replace("/", "").upper()
        series[symbol] = load_klines(data_dir / "klines" / "spot" / base / f"{interval}.csv")
    return series


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Replay del executor autónomo sobre el histórico.")
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--state", default=str(ROOT / "state" / "replay"))
    parser.add_argument("--symbols", default="BTC/USDT,ETH/USDT,SOL/USDT,BNB/USDT")
    parser.add_argument("--interval", choices=("1h", "1d"), default="1d")
    parser.add_argument("--lookbacks", default="20,40,80")
    parser.add_argument("--vol-window", type=int, default=30)
    parser.add_argument("--vol-target", type=float, default=0.10)
    parser.add_argument("--max-weight", type=float, default=0.5)
    parser.add_argument("--stop-pct", type=float, default=8.0)
    parser.add_argument("--target-r", type=float, default=2.0)
    parser.add_argument("--rebalance", type=float, default=0.01)
    parser.add_argument("--fee", type=float, default=0.001)
    parser.add_argument("--slippage", type=float, default=0.0005)
    parser.add_argument("--equity", type=float, default=10_000.0)
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    symbols = [item.strip().upper() for item in args.symbols.split(",") if item.strip()]
    config = TraderConfig(
        symbols=symbols,
        interval=args.interval,
        lookbacks=tuple(int(item) for item in args.lookbacks.split(",")),
        vol_window=args.vol_window,
        vol_target=args.vol_target,
        max_weight=args.max_weight,
        fee_rate=args.fee,
        slippage=args.slippage,
        stop_pct=args.stop_pct,
        target_r=args.target_r,
        rebalance_threshold=args.rebalance,
        initial_equity=args.equity,
    )

    series = load_series(Path(args.data), symbols, args.interval)
    timeline, aligned = align_bars(series)
    state_dir = Path(args.state)
    if state_dir.exists():
        shutil.rmtree(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    paths = Paths(
        state_dir=state_dir,
        journal=state_dir / "trades.csv",
        halt=state_dir / "HALT",
        log=state_dir / "trader_log.jsonl",
    )
    venue = PaperVenue(state_dir / "paper.json", initial_equity=config.initial_equity, fee_rate=config.fee_rate, slippage=config.slippage)
    strategy = build_strategy(config)

    warmup = max(config.lookbacks)
    equity_curve: list[float] = []
    blocked_days = 0
    for idx in range(warmup, len(timeline)):
        now = datetime.fromtimestamp(timeline[idx] / 1000, tz=timezone.utc)

        def feed(symbols_, interval_, idx=idx):
            return {symbol: aligned[symbol][: idx + 1] for symbol in aligned}

        outcome = run_cycle(venue, feed, config, paths, strategy=strategy, now=now)
        prices = {symbol: aligned[symbol][idx].close for symbol in aligned}
        equity_curve.append(venue.equity(prices))
        if outcome["blocked"]:
            blocked_days += 1

    periods = PERIODS[args.interval]
    replay_perf = performance(equity_curve, periods)
    journal_rows = 0
    if paths.journal.is_file():
        journal_rows = max(0, len(paths.journal.read_text(encoding="utf-8").strip().splitlines()) - 1)

    research_config = Config(
        initial_cash=args.equity,
        fee_rate=args.fee,
        slippage=args.slippage,
        rebalance_threshold=args.rebalance,
    )
    backtest = run_backtest(series, strategy, research_config)
    backtest_perf = performance(backtest.equity, periods)

    print(f"Replay executor · {', '.join(symbols)} · {args.interval} · {len(timeline) - warmup} barras")
    print(f"  retorno total      {replay_perf['total_return'] * 100:+.2f}%")
    print(f"  Sharpe             {replay_perf['sharpe'] if replay_perf['sharpe'] is None else round(replay_perf['sharpe'], 2)}")
    print(f"  max drawdown       {replay_perf['max_drawdown'] * 100:.2f}%")
    print(f"  journal (cerradas) {journal_rows}")
    print(f"  días bloqueados    {blocked_days}")
    print(f"  equity final       ${equity_curve[-1]:,.2f}")
    print("  --- motor de research (misma señal, apertura siguiente, sin stops) ---")
    print(f"  retorno total      {backtest_perf['total_return'] * 100:+.2f}%")
    print(f"  Sharpe             {backtest_perf['sharpe'] if backtest_perf['sharpe'] is None else round(backtest_perf['sharpe'], 2)}")
    print(f"  max drawdown       {backtest_perf['max_drawdown'] * 100:.2f}%")
    print(f"  trades             {len(backtest.trades)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
