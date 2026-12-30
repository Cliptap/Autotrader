from __future__ import annotations

from datetime import UTC, datetime, timedelta

from research.engine import Bar, HistoryView
from research.strategies.lowvol import LowVolParams
from research.strategies.lowvol_macro import LowVolMacro


def make_bars(daily_returns: list[float], start: datetime | None = None) -> list[Bar]:
    start = start or datetime(2024, 1, 1, tzinfo=UTC)
    bars = []
    price = 100.0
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


def test_lowvol_macro_gates_by_regime():
    calm = [0.001 if i % 2 == 0 else -0.001 for i in range(60)]
    wild = [0.05 if i % 2 == 0 else -0.05 for i in range(60)]
    aligned = {"CALM": make_bars(calm), "WILD": make_bars(wild)}
    day = datetime(2024, 1, 1, tzinfo=UTC).date()
    spy_on = {day + timedelta(days=i): True for i in range(60)}
    uup_off = {day + timedelta(days=i): False for i in range(60)}
    params = LowVolParams(top_k=1, vol_window=10)
    weights = LowVolMacro(["CALM", "WILD"], spy_on, uup_off, params)(HistoryView(aligned, 59))
    assert "CALM" in weights and "WILD" not in weights

    uup_on = {day + timedelta(days=i): True for i in range(60)}
    assert LowVolMacro(["CALM", "WILD"], spy_on, uup_on, params)(HistoryView(aligned, 59)) == {}
