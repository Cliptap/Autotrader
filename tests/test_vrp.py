from __future__ import annotations

import math
from datetime import date, timedelta

import pytest

from research.vrp import (
    closes_by_day,
    evaluate_vrp,
    load_dvol_csv,
    realized_vol,
    series_stats,
    suggested_verdict,
    vrp_windows,
)


def price_series(start: date, days: int, daily_log_return: float, base: float = 100.0) -> dict:
    closes = {start: base}
    for offset in range(1, days + 1):
        closes[start + timedelta(days=offset)] = closes[start + timedelta(days=offset - 1)] * math.exp(daily_log_return)
    return closes


def test_realized_vol_from_constant_log_returns():
    start = date(2024, 1, 1)
    closes = price_series(start, 30, daily_log_return=0.01)
    rv = realized_vol(closes, start, 30)
    assert rv == pytest.approx(100.0 * 0.01 * math.sqrt(365.0), rel=1e-6)


def test_realized_vol_none_when_forward_data_missing():
    start = date(2024, 1, 1)
    closes = price_series(start, 29, daily_log_return=0.01)
    assert realized_vol(closes, start, 30) is None


def test_vrp_windows_gross_and_net_cost():
    start = date(2024, 1, 1)
    closes = price_series(start, 90, daily_log_return=0.01)
    dvol = {start + timedelta(days=i): 60.0 for i in range(0, 91, 30)}
    windows = vrp_windows(dvol, closes, start, cycle_days=30, cost_points=2.0)
    assert len(windows) == 3
    rv = 100.0 * 0.01 * math.sqrt(365.0)
    expected_gross = (60.0**2 - rv**2) / (2 * 60.0)
    for window in windows:
        assert window["gross"] == pytest.approx(expected_gross)
        assert window["net"] == pytest.approx(expected_gross - 2.0)


def test_series_stats_and_single_trial_dsr():
    values = [5.0, 3.0, -1.0, 4.0, 2.0]
    stats = series_stats(values, periods_per_year=365.0 / 30.0, cost_points=2.0)
    assert stats["n"] == 5
    assert stats["mean_net"] == pytest.approx(2.6)
    assert stats["mean_gross"] == pytest.approx(4.6)
    assert stats["hit_rate_net"] == pytest.approx(0.8)
    assert stats["worst_cycle"] == pytest.approx(-1.0)
    assert stats["max_drawdown_points"] == pytest.approx(1.0)
    assert 0 <= stats["dsr_single_trial"] <= 1


def test_evaluate_vrp_two_assets_and_sensitivity():
    start = date(2024, 1, 1)
    closes_a = price_series(start, 90, daily_log_return=0.01)
    closes_b = price_series(start, 90, daily_log_return=0.01, base=200.0)
    dvol = {start + timedelta(days=i): 60.0 for i in range(0, 91, 30)}
    out = evaluate_vrp({"AAA": dvol, "BBB": dvol}, {"AAA": closes_a, "BBB": closes_b}, start=start, cycle_days=30, cost_points=2.0)
    assert set(out["per_asset"]) == {"AAA", "BBB"}
    assert out["portfolio"]["stats"]["n"] == 3
    # 50/50 portfolio of two identical assets equals one asset's stats.
    assert out["portfolio"]["stats"]["mean_net"] == pytest.approx(out["per_asset"]["AAA"]["stats"]["mean_net"])
    assert set(out["sensitivity"]) == {"cost_0", "cost_1", "cost_2", "cost_4"}
    assert out["sensitivity"]["cost_4"]["mean_net"] < out["sensitivity"]["cost_0"]["mean_net"]


def test_suggested_verdict_requires_both_assets_and_portfolio():
    good = {
        "portfolio": {
            "stats": {"n": 20, "mean_net": 5.0, "hit_rate_net": 0.7, "sharpe_annual": 1.0, "dsr_single_trial": 0.99}
        },
        "per_asset": {
            "BTC": {"stats": {"mean_net": 4.0, "hit_rate_net": 0.7}},
            "ETH": {"stats": {"mean_net": 6.0, "hit_rate_net": 0.7}},
        },
    }
    assert suggested_verdict(good) == "candidate"
    bad_eth = {
        **good,
        "per_asset": {
            "BTC": {"stats": {"mean_net": 4.0, "hit_rate_net": 0.7}},
            "ETH": {"stats": {"mean_net": -1.0, "hit_rate_net": 0.5}},
        },
    }
    assert suggested_verdict(bad_eth) == "reject"


def test_load_dvol_csv(tmp_path):
    path = tmp_path / "dvol_BTC.csv"
    path.write_text("timestamp,open,high,low,close\n1616544000000,60,65,58,62.5\n", encoding="utf-8")
    loaded = load_dvol_csv(path)
    assert list(loaded.values()) == [pytest.approx(62.5)]


def test_closes_by_day():
    from research.engine import Bar

    bars = [Bar(timestamp=1577836800000, open=1, high=1, low=1, close=100.0, volume=1)]
    assert list(closes_by_day(bars).values()) == [100.0]
