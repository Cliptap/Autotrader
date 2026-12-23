from __future__ import annotations

import pytest

from research.engine import Bar, Config, HistoryView, align_bars, run_backtest, scramble_after
from research.strategies.mop import Mop, MopParams


def make(closes: list[float], symbol: str = "SPY") -> dict[str, list[Bar]]:
    bars = [
        Bar(
            timestamp=index * 86_400_000,
            open=close,
            high=close,
            low=close,
            close=close,
            volume=1.0,
            available_at=index * 86_400_000 + 86_399_999,
        )
        for index, close in enumerate(closes)
    ]
    return {symbol: bars}


def view(series: dict[str, list[Bar]], idx: int | None = None) -> HistoryView:
    timeline, aligned = align_bars(series)
    return HistoryView(aligned, len(timeline) - 1 if idx is None else idx)


def params(**overrides) -> MopParams:
    base = MopParams(lookbacks=(3, 6, 9), vol_window=5, vol_target=10.0, periods_per_year=365.0, max_weight=1.0)
    return MopParams(**{**base.__dict__, **overrides})


def series_for(signal: float, length: int = 12) -> list[float]:
    """Closes whose past returns over 3/6/9 bars all have the given sign.

    The small (i % 4) oscillation keeps returns non-constant so volatility > 0.
    """
    base = 100.0 if signal > 0 else 200.0
    step = 1.0 if signal > 0 else -1.0
    return [base + step * index + (index % 4) * 0.5 for index in range(length)]


def test_uptrend_gives_positive_weight():
    closes = series_for(1.0)
    strategy = Mop(["SPY"], params(max_weight=0.5))
    weights = strategy(view(make(closes)))
    assert 0 < weights["SPY"] <= 0.5


def test_downtrend_gives_negative_weight():
    closes = series_for(-1.0)
    strategy = Mop(["SPY"], params(max_weight=0.5))
    weights = strategy(view(make(closes)))
    assert -0.5 <= weights["SPY"] < 0


def test_mixed_signs_give_fractional_signal():
    # last close (index 11) = 95; index 8 (L=3) = 90 -> +; index 5 (L=6) = 100 -> -;
    # index 2 (L=9) = 90 -> +. Average sign = +1/3.
    closes = [90.0, 90.0, 90.0, 90.0, 90.0, 100.0, 90.0, 90.0, 90.0, 90.0, 95.0, 95.0]
    series = make(closes)
    strategy = Mop(["SPY"], params(lookbacks=(3, 6, 9), vol_window=5, vol_target=10.0, max_weight=1.0))
    weights = strategy(view(series))
    vol = strategy._volatility(series["SPY"])
    assert vol is not None and vol > 0
    assert weights["SPY"] == pytest.approx((1.0 / 3.0) * min(10.0 / vol, 1.0))


def test_warmup_is_empty():
    closes = [100.0 + index for index in range(9)]  # max lookback 9 -> needs 10 bars
    strategy = Mop(["SPY"], params(lookbacks=(3, 6, 9)))
    assert strategy(view(make(closes))) == {}


def test_unknown_symbol_is_ignored():
    strategy = Mop(["NOPE"], params())
    assert strategy(view(make(series_for(1.0)))) == {}


def test_mop_runs_monthly_in_engine_and_is_deterministic():
    from datetime import datetime, timedelta, timezone

    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    days = 300
    closes = [100.0 * (1.001 ** index) + (index % 5) * 0.2 for index in range(days)]
    bars = [
        Bar(
            timestamp=int((start + timedelta(days=index)).timestamp() * 1000),
            open=close,
            high=close,
            low=close,
            close=close,
            volume=1.0,
            available_at=int((start + timedelta(days=index)).timestamp() * 1000) + 86_399_999,
        )
        for index, close in enumerate(closes)
    ]
    series = {"SPY": bars}
    strategy = Mop(["SPY"], params(lookbacks=(3, 6, 9), vol_window=5, vol_target=0.10, max_weight=0.5))
    config = Config(fee_rate=0.001, slippage=0.0005, allow_short=True, rebalance_every="month")
    first = run_backtest(series, strategy, config)
    second = run_backtest(series, strategy, config)
    assert first.equity == second.equity
    assert first.trades, "should open at least one position"
    # Monthly cadence: trades happen only on the first bar of a month (<= ~10 months).
    assert len(first.trades) < 40


def test_mop_does_not_look_ahead():
    closes = [100.0 + (index % 9) * 2 for index in range(80)]
    series = make(closes)
    strategy = Mop(["SPY"], params(lookbacks=(3, 6, 9), vol_window=5, vol_target=0.10, max_weight=0.5))
    config = Config(fee_rate=0.0, slippage=0.0, allow_short=True, rebalance_every="month")
    original = run_backtest(series, strategy, config)
    cut = 50
    scrambled = run_backtest(scramble_after(series, series["SPY"][cut].timestamp), strategy, config)
    assert original.weights[: cut + 1] == scrambled.weights[: cut + 1]
