from __future__ import annotations

import pytest

from research.engine import Bar, Config, HistoryView, align_bars, run_backtest, scramble_after
from research.strategies.mean_reversion import MeanReversion, MeanReversionParams


def make_series(closes: list[float], symbol: str = "AAA") -> dict[str, list[Bar]]:
    bars = [
        Bar(
            timestamp=index * 3_600_000,
            open=close,
            high=close,
            low=close,
            close=close,
            volume=1.0,
            available_at=index * 3_600_000 + 3_599_999,
        )
        for index, close in enumerate(closes)
    ]
    return {symbol: bars}


def views(series: dict[str, list[Bar]]):
    timeline, aligned = align_bars(series)
    return [HistoryView(aligned, idx) for idx in range(len(timeline))]


def params(**overrides) -> MeanReversionParams:
    base = MeanReversionParams(
        window=5, entry_z=2.0, exit_z=0.0, stop_pct=0.02, target_pct=0.02, max_hold_bars=48, max_weight=0.5
    )
    return MeanReversionParams(**{**base.__dict__, **overrides})


def test_warmup_returns_empty():
    series = make_series([100.0] * 4)
    strategy = MeanReversion(["AAA"], params(window=5))
    assert strategy(views(series)[-1]) == {}


def test_entry_after_oversold_and_exit_on_mean_reversion():
    closes = [100.0, 100.0, 100.0, 100.0, 100.0, 90.0, 90.0, 90.0, 95.0, 100.0]
    series = make_series(closes)
    strategy = MeanReversion(["AAA"], params(window=5, entry_z=2.0))
    history = views(series)
    # idx4: window all 100 -> std 0 -> no signal
    assert strategy(history[4]) == {}
    # idx5: [100,100,100,100,90] mean 98 sd 4 -> z=-2 -> entry signal
    assert strategy(history[5]) == {"AAA": 0.5}
    # idx6: pending entry settles at open 90; z still -2 -> hold
    assert strategy(history[6]) == {"AAA": 0.5}
    assert strategy.positions["AAA"]["entry_price"] == 90.0
    # idx7: still below mean -> hold
    assert strategy(history[7]) == {"AAA": 0.5}
    # idx8: [100,100,90,90,90] mean 94 sd 4.47; close 95 -> z>0 -> exit
    assert strategy(history[8]) == {}
    assert "AAA" in strategy.pending_exit
    # idx9: exit settled, no new signal
    assert strategy(history[9]) == {}
    assert strategy.positions == {}


def test_stop_loss_exit_triggers_before_mean_reversion():
    closes = [100.0, 100.0, 100.0, 100.0, 100.0, 90.0, 90.0, 87.0, 90.0, 100.0]
    series = make_series(closes)
    strategy = MeanReversion(["AAA"], params(window=5, entry_z=2.0, stop_pct=0.02))
    history = views(series)
    assert strategy(history[5]) == {"AAA": 0.5}
    assert strategy(history[6]) == {"AAA": 0.5}  # entry price 90
    assert strategy(history[7]) == {}  # close 87 <= 88.2 stop
    assert "AAA" in strategy.pending_exit


def test_target_exit_and_max_hold():
    closes = [100.0, 100.0, 100.0, 100.0, 100.0, 90.0, 90.0, 92.0]
    series = make_series(closes)
    strategy = MeanReversion(["AAA"], params(window=5, entry_z=2.0, target_pct=0.02))
    history = views(series)
    assert strategy(history[5]) == {"AAA": 0.5}
    assert strategy(history[6]) == {"AAA": 0.5}
    assert strategy(history[7]) == {}  # +2.22% target hit
    assert "AAA" in strategy.pending_exit

    series = make_series([100.0] * 5 + [90.0] * 10)
    strategy = MeanReversion(["AAA"], params(window=5, entry_z=2.0, max_hold_bars=2, target_pct=None, stop_pct=1.0))
    history = views(series)
    assert strategy(history[5]) == {"AAA": 0.5}
    assert strategy(history[6]) == {"AAA": 0.5}  # entry at idx6, held 0
    assert strategy(history[7]) == {"AAA": 0.5}  # held 1
    assert strategy(history[8]) == {}  # held 2 -> exit


def test_strategy_runs_deterministically_in_engine_and_ignores_unknown_symbols():
    closes = [100.0, 100.0, 100.0, 100.0, 100.0, 85.0, 85.0, 100.0, 100.0, 100.0, 100.0, 100.0] * 6
    series = make_series(closes)
    strategy = MeanReversion(["AAA", "NOPE"], params(window=5))
    config = Config(fee_rate=0.0005, slippage=0.0002, max_weight=0.5, rebalance_threshold=0.001)
    first = run_backtest(series, strategy, config)
    second = run_backtest(series, MeanReversion(["AAA", "NOPE"], params(window=5)), config)
    assert first.equity == second.equity
    assert first.trades


def test_mean_reversion_does_not_look_ahead():
    closes = [100.0 + 5.0 * ((-1) ** index) + 0.1 * index for index in range(200)]
    series = make_series(closes)
    strategy = MeanReversion(["AAA"], params(window=10, entry_z=1.2, target_pct=0.05))
    config = Config(fee_rate=0.0, slippage=0.0, max_weight=0.5, rebalance_threshold=0.001)
    original = run_backtest(series, strategy, config)
    cut_index = 140
    scrambled = run_backtest(
        scramble_after(series, series["AAA"][cut_index].timestamp),
        MeanReversion(["AAA"], params(window=10, entry_z=1.2, target_pct=0.05)),
        config,
    )
    assert original.weights[: cut_index + 1] == scrambled.weights[: cut_index + 1]
