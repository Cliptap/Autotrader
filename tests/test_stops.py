from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from research.engine import Bar, Config, buy_and_hold, run_backtest
from research.stops import StopConfig, atr_series, simulate_with_stop

START = datetime(2024, 1, 1, tzinfo=UTC)
DAY_MS = 86_400_000


def bars(rows: list[tuple[float, float, float, float]]) -> list[Bar]:
    out = []
    for index, (open_, high, low, close) in enumerate(rows):
        ts = int((START + timedelta(days=index)).timestamp() * 1000)
        out.append(
            Bar(
                timestamp=ts,
                open=open_,
                high=high,
                low=low,
                close=close,
                volume=1.0,
                available_at=ts + DAY_MS - 1,
            )
        )
    return out


def make_series(prices: list[tuple[float, float, float, float]]) -> dict[str, list[Bar]]:
    return {"AAA": bars(prices)}


class StaticStrategy:
    def __init__(self, weights: dict[int, float]):
        self.weights = weights

    def __call__(self, history):
        weight = self.weights.get(history.idx, 0.0)
        return {"AAA": weight} if weight else {}


def test_no_stop_matches_engine_exactly():
    series = make_series(
        [
            (100.0, 101.0, 99.0, 100.0),
            (100.0, 102.0, 99.0, 101.0),
            (101.0, 103.0, 100.0, 102.0),
            (102.0, 104.0, 100.0, 101.0),
        ]
    )
    config = Config(fee_rate=0.001, slippage=0.0005, rebalance_threshold=0.02)
    engine = run_backtest(series, buy_and_hold("AAA"), config)
    custom = simulate_with_stop(series, buy_and_hold("AAA"), config, StopConfig(mode="none"))
    assert custom["equity"] == pytest.approx(engine.equity)
    assert len(custom["trades"]) == len(engine.trades)


def test_fixed_stop_exits_next_open_and_blocks_until_signal_resets():
    series = make_series(
        [
            (100.0, 101.0, 99.0, 100.0),
            (100.0, 100.0, 89.0, 90.0),  # entry at open 100, close 90 <= 92 stop
            (90.0, 91.0, 89.0, 90.0),    # sell at open 90; signal resets at close
            (90.0, 92.0, 90.0, 91.0),    # new signal at close
            (91.0, 93.0, 91.0, 92.0),    # re-entry at open 91
        ]
    )
    strategy = StaticStrategy({0: 1.0, 1: 1.0, 2: 0.0, 3: 1.0, 4: 1.0})
    result = simulate_with_stop(
        series, strategy, Config(fee_rate=0.0, slippage=0.0, rebalance_threshold=0.02, max_weight=1.0),
        StopConfig(mode="fixed", stop_pct=0.08),
    )
    assert len(result["stop_events"]) == 1
    sides = [(trade.timestamp, trade.side) for trade in result["trades"]]
    assert sides[0][1] == "buy"
    assert sides[1] == (series["AAA"][2].timestamp, "sell")
    assert any(side == "buy" and ts == series["AAA"][4].timestamp for ts, side in sides)


def test_trailing_stop_uses_peak_close():
    series = make_series(
        [
            (100.0, 101.0, 99.0, 100.0),
            (100.0, 102.0, 100.0, 101.0),  # buy at open 100
            (101.0, 121.0, 101.0, 120.0),  # new peak close 120 -> stop 110.4
            (118.0, 119.0, 109.0, 110.0),  # close 110 <= 110.4 -> stop
            (110.0, 111.0, 109.0, 110.0),
        ]
    )
    result = simulate_with_stop(
        series, StaticStrategy({i: 1.0 for i in range(5)}),
        Config(fee_rate=0.0, slippage=0.0, rebalance_threshold=0.02, max_weight=1.0),
        StopConfig(mode="trailing", stop_pct=0.08),
    )
    assert [event["timestamp"] for event in result["stop_events"]] == [series["AAA"][3].timestamp]


def test_atr_chandelier_stop_and_atr_series():
    # Constant TR=10 -> ATR14=10; peak high 105, stop 105-3*10=75.
    rows = [(100.0, 105.0, 95.0, 100.0) for _ in range(15)]
    rows.append((100.0, 102.0, 70.0, 70.0))  # close 70 <= 75 stop
    rows.append((70.0, 72.0, 69.0, 71.0))
    series = make_series(rows)
    assert atr_series(series["AAA"], 14)[13] == pytest.approx(10.0)
    result = simulate_with_stop(
        series, StaticStrategy({i: 1.0 for i in range(len(rows))}),
        Config(fee_rate=0.0, slippage=0.0, rebalance_threshold=0.02, max_weight=1.0),
        StopConfig(mode="atr", atr_window=14, atr_multiplier=3.0),
    )
    assert len(result["stop_events"]) == 1
    assert result["stop_events"][0]["timestamp"] == series["AAA"][15].timestamp
