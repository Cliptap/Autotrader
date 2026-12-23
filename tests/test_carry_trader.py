from __future__ import annotations

from datetime import datetime, timezone

import pytest

import carry_trader
from carry_trader import CarryTraderConfig, run_cycle
from carry_venue import CarryPaperVenue


def _config(tmp_path, symbols=("BTCUSDT",)) -> CarryTraderConfig:
    return CarryTraderConfig(
        symbols=symbols,
        state_path=tmp_path / "carry_paper.json",
        log_path=tmp_path / "carry_trader_log.jsonl",
        initial_equity=10_000.0,
    )


def test_cycle_opens_pair_on_first_run(tmp_path, monkeypatch):
    monkeypatch.setattr(carry_trader, "fetch_spot_prices", lambda symbols: {"BTCUSDT": 100.0})
    monkeypatch.setattr(carry_trader, "fetch_perp_prices", lambda symbols: {"BTCUSDT": 100.0})
    monkeypatch.setattr(carry_trader, "fetch_funding_events", lambda symbol, start, end: {})

    cfg = _config(tmp_path)
    venue = CarryPaperVenue(cfg.state_path, initial_equity=10_000.0)
    outcome = run_cycle(venue, cfg, now=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc))

    assert "BTCUSDT" in venue.state["spot"]
    assert "BTCUSDT" in venue.state["perp"]
    assert venue.state["spot"]["BTCUSDT"]["qty"] == pytest.approx(20.0)
    assert venue.state["perp"]["BTCUSDT"]["qty"] == pytest.approx(20.0)
    assert any(action["type"] == "open" for action in outcome["actions"])
    assert outcome["findings"] == []


def test_cycle_rebalances_daily_trimming_notional(tmp_path, monkeypatch):
    monkeypatch.setattr(carry_trader, "fetch_spot_prices", lambda symbols: {"BTCUSDT": 100.0})
    monkeypatch.setattr(carry_trader, "fetch_perp_prices", lambda symbols: {"BTCUSDT": 100.0})
    monkeypatch.setattr(carry_trader, "fetch_funding_events", lambda symbol, start, end: {})

    cfg = _config(tmp_path)
    venue = CarryPaperVenue(cfg.state_path, initial_equity=10_000.0)
    run_cycle(venue, cfg, now=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc))

    # Price doubles the next day; the daily rebalance trims the notional back to ~20% of equity.
    monkeypatch.setattr(carry_trader, "fetch_spot_prices", lambda symbols: {"BTCUSDT": 200.0})
    monkeypatch.setattr(carry_trader, "fetch_perp_prices", lambda symbols: {"BTCUSDT": 200.0})
    outcome = run_cycle(venue, cfg, now=datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc))

    qty = venue.state["spot"]["BTCUSDT"]["qty"]
    assert qty < 20.0
    assert any(action["type"] == "rebalance" and action["side"] == "reduce" for action in outcome["actions"])


def test_cycle_accrues_funding_only_after_first_run(tmp_path, monkeypatch):
    monkeypatch.setattr(carry_trader, "fetch_spot_prices", lambda symbols: {"BTCUSDT": 100.0})
    monkeypatch.setattr(carry_trader, "fetch_perp_prices", lambda symbols: {"BTCUSDT": 100.0})
    first = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    cfg = _config(tmp_path)
    venue = CarryPaperVenue(cfg.state_path, initial_equity=10_000.0)

    # A settlement before the first run is historical and must not be accrued.
    past_ts = int(datetime(2026, 1, 1, 8, 0, tzinfo=timezone.utc).timestamp() * 1000)
    monkeypatch.setattr(carry_trader, "fetch_funding_events", lambda symbol, start, end: {past_ts: 0.001})
    outcome1 = run_cycle(venue, cfg, now=first)
    assert outcome1["funding_accrued"] == 0.0
    assert venue.state["funding_collected"] == 0.0

    # A settlement after the first run accrues on the next cycle.
    future_ts = int(datetime(2026, 1, 1, 12, 30, tzinfo=timezone.utc).timestamp() * 1000)
    monkeypatch.setattr(carry_trader, "fetch_funding_events", lambda symbol, start, end: {future_ts: 0.001})
    second = datetime(2026, 1, 1, 13, 0, tzinfo=timezone.utc)
    outcome2 = run_cycle(venue, cfg, now=second)

    # qty 20 * perp 100 * 0.001 = $2 funding credited.
    assert outcome2["funding_accrued"] == pytest.approx(2.0)
    assert venue.state["funding_collected"] == pytest.approx(2.0)
    assert venue.state["last_funding_time"] == future_ts


def test_gross_notional_splits_evenly_across_symbols(tmp_path, monkeypatch):
    symbols = ("AAAUSDT", "BBBUSDT")
    monkeypatch.setattr(
        carry_trader, "fetch_spot_prices", lambda syms: {"AAAUSDT": 100.0, "BBBUSDT": 100.0}
    )
    monkeypatch.setattr(
        carry_trader, "fetch_perp_prices", lambda syms: {"AAAUSDT": 100.0, "BBBUSDT": 100.0}
    )
    monkeypatch.setattr(carry_trader, "fetch_funding_events", lambda symbol, start, end: {})

    cfg = CarryTraderConfig(
        symbols=symbols,
        gross_notional_pct=0.80,
        state_path=tmp_path / "carry_paper_11.json",
        log_path=tmp_path / "carry_trader_11_log.jsonl",
        initial_equity=10_000.0,
    )
    assert cfg.per_symbol_notional_pct() == pytest.approx(0.40)
    assert CarryTraderConfig(symbols=symbols).per_symbol_notional_pct() == pytest.approx(0.20)

    venue = CarryPaperVenue(cfg.state_path, initial_equity=10_000.0)
    outcome = run_cycle(venue, cfg, now=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc))
    # 40% of 10,000 = 4,000 per symbol; at price 100 that is qty 40 each.
    assert venue.state["spot"]["AAAUSDT"]["qty"] == pytest.approx(40.0)
    assert venue.state["spot"]["BBBUSDT"]["qty"] == pytest.approx(40.0)
    assert outcome["findings"] == []
    assert any(action["type"] == "open" for action in outcome["actions"])
