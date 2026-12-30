from __future__ import annotations

from datetime import UTC, datetime, timedelta

from research.engine import Bar, HistoryView
from research.strategies.reversal import Reversal, ReversalParams


def make_bars(initial: float, daily_return: float, days: int = 60) -> list[Bar]:
    bars = []
    price = initial
    start = datetime(2024, 1, 1, tzinfo=UTC)
    for index in range(days):
        ts = int((start + timedelta(days=index)).timestamp() * 1000)
        price *= 1.0 + daily_return
        bars.append(
            Bar(
                timestamp=ts,
                open=price,
                high=price,
                low=price,
                close=price,
                volume=1.0,
                available_at=ts + 86_400_000 - 1,
            )
        )
    return bars


def make_view(symbols: list[str], returns: dict[str, float]) -> HistoryView:
    days = 60
    aligned = {}
    for symbol in symbols:
        base = make_bars(100.0, returns[symbol], days)
        if symbol not in aligned:
            aligned[symbol] = base
        else:
            aligned[symbol] = base
    # align timestamps by using the same generated timestamps
    return HistoryView(aligned, days - 1)


def test_reversal_longs_losers_and_shorts_winners():
    symbols = [f"S{i}" for i in range(6)]
    returns = {"S0": -0.02, "S1": -0.01, "S2": 0.0, "S3": 0.005, "S4": 0.01, "S5": 0.02}
    view = make_view(symbols, returns)
    strategy = Reversal(symbols, ReversalParams(lookback=10, top_k=2, vol_window=10))
    weights = strategy(view)
    # losers S0,S1 long; winners S4,S5 short
    assert weights["S0"] > 0 and weights["S1"] > 0
    assert weights["S4"] < 0 and weights["S5"] < 0
    assert sum(weights.values()) == 0 or abs(sum(weights.values())) < 0.2
    assert sum(abs(value) for value in weights.values()) <= 1.0 + 1e-12
    assert all(abs(value) <= 0.5 for value in weights.values())


def test_reversal_requires_enough_symbols():
    symbols = ["A", "B", "C"]
    returns = {"A": -0.01, "B": 0.0, "C": 0.01}
    strategy = Reversal(symbols, ReversalParams(lookback=10, top_k=2, vol_window=10))
    assert strategy(make_view(symbols, returns)) == {}
