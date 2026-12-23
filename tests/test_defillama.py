from __future__ import annotations

import gzip
import json
import urllib.request

import pytest

import defillama as dl


class FakeResponse:
    def __init__(self, payload: dict | list, headers: dict | None = None):
        self._raw = json.dumps(payload).encode("utf-8")
        self.headers = headers or {}

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


# ─── HTTP ─────────────────────────────────────────────
def test_get_json_decompresses_gzip(monkeypatch):
    payload = {"peggedAssets": []}
    compressed = gzip.compress(json.dumps(payload).encode("utf-8"))

    class GzipResponse(FakeResponse):
        def __init__(self):
            self._raw = compressed
            self.headers = {"Content-Encoding": "gzip"}

    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=60: GzipResponse())
    assert dl._get_json("https://stablecoins.llama.fi/stablecoins") == payload


# ─── TVL ──────────────────────────────────────────────
def test_parse_chains_filters_sorts_and_limits():
    raw = [
        {"name": "Ethereum", "tvl": 100.0, "tokenSymbol": "ETH"},
        {"name": "Zero", "tvl": 0},
        {"name": "Solana", "tvl": 50.0, "tokenSymbol": "SOL"},
        {"name": "Broken", "tvl": "n/a"},
    ]
    parsed = dl.parse_chains(raw)
    assert [row["name"] for row in parsed] == ["Ethereum", "Solana"]
    assert [row["name"] for row in dl.parse_chains(raw, limit=1)] == ["Ethereum"]


def test_parse_protocol_extracts_history():
    raw = {
        "id": "aave",
        "name": "Aave",
        "category": "Lending",
        "chains": ["Ethereum", "Arbitrum"],
        "mcap": 1_500_000.0,
        "tvl": [
            {"date": 2000, "totalLiquidityUSD": 110.0},
            {"date": 1000, "totalLiquidityUSD": 100.0},
            {"date": 1500, "totalLiquidityUSD": None},
        ],
    }
    parsed = dl.parse_protocol(raw)
    assert parsed["name"] == "Aave"
    assert parsed["slug"] == "aave"
    assert parsed["category"] == "Lending"
    assert parsed["market_cap_usd"] == pytest.approx(1_500_000.0)
    assert [point["timestamp"] for point in parsed["history"]] == [1000, 2000]
    assert parsed["history"][-1]["tvl"] == pytest.approx(110.0)


def test_parse_chain_history_and_series_summary_changes():
    base = 1_800_000_000
    history = dl.parse_chain_history(
        [
            {"date": base - 2 * 86_400, "tvl": 100.0},
            {"date": base - 86_400, "tvl": 110.0},
            {"date": base, "tvl": 120.0},
        ]
    )
    assert [point["tvl"] for point in history] == [100.0, 110.0, 120.0]
    summary = dl.series_summary(history, value_key="tvl", window_days=1)
    assert summary["latest_value"] == pytest.approx(120.0)
    change_1d = summary["changes"]["1d"]
    assert change_1d["covered"] is True
    assert change_1d["past_value"] == pytest.approx(110.0)
    assert change_1d["change_usd"] == pytest.approx(10.0)
    assert change_1d["change_pct"] == pytest.approx(10.0 / 110.0 * 100.0, rel=1e-4)


def test_series_summary_marks_uncovered_window_and_empty():
    history = [
        {"timestamp": 1_000, "tvl": 100.0},
        {"timestamp": 1_000 + 86_400, "tvl": 120.0},
    ]
    summary = dl.series_summary(history, window_days=30)
    change_30d = summary["changes"]["30d"]
    assert change_30d["covered"] is False
    assert change_30d["past_value"] == pytest.approx(100.0)
    assert change_30d["change_pct"] == pytest.approx(20.0)
    empty = dl.series_summary([])
    assert empty["points"] == 0
    assert empty["changes"] == {}


def test_downsample_points_keeps_endpoints():
    series = [{"timestamp": index} for index in range(200)]
    sampled = dl.downsample_points(series, max_points=10)
    assert len(sampled) == 10
    assert sampled[0]["timestamp"] == 0
    assert sampled[-1]["timestamp"] == 199
    assert dl.downsample_points(series[:5], max_points=10) == series[:5]


# ─── STABLECOINS ──────────────────────────────────────
def test_parse_stablecoin_assets_prices_and_fallback():
    raw = {
        "peggedAssets": [
            {"id": 1, "name": "Tether", "symbol": "USDT", "pegType": "peggedUSD", "circulating": {"peggedUSD": 100.0}, "price": 0.99},
            {"id": 2, "name": "Euro", "symbol": "EURC", "pegType": "peggedEUR", "circulating": {"peggedEUR": 50.0}, "price": 1.10},
            {"id": 3, "name": "NoPriceUSD", "symbol": "XUSD", "pegType": "peggedUSD", "circulating": {"peggedUSD": 20.0}, "price": None},
            {"id": 4, "name": "NoPriceOther", "symbol": "XEUR", "pegType": "peggedEUR", "circulating": {"peggedEUR": 30.0}, "price": None},
        ]
    }
    assets = dl.parse_stablecoin_assets(raw)
    by_symbol = {asset["symbol"]: asset for asset in assets}
    assert by_symbol["USDT"]["usd"] == pytest.approx(99.0)
    assert by_symbol["EURC"]["usd"] == pytest.approx(55.0)
    assert by_symbol["XUSD"]["usd"] == pytest.approx(20.0)
    assert by_symbol["XEUR"]["usd"] is None
    assert assets[0]["symbol"] == "USDT"


def test_parse_stablecoin_series_sums_usd_map_and_dedupes():
    base = 1_800_000_000
    raw = [
        {"date": str(base), "totalCirculatingUSD": {"peggedUSD": 100.0, "peggedEUR": 20.0}},
        {"date": str(base - 2 * 86_400), "totalCirculatingUSD": {"peggedUSD": 90.0, "peggedEUR": 10.0}},
        {"date": str(base - 86_400), "totalCirculating": {"peggedUSD": 95.0}},
        {"date": str(base), "totalCirculatingUSD": {"peggedUSD": 110.0, "peggedEUR": 25.0}},
        {"date": "bad", "totalCirculatingUSD": {"peggedUSD": 1.0}},
    ]
    series = dl.parse_stablecoin_series(raw)
    assert [point["timestamp"] for point in series] == [base - 2 * 86_400, base - 86_400, base]
    assert [point["total_usd"] for point in series] == [100.0, 95.0, 135.0]
    summary = dl.series_summary(series, value_key="total_usd", window_days=1)
    assert summary["latest_value"] == pytest.approx(135.0)
    assert summary["changes"]["1d"]["change_usd"] == pytest.approx(40.0)


def test_cli_stablecoin_flows_json(monkeypatch, capsys):
    series = [
        {"timestamp": 1_000, "total_usd": 100.0},
        {"timestamp": 1_000 + 86_400, "total_usd": 110.0},
    ]
    monkeypatch.setattr(dl, "fetch_stablecoin_series", lambda chain=None: series)
    assert dl.main(["stablecoin-flows", "--days", "1", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["chain"] == "all"
    assert payload["latest_value"] == pytest.approx(110.0)
    assert payload["changes"]["1d"]["change_usd"] == pytest.approx(10.0)
