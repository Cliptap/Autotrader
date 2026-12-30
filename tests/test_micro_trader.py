from __future__ import annotations

import csv
from datetime import UTC, datetime

import pytest

from micro_trader import (
    MicroVenue,
    _as_bool,
    compute_targets,
    load_live_profile,
    plan_orders,
    read_env_file,
    run_paper_cycle,
)


def test_compute_targets_caps_at_ten_dollars():
    targets = compute_targets({"BTCUSDT": 0.5, "ETHUSDT": 0.05}, 100.0)
    assert targets["BTCUSDT"] == 10.0
    assert targets["ETHUSDT"] == 5.0
    assert targets["SOLUSDT"] == 0.0


def test_plan_orders_respects_min_notional_and_buys_after_sells():
    prices = {"BTCUSDT": 100.0, "ETHUSDT": 50.0, "SOLUSDT": 10.0, "BNBUSDT": 20.0}
    # 3% of 100 = $3 < $5 -> no trade; ETH target $10 (20% weight).
    weights = {"BTCUSDT": 0.03, "ETHUSDT": 0.20}
    orders = plan_orders(weights, 100.0, prices, {}, {})
    assert [order["symbol"] for order in orders] == ["ETHUSDT"]
    assert orders[0]["side"] == "buy"
    assert orders[0]["qty"] * prices["ETHUSDT"] == 10.0

    # Existing BTC position $10, signal zero -> full sell irrespective of min.
    sells = plan_orders({}, 100.0, prices, {"BTCUSDT": 0.1}, {"BTCUSDT": 100.0})
    assert len(sells) == 1
    assert sells[0]["side"] == "sell" and sells[0]["reason"] == "signal"


def test_plan_orders_stop_and_target_exits():
    prices = {"BTCUSDT": 91.0, "ETHUSDT": 117.0, "SOLUSDT": 10.0, "BNBUSDT": 20.0}
    positions = {"BTCUSDT": 0.1, "ETHUSDT": 0.1}
    entries = {"BTCUSDT": 100.0, "ETHUSDT": 100.0}
    orders = plan_orders({}, 100.0, prices, positions, entries)
    reasons = {order["symbol"]: order["reason"] for order in orders}
    assert reasons == {"BTCUSDT": "stop", "ETHUSDT": "target"}


def test_plan_orders_skips_symbols_with_open_orders():
    prices = {"BTCUSDT": 100.0, "ETHUSDT": 100.0, "SOLUSDT": 100.0, "BNBUSDT": 100.0}
    orders = plan_orders({"BTCUSDT": 0.2, "ETHUSDT": 0.2}, 100.0, prices, {}, {}, open_symbols={"BTCUSDT"})
    assert [order["symbol"] for order in orders] == ["ETHUSDT"]


def test_read_env_file_parses_quotes_and_ignores_comments(tmp_path):
    path = tmp_path / ".env.micro_live"
    path.write_text(
        "# comment\nMICRO_LIVE_EXCHANGE=binance\nMICRO_LIVE_API_KEY='abc123'\nMICRO_LIVE_API_SECRET=\"s3cr3t\"\n",
        encoding="utf-8",
    )
    data = read_env_file(path)
    assert data == {
        "MICRO_LIVE_EXCHANGE": "binance",
        "MICRO_LIVE_API_KEY": "abc123",
        "MICRO_LIVE_API_SECRET": "s3cr3t",
    }
    assert read_env_file(tmp_path / "missing") == {}


def test_live_venue_requires_dedicated_profile(tmp_path, monkeypatch):
    monkeypatch.setattr("micro_trader.LIVE_ENV_FILE", tmp_path / "missing")
    monkeypatch.setattr("micro_trader.ROOT", tmp_path / "scanner")
    try:
        MicroVenue(arm_live=True)
        raise AssertionError("expected RuntimeError for missing live profile")
    except RuntimeError as exc:
        assert "env.micro_live" in str(exc)


