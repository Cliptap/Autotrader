from __future__ import annotations

import json
import math
import urllib.request
from datetime import datetime, timezone

import pytest

import deribit as db

NOW_MS = 1_800_000_000_000
DAY_MS = 86_400_000


def utc_date(ms: int) -> str:
    moment = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)  # noqa: UP017
    return moment.strftime("%Y-%m-%d")


def raw_instrument(
    name: str = "BTC-29JAN27-50000-C",
    *,
    expiry: int = NOW_MS + 30 * DAY_MS,
    strike: float = 50_000.0,
    option_type: str = "call",
    contract_size: float = 1.0,
) -> dict:
    return {
        "instrument_name": name,
        "expiration_timestamp": expiry,
        "strike": strike,
        "option_type": option_type,
        "contract_size": contract_size,
        "settlement_period": "month",
    }


def raw_summary(
    name: str = "BTC-29JAN27-50000-C",
    *,
    mark_iv: float | None = 60.0,
    underlying: float | None = 50_000.0,
    open_interest: float = 10.0,
    volume_usd: float = 1_000.0,
    **overrides,
) -> dict:
    data = {
        "instrument_name": name,
        "mark_iv": mark_iv,
        "bid_iv": mark_iv - 1 if mark_iv is not None else None,
        "ask_iv": mark_iv + 1 if mark_iv is not None else None,
        "mark_price": 0.01,
        "underlying_price": underlying,
        "open_interest": open_interest,
        "volume_usd": volume_usd,
    }
    data.update(overrides)
    return data


def quote(
    name: str,
    *,
    expiry: int,
    strike: float,
    option_type: str,
    mark_iv: float | None,
    underlying: float | None = 50_000.0,
    open_interest: float = 1.0,
    volume_usd: float = 100.0,
) -> db.OptionQuote:
    return db.OptionQuote(
        instrument_name=name,
        expiration_timestamp=expiry,
        strike=strike,
        option_type=option_type,
        mark_iv=mark_iv,
        bid_iv=None,
        ask_iv=None,
        mark_price=0.01,
        underlying_price=underlying,
        open_interest=open_interest,
        open_interest_usd=open_interest * underlying if underlying else None,
        volume_usd=volume_usd,
        contract_size=1.0,
    )


# ─── HTTP ─────────────────────────────────────────────
class FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_get_json_encodes_booleans_lowercase_and_unwraps_result(monkeypatch):
    seen: list[str] = []

    def fake_urlopen(request, timeout=30):
        seen.append(request.full_url)
        return FakeResponse({"jsonrpc": "2.0", "result": [{"ok": True}]})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    result = db._get_json("/public/get_instruments", {"currency": "BTC", "expired": False})
    assert result == [{"ok": True}]
    assert "expired=false" in seen[0]
    assert "currency=BTC" in seen[0]


def test_get_json_raises_on_api_error(monkeypatch):
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda request, timeout=30: FakeResponse({"error": {"message": "Invalid params"}}),
    )
    with pytest.raises(db.DeribitError, match="Invalid params"):
        db._get_json("/public/ticker", {"instrument_name": "BTC-PERPETUAL"})


# ─── OPTIONS ──────────────────────────────────────────
def test_parse_option_quote_maps_fields_and_oi_notional():
    parsed = db.parse_option_quote(
        raw_instrument(contract_size=2.0),
        raw_summary(open_interest=5.0, underlying=40_000.0),
    )
    assert parsed.instrument_name == "BTC-29JAN27-50000-C"
    assert parsed.mark_iv == pytest.approx(60.0)
    assert parsed.bid_iv == pytest.approx(59.0)
    assert parsed.ask_iv == pytest.approx(61.0)
    assert parsed.option_type == "call"
    assert parsed.open_interest_usd == pytest.approx(5.0 * 40_000.0 * 2.0)


def test_build_quotes_joins_by_name_and_skips_unknown():
    instruments = [raw_instrument(), raw_instrument("BTC-29JAN27-50000-P", option_type="put")]
    summaries = [
        raw_summary(),
        raw_summary("BTC-29JAN27-50000-P", mark_iv=62.0),
        raw_summary("BTC-ORPHAN-C"),
    ]
    quotes = db.build_quotes(instruments, summaries)
    assert [item.instrument_name for item in quotes] == [
        "BTC-29JAN27-50000-C",
        "BTC-29JAN27-50000-P",
    ]


def test_black76_delta_signs_and_invalid_inputs():
    call_delta = db.black76_delta("call", 100.0, 100.0, 50.0, 1.0)
    put_delta = db.black76_delta("put", 100.0, 100.0, 50.0, 1.0)
    assert call_delta == pytest.approx(0.5987, rel=1e-3)
    assert put_delta == pytest.approx(call_delta - 1.0)
    assert db.black76_delta("call", 0.0, 100.0, 50.0, 1.0) is None
    assert db.black76_delta("call", 100.0, 100.0, 0.0, 1.0) is None
    assert db.black76_delta("call", 100.0, 100.0, 50.0, 0.0) is None
    assert db.black76_delta("other", 100.0, 100.0, 50.0, 1.0) is None


