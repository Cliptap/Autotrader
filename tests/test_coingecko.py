from __future__ import annotations

import io
import json
import urllib.error
import urllib.request

import pytest

import coingecko as cg


def raw_market(**overrides) -> dict:
    data = {
        "id": "bitcoin",
        "symbol": "btc",
        "name": "Bitcoin",
        "current_price": 50_000.0,
        "market_cap": 1_000_000.0,
        "market_cap_rank": 1,
        "total_volume": 50_000.0,
        "price_change_percentage_24h": 2.5,
        "price_change_percentage_7d_in_currency": 5.0,
        "price_change_percentage_30d_in_currency": -10.0,
        "circulating_supply": 19_000_000.0,
        "total_supply": 21_000_000.0,
        "max_supply": 21_000_000.0,
        "fully_diluted_valuation": 1_050_000.0,
        "last_updated": "2026-12-23T00:00:00Z",
    }
    data.update(overrides)
    return data


class FakeResponse:
    def __init__(self, payload, headers: dict | None = None):
        self._payload = payload
        self.headers = headers or {}

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


# ─── HTTP ─────────────────────────────────────────────
def test_get_json_sends_demo_key_header_when_configured(monkeypatch):
    seen_headers: list[dict] = []

    def fake_urlopen(request, timeout=30):
        seen_headers.append(dict(request.header_items()))
        return FakeResponse({"ok": True})

    monkeypatch.setenv(cg.API_KEY_ENV, "demo-key")
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert cg._get_json("/ping") == {"ok": True}
    headers = {key.lower(): value for key, value in seen_headers[0].items()}
    assert headers["x-cg-demo-api-key"] == "demo-key"


