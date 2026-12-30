from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from research.engine import Bar, HistoryView
from research.funding_timing import FundingTiming, FundingTimingParams

START = datetime(2024, 1, 1, tzinfo=UTC)
DAY_MS = 86_400_000


def make_bars(days: int = 45) -> list[Bar]:
    bars = []
    for index in range(days):
        ts = int((START + timedelta(days=index)).timestamp() * 1000)
        close = 100.0 + (index % 5) * 0.7
        bars.append(
            Bar(
                timestamp=ts,
                open=close - 0.2,
                high=close + 0.4,
                low=close - 0.4,
                close=close,
                volume=1000.0,
                available_at=ts + DAY_MS - 1,
            )
        )
    return bars


def test_funding_timing_long_when_three_day_mean_non_positive():
    bars = make_bars()
    days = {
        date(2024, 1, 1) + timedelta(days=index): -0.0001 for index in range(len(bars))
    }
    strategy = FundingTiming(["AAA"], {"AAA": days}, FundingTimingParams())
    weights = strategy(HistoryView({"AAA": bars}, len(bars) - 1))
    assert "AAA" in weights
    assert 0 < weights["AAA"] <= 0.5

    days[date(2024, 2, 14)] = 0.0005  # pushes 3-day mean positive for the last bar
    strategy_positive = FundingTiming(["AAA"], {"AAA": days}, FundingTimingParams())
    assert strategy_positive(HistoryView({"AAA": bars}, len(bars) - 1)) == {}


def test_funding_timing_requires_full_window_and_ignores_future():
    bars = make_bars()
    last_day = date(2024, 1, 1) + timedelta(days=len(bars) - 1)
    days = {last_day - timedelta(days=offset): -0.0002 for offset in range(3)}
    strategy = FundingTiming(["AAA"], {"AAA": days}, FundingTimingParams())
    before = strategy(HistoryView({"AAA": bars}, len(bars) - 1))
    assert "AAA" in before

    days[last_day + timedelta(days=1)] = 0.01
    future = FundingTiming(["AAA"], {"AAA": days}, FundingTimingParams())
    assert future(HistoryView({"AAA": bars}, len(bars) - 1)) == before

    missing = FundingTiming(
        ["AAA"], {"AAA": {last_day: -0.0002}}, FundingTimingParams()
    )
    assert missing(HistoryView({"AAA": bars}, len(bars) - 1)) == {}
