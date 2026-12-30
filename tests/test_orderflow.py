from __future__ import annotations

from datetime import UTC, datetime, timedelta

from research.engine import Bar, HistoryView, align_bars
from research.orderflow import TakerFlowParams, TakerFlowTrend, load_taker_imbalance

START = datetime(2024, 1, 1, tzinfo=UTC)
DAY_MS = 86_400_000


def make_series(days: int = 45) -> dict[str, list[Bar]]:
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
    return {"AAA": bars}


def flow_map(bars: list[Bar], value: float) -> dict[int, float]:
    return {bar.timestamp: value for bar in bars}


def test_load_taker_imbalance_formula(tmp_path):
    path = tmp_path / "1d.csv"
    path.write_text(
        "timestamp,available_at,open,high,low,close,volume,taker_buy_base\n"
        "1000,1999,10,11,9,10,100,75\n"
        "2000,2999,10,11,9,10,100,25\n"
        "3000,3999,10,11,9,10,0,0\n",
        encoding="utf-8",
    )
    values = load_taker_imbalance(path)
    assert values[1000] == 0.5
    assert values[2000] == -0.5
    assert 3000 not in values


def test_taker_flow_trend_signal_and_cap():
    series = make_series()
    bars = series["AAA"]
    strategy = TakerFlowTrend(["AAA"], {"AAA": flow_map(bars, 0.2)}, TakerFlowParams())
    aligned = {"AAA": bars}
    weights = strategy(HistoryView(aligned, len(bars) - 1))
    assert "AAA" in weights
    assert 0 < weights["AAA"] <= 0.5

    negative = TakerFlowTrend(["AAA"], {"AAA": flow_map(bars, -0.2)}, TakerFlowParams())
    assert negative(HistoryView(aligned, len(bars) - 1)) == {}


def test_taker_flow_trend_ignores_future_and_missing_flow():
    series = make_series()
    bars = series["AAA"]
    aligned = {"AAA": bars}
    flows = flow_map(bars, 0.2)
    strategy = TakerFlowTrend(["AAA"], {"AAA": flows}, TakerFlowParams())
    before = strategy(HistoryView(aligned, 30))

    future_flows = dict(flows)
    for bar in bars[31:]:
        future_flows[bar.timestamp] = -0.9
    after = TakerFlowTrend(["AAA"], {"AAA": future_flows}, TakerFlowParams())(HistoryView(aligned, 30))
    assert before == after

    missing = TakerFlowTrend(["AAA"], {"AAA": {}}, TakerFlowParams())
    assert missing(HistoryView(aligned, 30)) == {}


def test_align_bars_keeps_flow_timestamps():
    series = make_series(40)
    timeline, aligned = align_bars(series)
    assert len(timeline) == 40
    assert aligned["AAA"][0].timestamp == timeline[0]
