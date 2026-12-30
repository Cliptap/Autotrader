from __future__ import annotations

from datetime import UTC, datetime, timedelta

from research.engine import Bar, HistoryView
from research.macro_regime import (
    MacroRegimeParams,
    MacroRegimePortfolioStrategy,
    MacroRegimeStrategy,
    load_trend_by_day,
)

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


def test_load_trend_by_day_uses_trailing_sma(tmp_path):
    path = tmp_path / "1d.csv"
    lines = ["timestamp,available_at,open,high,low,close,volume"]
    closes = [10.0, 11.0, 12.0, 13.0, 9.0]
    for index, close in enumerate(closes):
        ts = int((START + timedelta(days=index)).timestamp() * 1000)
        lines.append(f"{ts},{ts + DAY_MS - 1},{close},{close},{close},{close},1")
    path.write_text("\n".join(lines), encoding="utf-8")
    trend = load_trend_by_day(path, window=3)
    day = START.date()
    # SMA3 at day2 = 11, close 12 > 11 -> True; day3 SMA=12, close 13 > 12 -> True;
    # day4 SMA=11.33, close 9 -> False.
    assert trend[day + timedelta(days=2)] is True
    assert trend[day + timedelta(days=3)] is True
    assert trend[day + timedelta(days=4)] is False


def test_macro_regime_requires_spy_above_and_uup_below():
    bars = make_bars()
    day = START.date()
    spy_on = {day + timedelta(days=i): True for i in range(len(bars))}
    uup_off = {day + timedelta(days=i): False for i in range(len(bars))}
    strategy = MacroRegimeStrategy(["AAA"], spy_on, uup_off, MacroRegimeParams())
    weights = strategy(HistoryView({"AAA": bars}, 40))
    assert "AAA" in weights
    assert 0 < weights["AAA"] <= 0.5

    uup_on = {day + timedelta(days=i): True for i in range(len(bars))}
    assert MacroRegimeStrategy(["AAA"], spy_on, uup_on, MacroRegimeParams())(
        HistoryView({"AAA": bars}, 40)
    ) == {}

    spy_off = {day + timedelta(days=i): False for i in range(len(bars))}
    assert MacroRegimeStrategy(["AAA"], spy_off, uup_off, MacroRegimeParams())(
        HistoryView({"AAA": bars}, 40)
    ) == {}


def test_macro_regime_ignores_future_macro_and_missing_data():
    bars = make_bars()
    day = START.date()
    current_day = day + timedelta(days=40)
    spy_on = {day + timedelta(days=i): True for i in range(len(bars))}
    uup_off = {day + timedelta(days=i): False for i in range(len(bars))}
    baseline = MacroRegimeStrategy(["AAA"], spy_on, uup_off, MacroRegimeParams())(
        HistoryView({"AAA": bars}, 40)
    )
    uup_off[current_day + timedelta(days=1)] = True
    future = MacroRegimeStrategy(["AAA"], spy_on, uup_off, MacroRegimeParams())(
        HistoryView({"AAA": bars}, 40)
    )
    assert future == baseline

    empty = MacroRegimeStrategy(["AAA"], {}, {}, MacroRegimeParams())(
        HistoryView({"AAA": bars}, 40)
    )
    assert empty == {}


def test_macro_regime_portfolio_strategy_caps_total_weight():
    bars = make_bars()
    day = START.date()
    spy_on = {day + timedelta(days=i): True for i in range(len(bars))}
    uup_off = {day + timedelta(days=i): False for i in range(len(bars))}
    strategy = MacroRegimePortfolioStrategy(
        ["AAA", "BBB"], spy_on, uup_off, MacroRegimeParams()
    )
    weights = strategy(HistoryView({"AAA": bars, "BBB": bars}, 40))
    assert set(weights) == {"AAA", "BBB"}
    assert all(0 < value <= 0.5 for value in weights.values())
    assert sum(weights.values()) <= 1.0 + 1e-12

    uup_on = {day + timedelta(days=i): True for i in range(len(bars))}
    assert MacroRegimePortfolioStrategy(
        ["AAA", "BBB"], spy_on, uup_on, MacroRegimeParams()
    )(HistoryView({"AAA": bars, "BBB": bars}, 40)) == {}
