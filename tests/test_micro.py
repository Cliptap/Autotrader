from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from research.engine import Bar
from research.micro import MicroConfig, simulate_micro

START = datetime(2024, 1, 1, tzinfo=timezone.utc)
DAY_MS = 86_400_000


def make_bars(opens_closes: list[tuple[float, float]]) -> list[Bar]:
    bars = []
    for index, (open_price, close_price) in enumerate(opens_closes):
        ts = int((START + timedelta(days=index)).timestamp() * 1000)
        bars.append(
            Bar(
                timestamp=ts,
                open=open_price,
                high=max(open_price, close_price),
                low=min(open_price, close_price),
                close=close_price,
                volume=1.0,
                available_at=ts + DAY_MS - 1,
            )
        )
    return bars


class StaticStrategy:
    def __init__(self, weights_by_idx: dict[int, dict[str, float]]):
        self.weights_by_idx = weights_by_idx

    def __call__(self, history):
        return self.weights_by_idx.get(history.idx, {})


def test_below_min_notional_does_not_trade():
    # Weight 3% of $100 = $3 < $5 min notional -> no order.
    series = {"AAA": make_bars([(100.0, 100.0)] * 5)}
    strategy = StaticStrategy({i: {"AAA": 0.03} for i in range(5)})
    result = simulate_micro(series, strategy, MicroConfig(initial_cash=100.0))
    assert result["trades_count"] == 0
    assert result["final_equity"] == pytest.approx(100.0)


def test_buys_capped_at_ten_dollars_and_respects_costs():
    # Signal 50% would be $50, capped at $10; executes at next open (bar 1).
    series = {"AAA": make_bars([(100.0, 100.0), (100.0, 100.0), (100.0, 100.0), (100.0, 100.0)])}
    strategy = StaticStrategy({i: {"AAA": 0.5} for i in range(4)})
    result = simulate_micro(series, strategy, MicroConfig(initial_cash=100.0))
    buys = [trade for trade in result["trades"] if trade["side"] == "buy"]
    assert len(buys) == 1
    assert buys[0]["timestamp"] == series["AAA"][1].timestamp
    assert buys[0]["value"] == pytest.approx(10.0, rel=1e-6)
    assert result["final_equity"] < 100.0  # fee + slippage


def test_stop_triggers_next_open_and_blocks_same_open_reentry():
    # Buy at bar1 open 100; bar2 closes 90 (-10% <= -8% stop) -> sell at bar3 open 90.
    opens_closes = [
        (100.0, 100.0),
        (100.0, 100.0),
        (100.0, 90.0),
        (90.0, 90.0),
        (90.0, 90.0),
    ]
    series = {"AAA": make_bars(opens_closes)}
    strategy = StaticStrategy({i: {"AAA": 0.5} for i in range(5)})
    result = simulate_micro(series, strategy, MicroConfig(initial_cash=100.0))
    sells = [trade for trade in result["trades"] if trade["side"] == "sell"]
    assert len(sells) >= 1
    assert sells[0]["timestamp"] == series["AAA"][3].timestamp
    assert sells[0]["reason"] == "stop/target"
    # No buy on the forced-exit bar itself; any re-entry only happens later.
    same_bar_buys = [
        trade
        for trade in result["trades"]
        if trade["side"] == "buy" and trade["timestamp"] == series["AAA"][3].timestamp
    ]
    assert same_bar_buys == []


def test_target_triggers_next_open():
    opens_closes = [
        (100.0, 100.0),
        (100.0, 100.0),
        (100.0, 120.0),  # +20% >= +16% target
        (120.0, 120.0),
    ]
    series = {"AAA": make_bars(opens_closes)}
    strategy = StaticStrategy({i: {"AAA": 0.5} for i in range(4)})
    result = simulate_micro(series, strategy, MicroConfig(initial_cash=100.0))
    sells = [trade for trade in result["trades"] if trade["side"] == "sell"]
    assert sells and sells[0]["reason"] == "stop/target"
    assert sells[0]["timestamp"] == series["AAA"][3].timestamp


def test_signal_zero_exits_full_position_even_below_min_notional():
    opens_closes = [
        (100.0, 100.0),
        (100.0, 100.0),
        (100.0, 50.0),  # value of $10 position falls to ~$5; stop may also fire
        (50.0, 50.0),
    ]
    series = {"AAA": make_bars(opens_closes)}
    strategy = StaticStrategy({1: {"AAA": 0.5}, 2: {}, 3: {}})
    result = simulate_micro(series, strategy, MicroConfig(initial_cash=100.0))
    sells = [trade for trade in result["trades"] if trade["side"] == "sell"]
    assert sells, "position should be fully exited"
    assert sum(trade["qty"] for trade in sells) == pytest.approx(
        next(t["qty"] for t in result["trades"] if t["side"] == "buy")
    )
