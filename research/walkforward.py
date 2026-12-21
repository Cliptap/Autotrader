"""Walk-forward evaluation.

Calibrate on a rolling training window, evaluate on the next test window, and
stitch the out-of-sample returns. A strategy factory receives only the training
bars, so parameters cannot peek at the test window.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from research.engine import Bar, Config, Result, Strategy, align_bars, run_backtest
from research.metrics import performance, returns_from_equity

StrategyFactory = Callable[[dict[str, list[Bar]]], Strategy]


@dataclass
class Fold:
    train_start: int
    train_end: int
    test_start: int
    test_end: int
    train_first_ts: int
    train_last_ts: int
    test_first_ts: int
    test_last_ts: int
    result: Result
    metrics: dict


def walk_forward(
    series: dict[str, list[Bar]],
    strategy_factory: StrategyFactory,
    train_bars: int,
    test_bars: int,
    config: Config | None = None,
    periods_per_year: float = 365.0,
) -> dict:
    config = config or Config()
    timeline, aligned = align_bars(series)
    total = len(timeline)
    if train_bars < 2 or test_bars < 2:
        raise ValueError("train_bars y test_bars deben ser >= 2")
    if total < train_bars + test_bars:
        raise ValueError("no hay suficientes barras para un walk-forward")

    folds: list[Fold] = []
    combined_returns: list[float] = []

    for test_start in range(train_bars, total, test_bars):
        test_end = min(test_start + test_bars, total)
        if test_end - test_start < 2:
            break
        train_start = test_start - train_bars
        train_series = {symbol: aligned[symbol][train_start:test_start] for symbol in aligned}
        test_series = {symbol: aligned[symbol][test_start:test_end] for symbol in aligned}

        strategy = strategy_factory(train_series)
        result = run_backtest(test_series, strategy, config)
        returns = returns_from_equity(result.equity)
        combined_returns.extend(returns)
        folds.append(
            Fold(
                train_start=train_start,
                train_end=test_start,
                test_start=test_start,
                test_end=test_end,
                train_first_ts=timeline[train_start],
                train_last_ts=timeline[test_start - 1],
                test_first_ts=timeline[test_start],
                test_last_ts=timeline[test_end - 1],
                result=result,
                metrics=performance(result.equity, periods_per_year),
            )
        )

    equity = [config.initial_cash]
    for value in combined_returns:
        equity.append(equity[-1] * (1 + value))

    return {
        "folds": folds,
        "returns": combined_returns,
        "equity": equity,
        "metrics": performance(equity, periods_per_year),
    }
