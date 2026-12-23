from __future__ import annotations

import pytest

from research.engine import (
    Bar,
    Config,
    History,
    align_bars,
    buy_and_hold,
    normalize_target,
    run_backtest,
    scramble_after,
)


def make_bars(closes: list[float], start: int = 0) -> list[Bar]:
    return [
        Bar(
            timestamp=(start + index) * 3_600_000,
            open=close,
            high=close * 1.01,
            low=close * 0.99,
            close=close,
            volume=1.0,
            available_at=(start + index) * 3_600_000 + 3_599_999,
        )
        for index, close in enumerate(closes)
    ]


# ─── engine accounting ────────────────────────────────
def test_buy_and_hold_matches_price_change_without_costs():
    series = {"BTCUSDT": make_bars([100.0, 110.0, 120.0])}
    config = Config(initial_cash=10_000.0, fee_rate=0.0, slippage=0.0)
    result = run_backtest(series, buy_and_hold("BTCUSDT"), config)
    assert result.equity[-1] == pytest.approx(10_000.0 * 120.0 / 110.0)
    assert len(result.trades) == 1
    assert result.trades[0].side == "buy"


def test_fees_and_slippage_reduce_equity():
    series = {"BTCUSDT": make_bars([100.0, 110.0, 120.0])}
    free = run_backtest(series, buy_and_hold("BTCUSDT"), Config(fee_rate=0.0, slippage=0.0))
    costly = run_backtest(series, buy_and_hold("BTCUSDT"), Config(fee_rate=0.001, slippage=0.001))
    assert costly.equity[-1] < free.equity[-1]
    assert costly.trades[0].fee > 0


def test_target_is_executed_at_next_bar_open():
    series = {"BTCUSDT": make_bars([100.0, 110.0, 120.0])}
    result = run_backtest(series, buy_and_hold("BTCUSDT"), Config(fee_rate=0.0, slippage=0.0))
    assert result.weights[0] == {}
    assert result.weights[1] == {"BTCUSDT": 1.0}
    assert result.trades[0].timestamp == result.timeline[1]


def test_rebalance_sells_before_buys():
    def rotate(history: History) -> dict[str, float]:
        # Hold A for the first two bars, then switch to B.
        return {"A": 1.0} if history.idx < 2 else {"B": 1.0}

    series = {
        "A": make_bars([100.0, 100.0, 100.0, 100.0]),
        "B": make_bars([100.0, 100.0, 100.0, 100.0]),
    }
    result = run_backtest(series, rotate, Config(fee_rate=0.0, slippage=0.0))
    sides = [(trade.symbol, trade.side) for trade in result.trades]
    assert sides[0] == ("A", "buy")
    assert ("A", "sell") in sides and ("B", "buy") in sides
    assert sides.index(("A", "sell")) < sides.index(("B", "buy"))


def test_funding_reduces_equity():
    bars = make_bars([100.0, 100.0, 100.0])
    funding_ts = bars[2].timestamp
    config = Config(fee_rate=0.0, slippage=0.0, funding={"BTCUSDT": {funding_ts: 0.01}})
    result = run_backtest({"BTCUSDT": bars}, buy_and_hold("BTCUSDT"), config)
    # 100 units bought at 100; 1% funding charged on 10,000 at the last close.
    assert result.equity[-1] == pytest.approx(10_000.0 - 100.0)


def test_no_leverage_and_caps():
    config = Config(max_weight=0.6, max_total_weight=0.9)
    weights = normalize_target({"A": 0.8, "B": 0.8, "C": -1.0}, ["A", "B", "C"], config)
    assert weights["A"] == pytest.approx(0.45)
    assert weights["B"] == pytest.approx(0.45)
    assert "C" not in weights
    assert sum(weights.values()) <= 0.9 + 1e-9


def test_monthly_rebalance_decides_at_month_end_and_executes_next_open():
    from datetime import datetime, timezone

    days = [
        datetime(2026, 1, 30, tzinfo=timezone.utc),
        datetime(2026, 1, 31, tzinfo=timezone.utc),
        datetime(2026, 2, 2, tzinfo=timezone.utc),
        datetime(2026, 2, 3, tzinfo=timezone.utc),
        datetime(2026, 3, 2, tzinfo=timezone.utc),
        datetime(2026, 3, 3, tzinfo=timezone.utc),
    ]
    bars = [
        Bar(
            timestamp=int(moment.timestamp() * 1000),
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.0,
            volume=1.0,
            available_at=int(moment.timestamp() * 1000) + 86_399_999,
        )
        for moment in days
    ]
    calls: list[int] = []

    def strategy(history: History) -> dict[str, float]:
        calls.append(history.idx)
        return {"A": 1.0} if len(calls) == 1 else {}

    config = Config(fee_rate=0.0, slippage=0.0, rebalance_every="month")
    result = run_backtest({"A": bars}, strategy, config)
    # Decisions: Jan 31 (idx 1) and Feb 3? Feb 3's next bar is Mar 2 -> decision (idx 3).
    assert calls == [1, 3]
    # Trades only at the first bar of the following month: Feb 2 (idx 2) buy, Mar 2 (idx 4) sell.
    trade_days = [trade.timestamp for trade in result.trades]
    assert trade_days == [bars[2].timestamp, bars[4].timestamp]
    assert result.trades[0].side == "buy"
    assert result.trades[1].side == "sell"