def test_get_json_rate_limit_error(monkeypatch):
    def fake_urlopen(request, timeout=30):
        raise urllib.error.HTTPError(
            request.full_url,
            429,
            "Too Many Requests",
            hdrs=None,
            fp=io.BytesIO(b'{"status":{"error_message":"rate limited"}}'),
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(cg.CoinGeckoError, match="rate limit"):
        cg._get_json("/ping", retries=0)


# ─── PARSING ──────────────────────────────────────────
def test_parse_market_maps_fields_and_ratio():
    parsed = cg.parse_market(raw_market())
    assert parsed["id"] == "bitcoin"
    assert parsed["symbol"] == "BTC"
    assert parsed["price"] == pytest.approx(50_000.0)
    assert parsed["market_cap"] == pytest.approx(1_000_000.0)
    assert parsed["volume_to_mcap"] == pytest.approx(0.05)
    assert parsed["change_24h_pct"] == pytest.approx(2.5)
    assert parsed["change_7d_pct"] == pytest.approx(5.0)
    assert parsed["change_30d_pct"] == pytest.approx(-10.0)


def test_parse_market_fallbacks_and_tolerates_broken_fields():
    parsed = cg.parse_market(
        {
            "id": "eth",
            "current_price": "n/a",
            "market_cap": None,
            "total_volume": 10.0,
            "price_change_percentage_24h_in_currency": -1.5,
        }
    )
    assert parsed["price"] is None
    assert parsed["market_cap"] is None
    assert parsed["volume_to_mcap"] is None
    assert parsed["change_24h_pct"] == pytest.approx(-1.5)
    assert parsed["change_7d_pct"] is None


def test_fetch_markets_ids_and_top_params(monkeypatch):
    calls: list[tuple[str, dict]] = []

    def fake_get(path, params=None, **kwargs):
        calls.append((path, dict(params or {})))
        return [
            raw_market(id="ethereum", symbol="eth", market_cap=500_000.0),
            raw_market(),
        ]

    monkeypatch.setattr(cg, "_get_json", fake_get)
    rows = cg.fetch_markets(ids="bitcoin,ethereum", vs_currency="eur")
    assert [row["id"] for row in rows] == ["bitcoin", "ethereum"]
    assert calls[0][0] == "/coins/markets"
    assert calls[0][1]["ids"] == "bitcoin,ethereum"
    assert calls[0][1]["vs_currency"] == "eur"
    assert calls[0][1]["price_change_percentage"] == "24h,7d,30d"

    cg.fetch_markets(top=3)
    assert calls[1][1]["order"] == "market_cap_desc"
    assert calls[1][1]["per_page"] == 3
    assert "ids" not in calls[1][1]


def test_parse_global_extracts_usd_and_top_dominance():
    payload = {
        "data": {
            "total_market_cap": {"usd": 2_000_000.0, "btc": 30_000.0},
            "total_volume": {"usd": 100_000.0},
            "market_cap_change_percentage_24h_usd": 1.25,
            "market_cap_percentage": {"eth": 10.0, "btc": 55.0, "sol": 2.0},
            "updated_at": 1_800_000_000,
        }
    }
    parsed = cg.parse_global(payload)
    assert parsed["total_market_cap_usd"] == pytest.approx(2_000_000.0)
    assert parsed["total_volume_usd"] == pytest.approx(100_000.0)
    assert parsed["volume_to_mcap"] == pytest.approx(0.05)
    assert parsed["market_cap_change_24h_pct"] == pytest.approx(1.25)
    assert list(parsed["dominance_pct"]) == ["btc", "eth", "sol"]
    assert parsed["dominance_pct"]["btc"] == pytest.approx(55.0)


# ─── CHART ────────────────────────────────────────────
def test_parse_chart_aligns_timestamps_and_missing_values():
    raw = {
        "prices": [[1000, 10.0], [2000, 12.0]],
        "market_caps": [[1000, 100.0], [2000, 120.0], [3000, 130.0]],
        "total_volumes": [[1000, 5.0], [2000, 6.0]],
    }
    series = cg.parse_chart(raw)
    assert [point["timestamp"] for point in series] == [1000, 2000, 3000]
    assert series[1] == {"timestamp": 2000, "price": 12.0, "market_cap": 120.0, "volume": 6.0}
    assert series[2]["price"] is None
    assert series[2]["volume"] is None


def test_downsample_keeps_endpoints_and_limit():
    series = [{"timestamp": index} for index in range(200)]
    sampled = cg.downsample(series, max_points=10)
    assert len(sampled) == 10
    assert sampled[0]["timestamp"] == 0
    assert sampled[-1]["timestamp"] == 199
    assert cg.downsample(series[:5], max_points=10) == series[:5]


def test_summarize_chart_computes_changes_and_range():
    series = [
        {"timestamp": 1, "price": 100.0, "market_cap": 1_000.0, "volume": 100.0},
        {"timestamp": 2, "price": 120.0, "market_cap": 1_200.0, "volume": 150.0},
        {"timestamp": 3, "price": 110.0, "market_cap": 1_100.0, "volume": 200.0},
    ]
    summary = cg.summarize_chart(series)
    assert summary["points"] == 3
    assert summary["latest_price"] == pytest.approx(110.0)
    assert summary["price_change_pct"] == pytest.approx(10.0)
    assert summary["market_cap_change_pct"] == pytest.approx(10.0)
    assert summary["volume_change_pct"] == pytest.approx(100.0)
    assert summary["volume_to_mcap"] == pytest.approx(200.0 / 1_100.0, rel=1e-5)
    assert summary["high_price"] == pytest.approx(120.0)
    assert summary["low_price"] == pytest.approx(100.0)


def test_summarize_chart_rejects_empty_series():
    with pytest.raises(ValueError):
        cg.summarize_chart([])


def test_cli_chart_json(monkeypatch, capsys):
    series = [{"timestamp": 1, "price": 10.0, "market_cap": 100.0, "volume": 5.0}]
    monkeypatch.setattr(cg, "fetch_chart", lambda coin_id, days=30, vs_currency="usd": series)
    assert cg.main(["chart", "--id", "bitcoin", "--days", "7", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["id"] == "bitcoin"
    assert payload["latest_price"] == pytest.approx(10.0)