def test_summarize_expiries_builds_atm_iv_skew_and_oi():
    expiry = NOW_MS + 30 * DAY_MS
    quotes = [
        quote("c50", expiry=expiry, strike=50_000, option_type="call", mark_iv=60.0, open_interest=2.0),
        quote("p50", expiry=expiry, strike=50_000, option_type="put", mark_iv=62.0, open_interest=3.0),
        quote("c55", expiry=expiry, strike=55_000, option_type="call", mark_iv=55.0, open_interest=1.0),
        quote("p45", expiry=expiry, strike=45_000, option_type="put", mark_iv=70.0, open_interest=1.0),
    ]
    rows = db.summarize_expiries(quotes, now_ms=NOW_MS)
    assert len(rows) == 1
    row = rows[0]
    assert row["expiry"] == utc_date(expiry)
    assert row["dte_days"] == pytest.approx(30.0)
    assert row["underlying_price"] == pytest.approx(50_000.0)
    assert row["atm_strike"] == pytest.approx(50_000.0)
    assert row["atm_iv"] == pytest.approx(61.0)
    assert row["call_25d_iv"] == pytest.approx(55.0)
    assert row["put_25d_iv"] == pytest.approx(70.0)
    assert row["skew_25d"] == pytest.approx(15.0)
    assert row["open_interest"] == pytest.approx(7.0)
    assert row["open_interest_usd"] == pytest.approx(7.0 * 50_000.0)
    assert row["volume_usd"] == pytest.approx(400.0)
    assert row["quotes"] == 4


def test_summarize_expiries_handles_missing_data_and_sorts():
    early = NOW_MS + 7 * DAY_MS
    late = NOW_MS + 60 * DAY_MS
    quotes = [
        quote("late", expiry=late, strike=50_000, option_type="call", mark_iv=70.0, underlying=None),
        quote("early", expiry=early, strike=50_000, option_type="put", mark_iv=None, underlying=50_000.0),
    ]
    rows = db.summarize_expiries(quotes, now_ms=NOW_MS)
    assert [row["dte_days"] for row in rows] == [7.0, 60.0]
    assert rows[0]["atm_iv"] is None
    assert rows[0]["underlying_price"] == pytest.approx(50_000.0)
    assert rows[1]["atm_iv"] is None
    assert rows[1]["underlying_price"] is None
    assert rows[1]["open_interest_usd"] is None


def test_filter_chain_matches_utc_expiry_date():
    expiry = NOW_MS + 30 * DAY_MS
    other = NOW_MS + 60 * DAY_MS
    quotes = [
        quote("a", expiry=expiry, strike=50_000, option_type="call", mark_iv=60.0),
        quote("b", expiry=other, strike=50_000, option_type="put", mark_iv=61.0),
    ]
    assert [item.instrument_name for item in db.filter_chain(quotes, utc_date(expiry))] == ["a"]
    assert db.filter_chain(quotes, "2030-01-01") == []


# ─── DVOL ─────────────────────────────────────────────
def test_parse_dvol_and_summarize():
    raw = {"data": [[3_000, 65.0, 70.0, 64.0, 68.0], [1_000, 60.0, 61.0, 59.0, 60.0], [2_000, 60.0, 68.0, 60.0, 66.0]]}
    points = db.parse_dvol(raw)
    assert [point["timestamp"] for point in points] == [1_000, 2_000, 3_000]
    summary = db.summarize_dvol(points)
    assert summary["points"] == 3
    assert summary["latest"] == pytest.approx(68.0)
    assert summary["average"] == pytest.approx(round((60.0 + 66.0 + 68.0) / 3, 2))
    assert summary["min"] == pytest.approx(60.0)
    assert summary["max"] == pytest.approx(68.0)
    assert summary["change_pct"] == pytest.approx((68.0 / 60.0 - 1) * 100.0, rel=1e-3)


def test_summarize_dvol_empty():
    summary = db.summarize_dvol([])
    assert summary["points"] == 0
    assert summary["latest"] is None


# ─── FUNDING & BASIS ──────────────────────────────────
def test_parse_perp_funding_annualizes_8h_rate():
    parsed = db.parse_perp_funding(
        {
            "instrument_name": "BTC-PERPETUAL",
            "index_price": 50_000.0,
            "mark_price": 50_010.0,
            "funding_8h": 0.0001,
            "current_funding": 0.0,
            "open_interest": 1_000_000.0,
        }
    )
    assert parsed["funding_8h"] == pytest.approx(0.0001)
    assert parsed["funding_8h_pct"] == pytest.approx(0.01)
    assert parsed["annualized_pct"] == pytest.approx(10.95)
    assert parsed["open_interest"] == pytest.approx(1_000_000.0)


