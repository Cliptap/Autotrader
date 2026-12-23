from __future__ import annotations

from micro_trader import MicroVenue, _as_bool, compute_targets, plan_orders, read_env_file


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
    try:
        MicroVenue(arm_live=True)
        raise AssertionError("expected RuntimeError for missing live profile")
    except RuntimeError as exc:
        assert "env.micro_live" in str(exc)


def test_as_bool_accepts_ccxt_string_and_bool_values():
    assert _as_bool(True) is True
    assert _as_bool(False) is False
    assert _as_bool("true") is True
    assert _as_bool("False") is False
    assert _as_bool(None) is None