def test_monthly_rebalance_config_validation():
    bars = make_bars([100.0, 100.0])
    with pytest.raises(ValueError):
        run_backtest({"A": bars}, buy_and_hold("A"), Config(rebalance_every="week"))


def test_allow_short_preserves_negative_weights_and_caps_absolute_total():
    config = Config(max_weight=0.6, max_total_weight=0.9, allow_short=True)
    weights = normalize_target({"A": 0.8, "B": -0.8, "C": -1.0}, ["A", "B", "C"], config)
    assert weights["A"] == pytest.approx(0.3)
    assert weights["B"] == pytest.approx(-0.3)
    assert weights["C"] == pytest.approx(-0.3)
    assert sum(abs(weight) for weight in weights.values()) <= 0.9 + 1e-9


def test_short_position_profits_when_price_falls():
    def always_short(history: History) -> dict[str, float]:
        return {"BTCUSDT": -1.0}

    series = {"BTCUSDT": make_bars([100.0, 90.0, 80.0])}
    config = Config(initial_cash=10_000.0, fee_rate=0.0, slippage=0.0, allow_short=True)
    result = run_backtest(series, always_short, config)
    assert any(trade.side == "sell" for trade in result.trades)
    assert result.equity[-1] > 10_000.0


def test_align_bars_keeps_common_timestamps():
    a = make_bars([1.0, 2.0, 3.0])
    b = make_bars([10.0, 20.0], start=1)
    timeline, aligned = align_bars({"A": a, "B": b})
    assert len(timeline) == 2
    assert [bar.close for bar in aligned["A"]] == [2.0, 3.0]


def test_requires_two_bars():
    with pytest.raises(ValueError):
        run_backtest({"BTCUSDT": make_bars([100.0])}, buy_and_hold("BTCUSDT"))


# ─── no lookahead ─────────────────────────────────────
def trend_strategy(history: History) -> dict[str, float]:
    closes = history.closes("BTCUSDT", lookback=3)
    if len(closes) < 3:
        return {}
    return {"BTCUSDT": 1.0} if closes[-1] > closes[0] else {}


def test_walk_forward_folds_do_not_overlap():
    from research.walkforward import walk_forward

    closes = [100.0 + index for index in range(10)]
    series = {"BTCUSDT": make_bars(closes)}

    def factory(train: dict[str, list[Bar]]):
        # The factory only receives training bars.
        assert all(len(bars) == 4 for bars in train.values())
        return buy_and_hold("BTCUSDT")

    outcome = walk_forward(series, factory, train_bars=4, test_bars=3, config=Config(fee_rate=0.0, slippage=0.0))
    folds = outcome["folds"]
    assert len(folds) == 2
    for fold in folds:
        assert fold.train_end == fold.test_start
        assert fold.train_last_ts < fold.test_first_ts
    assert folds[0].test_end == folds[1].test_start
    assert outcome["metrics"]["periods"] == len(outcome["returns"])


def test_walk_forward_requires_enough_bars():
    from research.walkforward import walk_forward

    series = {"BTCUSDT": make_bars([100.0, 101.0, 102.0])}
    with pytest.raises(ValueError):
        walk_forward(series, lambda train: buy_and_hold("BTCUSDT"), train_bars=2, test_bars=2)


def test_scramble_after_does_not_change_past_decisions():
    closes = [100 + (index % 7) * 3 for index in range(30)]
    series = {"BTCUSDT": make_bars([float(value) for value in closes])}
    config = Config(fee_rate=0.0, slippage=0.0)
    original = run_backtest(series, trend_strategy, config)

    cut_index = 15
    cut_timestamp = series["BTCUSDT"][cut_index].timestamp
    scrambled = run_backtest(scramble_after(series, cut_timestamp), trend_strategy, config)

    # Decisions applied up to the cut bar were computed with data up to the cut.
    assert original.weights[: cut_index + 1] == scrambled.weights[: cut_index + 1]
