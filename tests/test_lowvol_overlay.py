from __future__ import annotations

from datetime import UTC, datetime, timedelta

from research.engine import Bar, Config
from research.lowvol_overlay import simulate_overlay


def make_bars(opens_closes: list[tuple[float, float]]) -> list[Bar]:
    start = datetime(2024, 1, 1, tzinfo=UTC)
    bars = []
    for index, (open_, close) in enumerate(opens_closes):
        ts = int((start + timedelta(days=index)).timestamp() * 1000)
        bars.append(
            Bar(
                timestamp=ts,
                open=open_,
                high=max(open_, close),
                low=min(open_, close),
                close=close,
                volume=1.0,
                available_at=ts + 86_400_000 - 1,
            )
        )
    return bars


class AlwaysLong:
    def __call__(self, history):
        return {"AAA": 1.0}


def test_overlay_delevers_on_drawdown_and_counts_switches():
    # Jan 1 -> Jan 31 rising, then Feb crash; monthly decision at Jan 31 buys
    # at Feb 1 open, then drawdown trigger de-risks at the next open.
    rows = [(100.0 + i * 0.2, 100.0 + i * 0.2) for i in range(31)]
    rows += [(106.0, 90.0), (90.0, 90.0), (90.0, 90.0)]
    config = Config(initial_cash=10_000.0, fee_rate=0.0, slippage=0.0, rebalance_threshold=0.02)
    result = simulate_overlay(
        {"AAA": make_bars(rows)},
        AlwaysLong(),
        config,
        overlay_trigger=0.10,
        overlay_recovery=0.05,
        deleverage_factor=0.5,
    )
    assert result["risk_off_switches"] >= 1
    assert result["risk_off_days"] >= 1
    assert len(result["trades"]) >= 2


def test_overlay_no_risk_off_when_rising():
    rows = [(100.0 + i, 100.0 + i) for i in range(70)]
    config = Config(initial_cash=10_000.0, fee_rate=0.0, slippage=0.0, rebalance_threshold=0.02)
    result = simulate_overlay(
        {"AAA": make_bars(rows)}, AlwaysLong(), config, overlay_trigger=0.10, overlay_recovery=0.05
    )
    assert result["risk_off_switches"] == 0
    assert result["risk_off_days"] == 0
