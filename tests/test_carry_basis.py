from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from carry_venue import CarryPaperVenue, reconcile_two_leg
from research.carry import CarryBasisConfig, simulate_carry_basis
from research.engine import Bar

DAY_MS = 86_400_000


def make_bars(prices: list[tuple[float, float, float, float]], start_day: int = 1, base: int = 0) -> list[Bar]:
    day0 = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    bars = []
    for index, (open_, high, low, close) in enumerate(prices):
        ts = day0 + (start_day - 1 + index) * DAY_MS
        bars.append(Bar(timestamp=ts, open=open_, high=high, low=low, close=close, volume=1.0, available_at=ts + DAY_MS - 1))
    return bars


def test_hedged_spot_and_perp_equity_stays_stable_minus_costs():
    prices = [(100.0, 101.0, 99.0, 100.0), (110.0, 111.0, 109.0, 110.0), (130.0, 131.0, 129.0, 130.0)]
    spot = {"AAA": make_bars(prices)}
    perp = {"AAA": make_bars(prices)}
    funding = {"AAA": {}}
    config = CarryBasisConfig(
        symbols=("AAA",),
        start=datetime(2026, 1, 1, tzinfo=timezone.utc).date(),
        end=datetime(2026, 1, 3, tzinfo=timezone.utc).date(),
        target_notional_pct=0.20,
    )
    result = simulate_carry_basis(spot, perp, funding, config)
    # price move cancels between legs; loss should be fees/slippage only, no liquidation
    assert result["liquidated"] is False
    assert 9_985.0 < result["final_equity"] < 10_000.0
    assert result["entry_fees"] > 0 and result["exit_fees"] > 0


def test_funding_positive_accrues_to_cash():
    prices = [(100.0, 100.0, 100.0, 100.0)] * 3
    spot = {"AAA": make_bars(prices)}
    perp = {"AAA": make_bars(prices)}
    day = datetime(2026, 1, 1, tzinfo=timezone.utc).date()
    from datetime import timedelta

    funding = {"AAA": {day + timedelta(days=1): 0.001}}
    config = CarryBasisConfig(
        symbols=("AAA",),
        start=day,
        end=day + timedelta(days=2),
        target_notional_pct=0.20,
    )
    result = simulate_carry_basis(spot, perp, funding, config)
    # qty = 2000/100 = 20; prev perp close 100; funding = 20*100*0.001 = $2
    assert result["funding_total_usd"] == pytest.approx(2.0)
    assert result["funding_positive_day_rate"] == 1.0


def test_margin_breach_liquidates_both_legs():
    # Spot stays flat while perp explodes; short perp loses enough to breach maintenance.
    spot_prices = [(100.0, 100.0, 100.0, 100.0)] * 3
    perp_prices = [(100.0, 100.0, 100.0, 100.0), (500.0, 600.0, 500.0, 600.0), (600.0, 600.0, 600.0, 600.0)]
    from datetime import date, timedelta

    start = date(2026, 1, 1)
    config = CarryBasisConfig(
        symbols=("AAA",),
        start=start,
        end=start + timedelta(days=2),
        target_notional_pct=0.20,
    )
    result = simulate_carry_basis(
        {"AAA": make_bars(spot_prices)},
        {"AAA": make_bars(perp_prices)},
        {"AAA": {}},
        config,
    )
    assert result["liquidated"] is True
    assert result["liquidation_day"] == "2026-01-02"


def test_rebalance_trims_notional_on_rally_and_tracks_fees():
    from datetime import timedelta

    prices = [(100.0, 100.0, 100.0, 100.0), (300.0, 300.0, 300.0, 300.0), (300.0, 300.0, 300.0, 300.0)]
    spot = {"AAA": make_bars(prices)}
    perp = {"AAA": make_bars(prices)}
    funding = {"AAA": {}}
    start = datetime(2026, 1, 1, tzinfo=timezone.utc).date()
    end = start + timedelta(days=2)
    rebalanced = simulate_carry_basis(
        spot,
        perp,
        funding,
        CarryBasisConfig(symbols=("AAA",), start=start, end=end, target_notional_pct=0.20, rebalance=True),
    )
    assert rebalanced["rebalance_trades"] > 0
    assert rebalanced["rebalance_fees"] > 0
    assert rebalanced["margin_call_days"] == 0
    # notional is trimmed back to ~20% of equity, keeping the ratio near 1/0.20
    assert rebalanced["min_margin_ratio"] > 4.0

    unhedged = simulate_carry_basis(
        spot,
        perp,
        funding,
        CarryBasisConfig(symbols=("AAA",), start=start, end=end, target_notional_pct=0.20),
    )
    # without rebalance the same rally lets notional drift up, lowering the ratio
    assert unhedged["min_margin_ratio"] < rebalanced["min_margin_ratio"]


def test_venue_rebalance_pair_trims_and_increases(tmp_path):
    venue = CarryPaperVenue(path=tmp_path / "rebalance_paper.json", initial_equity=10_000.0)
    opened = venue.open_pair("AAA", 2_000.0, spot_price=100.0, perp_price=100.0)
    assert opened is not None
    assert venue.state["spot"]["AAA"]["qty"] == pytest.approx(20.0)

    # Price doubles; target notional stays 2000 -> trim to qty 10.
    trimmed = venue.rebalance_pair("AAA", 2_000.0, spot_price=200.0, perp_price=200.0, band=0.05)
    assert trimmed is not None
    assert trimmed["side"] == "reduce"
    assert venue.state["spot"]["AAA"]["qty"] == pytest.approx(10.0)
    assert venue.state["perp"]["AAA"]["qty"] == pytest.approx(10.0)

    # Target notional rises to 4000 at flat price -> add back to qty 40.
    added = venue.rebalance_pair("AAA", 4_000.0, spot_price=100.0, perp_price=100.0, band=0.05)
    assert added is not None
    assert added["side"] == "increase"
    assert venue.state["spot"]["AAA"]["qty"] == pytest.approx(40.0)
    assert venue.state["perp"]["AAA"]["qty"] == pytest.approx(40.0)