def test_parse_funding_history_and_summary():
    points = db.parse_funding_history(
        [
            {"timestamp": 3000, "interest_8h": -0.0001, "index_price": 102.0},
            {"timestamp": 1000, "interest_8h": 0.0001, "index_price": 100.0},
            {"timestamp": 2000, "interest_8h": 0.0002, "index_price": 101.0},
            {"timestamp": 4000, "interest_8h": None},
        ]
    )
    assert [point["timestamp"] for point in points] == [1000, 2000, 3000]
    summary = db.summarize_funding_history(points)
    assert summary["points"] == 3
    assert summary["latest_8h"] == pytest.approx(-0.0001)
    assert summary["latest_annualized_pct"] == pytest.approx(-0.0001 * 3 * 365 * 100)
    assert summary["average_8h"] == pytest.approx(round((0.0001 + 0.0002 - 0.0001) / 3, 8))
    assert summary["average_annualized_pct"] == pytest.approx((0.0002 / 3) * 3 * 365 * 100, rel=1e-4)
    assert summary["positive_share"] == pytest.approx(2 / 3, rel=1e-3)


def test_parse_basis_excludes_perpetual_and_annualizes():
    instruments = [
        {"instrument_name": "BTC-PERPETUAL", "expiration_timestamp": 32_503_708_800_000, "settlement_period": "perpetual"},
        {"instrument_name": "BTC-FUTURE", "expiration_timestamp": NOW_MS + 36.5 * DAY_MS, "settlement_period": "month"},
        {"instrument_name": "BTC-EXPIRED", "expiration_timestamp": NOW_MS - DAY_MS, "settlement_period": "month"},
    ]
    summaries = [
        {"instrument_name": "BTC-FUTURE", "mark_price": 102.0},
        {"instrument_name": "BTC-EXPIRED", "mark_price": 99.0},
    ]
    result = db.parse_basis(instruments, summaries, index_price=100.0, now_ms=NOW_MS)
    assert result["index_price"] == pytest.approx(100.0)
    assert len(result["contracts"]) == 1
    contract = result["contracts"][0]
    assert contract["instrument_name"] == "BTC-FUTURE"
    assert contract["dte_days"] == pytest.approx(36.5)
    assert contract["basis_pct"] == pytest.approx(2.0)
    assert contract["annualized_pct"] == pytest.approx(20.0, rel=1e-3)


# ─── VOL RISK PREMIUM ─────────────────────────────────
def test_parse_chart_closes_sorts_and_skips_bad_pairs():
    points = db.parse_chart_closes({"ticks": [2000, 1000, 3000], "close": [101.0, 100.0, "x"]})
    assert points == [{"timestamp": 1000, "close": 100.0}, {"timestamp": 2000, "close": 101.0}]


def test_realized_volatility_zero_for_constant_and_none_for_short():
    assert db.realized_volatility([100.0, 100.0, 100.0]) == pytest.approx(0.0)
    assert db.realized_volatility([100.0, 101.0]) is None
    closes = [100.0, 110.0, 100.0]
    expected = math.sqrt(math.log(1.1) ** 2 + math.log(100 / 110) ** 2) * math.sqrt(365) * 100
    assert db.realized_volatility(closes) == pytest.approx(expected)


def test_summarize_vrp_computes_points_and_ratio():
    dvol = [{"timestamp": index, "close": 60.0} for index in range(30)]
    dvol[-1]["close"] = 65.0
    prices = [{"timestamp": index, "close": 100.0 * (1.01 if index % 2 else 0.99) ** index} for index in range(31)]
    rv = db.realized_volatility([point["close"] for point in prices])
    summary = db.summarize_vrp(dvol, prices, days=30)
    assert summary["dvol_latest"] == pytest.approx(65.0)
    assert summary["realized_vol"] == pytest.approx(round(rv, 2))
    assert summary["vrp_points"] == pytest.approx(round(65.0 - rv, 2))
    assert summary["vrp_ratio"] == pytest.approx(round(65.0 / rv, 3))


def test_summarize_vrp_handles_missing_data():
    summary = db.summarize_vrp([], [], days=30)
    assert summary["dvol_latest"] is None
    assert summary["realized_vol"] is None
    assert summary["vrp_points"] is None


def test_cli_options_json(monkeypatch, capsys):
    expiry = NOW_MS + 30 * DAY_MS
    quotes = [quote("c50", expiry=expiry, strike=50_000, option_type="call", mark_iv=60.0)]
    monkeypatch.setattr(db, "fetch_options", lambda currency: quotes)
    assert db.main(["options", "--currency", "BTC", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["currency"] == "BTC"
    assert payload["expiries"][0]["atm_iv"] == pytest.approx(60.0)