def test_load_live_profile_falls_back_to_root_env(tmp_path):
    live_file = tmp_path / "missing"
    root_env = tmp_path / ".env"
    root_env.write_text("binance_api_key=api_from_root\nbinance_api_secret=secret_from_root\n", encoding="utf-8")
    profile = load_live_profile(live_file, root_env)
    assert profile["MICRO_LIVE_API_KEY"] == "api_from_root"
    assert profile["MICRO_LIVE_API_SECRET"] == "secret_from_root"
    assert profile["MICRO_LIVE_EXCHANGE"] == "binance"

    live_file.write_text(
        "MICRO_LIVE_API_KEY=api_from_live\nMICRO_LIVE_API_SECRET=secret_from_live\n",
        encoding="utf-8",
    )
    preferred = load_live_profile(live_file, root_env)
    assert preferred["MICRO_LIVE_API_KEY"] == "api_from_live"
    assert preferred["MICRO_LIVE_API_SECRET"] == "secret_from_live"

    root_alias = tmp_path / "alias.env"
    root_alias.write_text(
        "binance_api_key=api_alias\nbinance_secret_key=secret_alias\n", encoding="utf-8"
    )
    alias_profile = load_live_profile(tmp_path / "missing_alias", root_alias)
    assert alias_profile["MICRO_LIVE_API_SECRET"] == "secret_alias"


def test_read_env_file_skips_bom_comment_line(tmp_path):
    path = tmp_path / ".env"
    path.write_text("\ufeff# comment line\nKEY=value\n", encoding="utf-8")
    assert read_env_file(path) == {"KEY": "value"}


def test_as_bool_accepts_ccxt_string_and_bool_values():
    assert _as_bool(True) is True
    assert _as_bool(False) is False
    assert _as_bool("true") is True
    assert _as_bool("False") is False
    assert _as_bool(None) is None


def _flat_prices(value: float = 100.0) -> dict[str, float]:
    return {"BTCUSDT": value, "ETHUSDT": value, "SOLUSDT": value, "BNBUSDT": value}


def test_paper_cycle_buys_capped_and_journals_stop(tmp_path):
    state = tmp_path / "micro_paper.json"
    journal = tmp_path / "trades_micro_paper.csv"
    log = tmp_path / "micro_paper_log.jsonl"
    now = datetime(2026, 12, 30, 12, tzinfo=UTC)

    first = run_paper_cycle(
        {"BTCUSDT": 0.5},
        _flat_prices(100.0),
        state_path=state,
        journal_path=journal,
        log_path=log,
        now=now,
        halt=False,
    )
    assert state.is_file()
    assert len(first["orders"]) == 1
    buy = first["orders"][0]
    assert buy["side"] == "buy"
    assert buy["notional"] == pytest.approx(10.0)
    position = first["positions"]["BTCUSDT"]
    assert position["stop"] == pytest.approx(position["entry_price"] * (1 - 0.08))
    assert position["target"] == pytest.approx(position["entry_price"] * (1 + 0.16))
    assert not journal.exists()

    second = run_paper_cycle(
        {},
        _flat_prices(91.0),
        state_path=state,
        journal_path=journal,
        log_path=log,
        now=now,
        halt=False,
    )
    assert any(order["side"] == "sell" and order["reason"] == "stop" for order in second["orders"])
    assert "BTCUSDT" not in second["positions"]
    rows = list(csv.DictReader(journal.open(encoding="utf-8")))
    assert len(rows) == 1
    assert rows[0]["symbol"] == "BTCUSDT"
    assert rows[0]["notes"] == "stop"
    assert float(rows[0]["fees"]) > 0


def test_paper_cycle_dry_run_does_not_persist(tmp_path):
    state = tmp_path / "micro_paper.json"
    journal = tmp_path / "trades_micro_paper.csv"
    log = tmp_path / "micro_paper_log.jsonl"
    result = run_paper_cycle(
        {"BTCUSDT": 0.5},
        _flat_prices(100.0),
        state_path=state,
        journal_path=journal,
        log_path=log,
        dry_run=True,
        now=datetime(2026, 12, 30, 12, tzinfo=UTC),
        halt=False,
    )
    assert len(result["orders"]) == 1
    assert result["orders"][0]["dry_run"] is True
    assert not state.exists()
    assert not journal.exists()
    assert not log.exists()


def test_paper_cycle_blocks_buys_on_halt(tmp_path):
    state = tmp_path / "micro_paper.json"
    journal = tmp_path / "trades_micro_paper.csv"
    log = tmp_path / "micro_paper_log.jsonl"
    result = run_paper_cycle(
        {"BTCUSDT": 0.5},
        _flat_prices(100.0),
        state_path=state,
        journal_path=journal,
        log_path=log,
        now=datetime(2026, 12, 30, 12, tzinfo=UTC),
        halt=True,
    )
    assert result["orders"][0]["blocked"] == "HALT"
    assert result["positions"] == {}
    assert journal.exists() is False
    assert log.is_file()
