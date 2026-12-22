from __future__ import annotations

from datetime import date

import pytest

import research_funding_carry as carry_cli
from research.carry import CarryConfig, daily_funding, simulate_carry


def write_funding(path, rows: list[tuple[int, float]]) -> None:
    lines = ["timestamp,interval_hours,funding_rate"]
    lines += [f"{ts},8,{rate}" for ts, rate in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_daily_funding_sums_events_per_utc_day(tmp_path):
    ts0 = 1_600_000_000_000
    write_funding(
        tmp_path / "AAA.csv",
        [
            (ts0, 0.0001),
            (ts0 + 8 * 3_600_000, 0.0002),
            (ts0 + 24 * 3_600_000, -0.0001),
        ],
    )
    result = daily_funding(tmp_path, ["AAA"])
    assert len(result["AAA"]) == 2
    values = sorted(result["AAA"].values())
    assert values[0] == pytest.approx(-0.0001)
    assert values[1] == pytest.approx(0.0003)


def test_simulate_carry_accounts_fees_and_funding():
    funding = {
        "AAA": {date(2026, 1, 1): 0.0002, date(2026, 1, 2): 0.0001},
    }
    config = CarryConfig(
        symbols=("AAA",),
        start=date(2026, 1, 1),
        end=date(2026, 1, 2),
        notional_pct=0.25,
        entry_fee=0.0015,
        exit_fee=0.0015,
        initial_equity=10_000.0,
    )
    result = simulate_carry(funding, config)
    # 2,500 notional; entry/exit 3.75 each; funding +0.50 and +0.25
    assert result["days"] == 2
    assert result["final_equity"] == pytest.approx(10_000.0 - 3.75 + 0.50 + 0.25 - 3.75)
    assert result["funding_positive_day_rate"] == 1.0
    assert result["funding_total_usd"] == pytest.approx(0.75)
    assert result["entry_cost"] == pytest.approx(3.75)
    assert result["exit_cost"] == pytest.approx(3.75)
    assert result["daily_win_rate"] == pytest.approx(0.0)


def test_negative_funding_reduces_equity():
    funding = {"AAA": {date(2026, 1, 1): -0.001, date(2026, 1, 2): -0.001}}
    config = CarryConfig(symbols=("AAA",), start=date(2026, 1, 1), end=date(2026, 1, 2))
    result = simulate_carry(funding, config)
    assert result["final_equity"] < 10_000.0
    assert result["funding_positive_day_rate"] == 0.0


def test_empty_range_raises():
    with pytest.raises(ValueError):
        simulate_carry({"AAA": {date(2020, 1, 1): 0.0001}}, CarryConfig(symbols=("AAA",), start=date(2026, 1, 1), end=date(2026, 1, 2)))


def test_suggested_verdict_gate():
    good = {
        "metrics": {"total_return": 0.1, "sharpe": 1.0, "max_drawdown": 0.05},
        "funding_positive_day_rate": 0.6,
    }
    assert carry_cli.suggested_verdict(good) == "candidate"
    bad = {**good, "metrics": {"total_return": 0.1, "sharpe": 0.4, "max_drawdown": 0.05}}
    assert carry_cli.suggested_verdict(bad) == "reject"
