from __future__ import annotations

from datetime import UTC, datetime, timedelta

from research.engine import Bar, HistoryView
from research.strategies.lowvol import LowVol, LowVolParams


def make_bars(daily_returns: list[float], start_price: float = 100.0) -> list[Bar]:
    bars = []
    price = start_price
    start = datetime(2024, 1, 1, tzinfo=UTC)
    for index, ret in enumerate(daily_returns):
        price *= 1.0 + ret
        ts = int((start + timedelta(days=index)).timestamp() * 1000)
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


def test_lowvol_selects_least_volatile():
    calm = [0.001 if i % 2 == 0 else -0.001 for i in range(60)]
    medium = [0.01 if i % 2 == 0 else -0.01 for i in range(60)]
    wild = [0.05 if i % 2 == 0 else -0.05 for i in range(60)]
    aligned = {
        "CALM": make_bars(calm),
        "MED": make_bars(medium),
        "WILD": make_bars(wild),
    }
    strategy = LowVol(["CALM", "MED", "WILD"], LowVolParams(top_k=1, vol_window=10))
    weights = strategy(HistoryView(aligned, 59))
    assert set(weights) == {"CALM"}
    assert 0 < weights["CALM"] <= 0.5


def test_lowvol_requires_top_k_symbols():
    calm = [0.001 if i % 2 == 0 else -0.001 for i in range(60)]
    aligned = {"A": make_bars(calm), "B": make_bars(calm)}
    strategy = LowVol(["A", "B"], LowVolParams(top_k=3, vol_window=10))
    assert strategy(HistoryView(aligned, 59)) == {}