def test_venue_rebalance_pair_respects_band_and_cash(tmp_path):
    venue = CarryPaperVenue(path=tmp_path / "rebalance_band_paper.json", initial_equity=10_000.0)
    assert venue.open_pair("AAA", 2_000.0, 100.0, 100.0) is not None
    # Tiny deviation within the 5% band -> no trade.
    assert venue.rebalance_pair("AAA", 2_010.0, 100.0, 100.0, band=0.05) is None
    # Huge target notional exceeds available cash -> rejected, position unchanged.
    before = venue.state["spot"]["AAA"]["qty"]
    assert venue.rebalance_pair("AAA", 1_000_000.0, 100.0, 100.0, band=0.05) is None
    assert venue.state["spot"]["AAA"]["qty"] == pytest.approx(before)


def test_paper_venue_open_funding_close_and_margin(tmp_path):
    venue = CarryPaperVenue(path=tmp_path / "carry_paper.json")
    venue.state["cash"] = 10_000.0
    opened = venue.open_pair("BTCUSDT", 2_000.0, spot_price=50_000.0, perp_price=50_050.0)
    assert opened is not None
    assert venue.state["spot"]["BTCUSDT"]["qty"] == pytest.approx(2_000.0 / 50_050.0)
    assert venue.state["perp"]["BTCUSDT"]["qty"] == pytest.approx(2_000.0 / 50_050.0)
    status = venue.margin_status({"BTCUSDT": 50_000.0}, {"BTCUSDT": 50_100.0})
    assert status["perp_notional"] > 0
    assert status["breach"] is False
    assert venue.margin_status({"BTCUSDT": 50_000.0}, {"BTCUSDT": 50_100.0})["margin_ratio"] > 0.20
    venue.accrue_funding("BTCUSDT", 0.001, 50_100.0)
    assert venue.state["funding_collected"] > 0
    closed = venue.close_pair("BTCUSDT", 50_200.0, 50_250.0)
    assert closed is not None
    assert venue.state["spot"] == {} and venue.state["perp"] == {}
    assert venue.state["cash"] > 9_900.0


def test_paper_venue_persists_and_rejects_insufficient_cash(tmp_path):
    path = tmp_path / "carry_paper.json"
    venue = CarryPaperVenue(path=path, initial_equity=100.0)
    assert venue.open_pair("BTCUSDT", 2_000.0, 50_000.0, 50_000.0) is None
    opened = venue.open_pair("BTCUSDT", 50.0, 50_000.0, 50_000.0)
    assert opened is not None
    venue.save()
    loaded = CarryPaperVenue(path=path, initial_equity=100.0)
    assert loaded.state["spot"]["BTCUSDT"]["qty"] == pytest.approx(0.001)


def test_reconcile_two_leg_clean_and_mismatch_findings():
    state = {
        "spot": {"BTCUSDT": {"qty": 0.02}},
        "perp": {"BTCUSDT": {"qty": 0.02}},
    }
    assert reconcile_two_leg(state, {"BTCUSDT": 0.02}, {"BTCUSDT": 0.02}) == []

    findings = reconcile_two_leg(
        state,
        {"BTCUSDT": 0.019, "ETHUSDT": 0.5},
        {"BTCUSDT": 0.02},
    )
    kinds = {finding.kind for finding in findings}
    assert "spot_qty_mismatch" in kinds
    assert "spot_extra_at_venue" in kinds
    assert "venue_leg_imbalance" in kinds

    imbalance = reconcile_two_leg(
        {"spot": {"BTCUSDT": {"qty": 0.02}}, "perp": {"BTCUSDT": {"qty": 0.01}}},
        {"BTCUSDT": 0.02},
        {"BTCUSDT": 0.01},
    )
    assert any(f.kind == "leg_imbalance" for f in imbalance)


def test_reconcile_carry_cli(tmp_path, capsys):
    import reconcile_carry

    state_path = tmp_path / "carry_paper.json"
    state_path.write_text(
        '{"spot":{"BTCUSDT":{"qty":0.02}},"perp":{"BTCUSDT":{"qty":0.02}}}',
        encoding="utf-8",
    )
    code = reconcile_carry.main(
        [
            "--state",
            str(state_path),
            "--spot-json",
            '{"BTCUSDT":0.02}',
            "--perp-json",
            '{"BTCUSDT":0.02}',
            "--json",
        ]
    )
    assert code == 0
    assert capsys.readouterr().out.strip() == "[]"
    code = reconcile_carry.main(
        [
            "--state",
            str(state_path),
            "--spot-json",
            '{"BTCUSDT":0.01}',
            "--perp-json",
            '{"BTCUSDT":0.02}',
        ]
    )
    assert code == 2
    assert "spot_qty_mismatch" in capsys.readouterr().out


def test_paper_venue_liquidate_all_closes_both_legs(tmp_path):
    venue = CarryPaperVenue(path=tmp_path / "carry_paper.json")
    assert venue.open_pair("BTCUSDT", 2_000.0, 50_000.0, 50_000.0)
    closed = venue.liquidate_all({"BTCUSDT": 50_000.0}, {"BTCUSDT": 52_000.0})
    assert len(closed) == 1
    assert closed[0]["liquidation"] is True
    assert venue.state["spot"] == {} and venue.state["perp"] == {}
