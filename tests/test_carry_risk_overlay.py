from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from research.carry import CarryBasisConfig, simulate_carry_basis
from research.engine import Bar

DAY_MS = 86_400_000


def make_bars(days: int, start: date = date(2026, 1, 1), price: float = 100.0) -> list[Bar]:
    out = []
    day0 = int(datetime(start.year, start.month, start.day, tzinfo=UTC).timestamp() * 1000)
    for index in range(days):
        ts = day0 + index * DAY_MS
        out.append(
            Bar(
                timestamp=ts,
                open=price,
                high=price,
                low=price,
                close=price,
                volume=1.0,
                available_at=ts + DAY_MS - 1,
            )
        )
    return out


def make_config(days: int, **overrides) -> CarryBasisConfig:
    values = {
        "symbols": ("AAA",),
        "start": date(2026, 1, 1),
        "end": date(2026, 1, 1) + timedelta(days=days - 1),
        "target_notional_pct": 0.20,
        "initial_equity": 10_000.0,
        "rebalance": True,
        "rebalance_band": 0.05,
    }
    values.update(overrides)
    return CarryBasisConfig(**values)


def test_no_overlay_has_no_risk_off_days():
    days = 5
    config = make_config(days)
    result = simulate_carry_basis(
        {"AAA": make_bars(days)},
        {"AAA": make_bars(days)},
        {"AAA": {}},
        config,
    )
    assert result["risk_overlay"] == "none"
    assert result["risk_off_days"] == 0
    assert result["risk_off_switches"] == 0


def test_drawdown_overlay_delevers_and_relevers():
    days = 6
    start = date(2026, 1, 1)
    funding = {
        "AAA": {
            start + timedelta(days=2): -0.20,  # -4% of equity on 20% notional -> trigger
            start + timedelta(days=3): 0.20,
            start + timedelta(days=4): 0.20,
        }
    }
    result = simulate_carry_basis(
        {"AAA": make_bars(days)},
        {"AAA": make_bars(days)},
        funding,
        make_config(
            days,
            risk_overlay="drawdown",
            drawdown_trigger=0.04,
            drawdown_recovery=0.02,
            deleverage_factor=0.5,
        ),
    )
    assert result["risk_off_switches"] >= 2
    assert result["risk_off_days"] >= 1
    assert result["liquidated"] is False
    assert result["margin_call_days"] == 0


def test_vol_overlay_triggers_on_realized_vol():
    days = 26
    start = date(2026, 1, 1)
    funding_days = {
        start + timedelta(days=offset): (0.01 if offset % 2 else -0.01)
        for offset in range(1, days)
    }
    result = simulate_carry_basis(
        {"AAA": make_bars(days)},
        {"AAA": make_bars(days)},
        {"AAA": funding_days},
        make_config(
            days,
            risk_overlay="vol",
            vol_window=20,
            vol_trigger=0.03,
            vol_recovery=0.025,
            deleverage_factor=0.5,
        ),
    )
    assert result["risk_off_switches"] >= 1
    assert result["risk_off_days"] >= 1
    assert result["liquidated"] is False


def test_overlay_requires_rebalance_and_valid_mode():
    with pytest.raises(ValueError, match="rebalance"):
        simulate_carry_basis(
            {"AAA": make_bars(3)},
            {"AAA": make_bars(3)},
            {"AAA": {}},
            make_config(3, rebalance=False, risk_overlay="drawdown"),
        )
    with pytest.raises(ValueError, match="risk_overlay"):
        simulate_carry_basis(
            {"AAA": make_bars(3)},
            {"AAA": make_bars(3)},
            {"AAA": {}},
            make_config(3, risk_overlay="bogus"),
        )
