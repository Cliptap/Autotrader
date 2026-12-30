from __future__ import annotations

from datetime import UTC, datetime, timedelta

from research.engine import Bar, HistoryView
from research.strategies.pairs import PairsParams, PairsReversion


def make_pair_bars(closes_a: list[float], closes_b: list[float]) -> tuple[list[Bar], list[Bar]]:
    start = datetime(2024, 1, 1, tzinfo=UTC)
    bars_a = []
    bars_b = []
    for index, (ca, cb) in enumerate(zip(closes_a, closes_b)):
        ts = int((start + timedelta(days=index)).timestamp() * 1000)
        for target, close in ((bars_a, ca), (bars_b, cb)):
            target.append(
                Bar(
                    timestamp=ts,
                    open=close,
                    high=close,
                    low=close,
                    close=close,
                    volume=1.0,
                    available_at=ts + 86_400_000 - 1,
                )
            )
    return bars_a, bars_b


def test_pairs_reversion_enters_short_spread_and_exits():
    # B constant; A drifts up then spikes => z > 2 => short A / long B.
    base = [100.0 + i * 0.1 for i in range(16)]
    closes_a = base + [base[-1] * 1.20, base[-1] * 1.20]
    closes_b = [100.0] * len(closes_a)
    bars_a, bars_b = make_pair_bars(closes_a, closes_b)
    strategy = PairsReversion(PairsParams(window=10, vol_window=10, entry_z=2.0, exit_z=0.5, stop_z=10.0))
    weights = strategy(HistoryView({"BTCUSDT": bars_a, "ETHUSDT": bars_b}, 16))
    assert weights["BTCUSDT"] < 0
    assert weights["ETHUSDT"] > 0
    assert abs(weights["BTCUSDT"]) <= 0.5
    # Mean reversion after the spike leaves the rolling window and closes it.
    closes_a = closes_a + [100.5] * 10
    bars_a2, bars_b2 = make_pair_bars(closes_a, [100.0] * len(closes_a))
    assert strategy(HistoryView({"BTCUSDT": bars_a2, "ETHUSDT": bars_b2}, len(closes_a) - 1)) == {}


def test_pairs_reversion_stop_loss():
    base = [100.0 + i * 0.1 for i in range(16)]
    closes_a = base + [base[-1] * 1.5]
    closes_b = [100.0] * len(closes_a)
    bars_a, bars_b = make_pair_bars(closes_a, closes_b)
    strategy = PairsReversion(PairsParams(window=10, vol_window=10, entry_z=2.0, stop_z=2.5))
    assert strategy(HistoryView({"BTCUSDT": bars_a, "ETHUSDT": bars_b}, 16)) == {}
