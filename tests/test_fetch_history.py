from __future__ import annotations

import io
import zipfile
from datetime import date
from pathlib import Path

import pytest

import fetch_history as fh


def zip_csv(text: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("data.csv", text)
    return buffer.getvalue()


KLINE_TEXT = """open_time,open,high,low,close,volume,close_time,quote_volume,trades,taker_buy_base,taker_buy_quote,ignore
1735689600000000,93000.0,93500.0,92800.0,93200.0,1200.5,1735693199999999,111900000.0,50000,600.2,55900000.0,0
1735693200000000,93200.0,93800.0,93100.0,93600.0,1300.0,1735696799999999,121600000.0,52000,650.0,60800000.0,0
"""


# ─── symbols and dates ────────────────────────────────
def test_normalize_symbol_adds_usdt():
    assert fh.normalize_symbol("BTC") == "BTCUSDT"
    assert fh.normalize_symbol("eth/usdt") == "ETHUSDT"
    assert fh.normalize_symbol("SOLUSDT") == "SOLUSDT"


def test_month_range_inclusive():
    assert fh.month_range("2025-11", "2026-02") == ["2025-11", "2025-12", "2026-01", "2026-02"]


def test_days_of_month_excludes_today_and_future():
    assert fh.days_of_month("2026-12", until=date(2026, 12, 4)) == [
        "2026-12-01",
        "2026-12-02",
        "2026-12-03",
    ]


def test_days_of_month_handles_february():
    days = fh.days_of_month("2024-02", until=date(2024, 3, 1))
    assert days[0] == "2024-02-01" and days[-1] == "2024-02-29" and len(days) == 29


# ─── urls ─────────────────────────────────────────────
def test_klines_urls():
    assert fh.klines_url("BTCUSDT", "1h", "2024-01") == (
        "https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-2024-01.zip"
    )
    assert fh.klines_url("BTCUSDT", "1d", "2026-12-01", kind="daily") == (
        "https://data.binance.vision/data/spot/daily/klines/BTCUSDT/1d/BTCUSDT-1d-2026-12-01.zip"
    )
    assert fh.klines_url("BTCUSDT", "1d", "2026-11", market="perp") == (
        "https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-2026-11.zip"
    )


def test_funding_url():
    assert fh.funding_url("BTCUSDT", "2024-01") == (
        "https://data.binance.vision/data/futures/um/monthly/fundingRate/BTCUSDT/"
        "BTCUSDT-fundingRate-2024-01.zip"
    )


# ─── timestamps ───────────────────────────────────────
def test_normalize_ts_handles_seconds_ms_and_microseconds():
    assert fh.normalize_ts(1700000000) == 1700000000000
    assert fh.normalize_ts(1700000000000) == 1700000000000
    assert fh.normalize_ts(1735689600000000) == 1735689600000


def test_iso_ms():
    assert fh.iso_ms(1735689600000) == "2025-01-01T00:00:00+00:00"


# ─── parsing ──────────────────────────────────────────
def test_parse_kline_csv_sets_available_at_to_close_time():
    rows = fh.parse_kline_csv(zip_csv(KLINE_TEXT))
    assert len(rows) == 2
    first = rows[0]
    assert first[0] == 1735689600000
    assert first[1] == 1735693199999
    assert first[2] == "93000.0"
    assert first[5] == "93200.0"
    assert first[7] == 1735693199999


def test_parse_kline_csv_without_header():
    text = "1735689600000,93000,93500,92800,93200,1200,1735693199999,111900,50000,600,55900,0\n"
    rows = fh.parse_kline_csv(zip_csv(text))
    assert len(rows) == 1
    assert rows[0][0] == 1735689600000


def test_parse_funding_csv():
    text = "calc_time,funding_interval_hours,last_funding_rate\n1735689600000,8,0.0001\n"
    rows = fh.parse_funding_csv(zip_csv(text))
    assert rows == [[1735689600000, "8", "0.0001"]]


def test_parse_fng_json_sorts_rows():
    raw = b'{"data":[{"value":"14","value_classification":"Extreme Fear","timestamp":"1797811200"},{"value":"20","value_classification":"Fear","timestamp":"1797724800"}]}'
    rows = fh.parse_fng_json(raw)
    assert rows[0][0] < rows[1][0]
    assert rows[0][1] == 20 and rows[1][1] == 14


# ─── checksums and merge ──────────────────────────────
def test_verify_checksum():
    data = b"hello"
    good = f"{fh.sha256_hex(data)}  file.zip\n"
    assert fh.verify_checksum(data, good)
    assert not fh.verify_checksum(data, "0" * 64 + "  file.zip\n")
    assert not fh.verify_checksum(data, "")


def test_merge_rows_deduplicates_and_sorts():
    existing = [[200, "b"], [100, "a"]]
    new = [[300, "c"], [200, "b2"]]
    merged = fh.merge_rows(existing, new)
    assert [row[0] for row in merged] == [100, 200, 300]
    assert merged[1][1] == "b2"


# ─── download flow (no network) ───────────────────────
def test_seed_periods_from_rows(tmp_path):
    from datetime import datetime, timezone

    def ms(text: str) -> int:
        return int(datetime.fromisoformat(text).replace(tzinfo=timezone.utc).timestamp() * 1000)

    manifest = fh.Manifest(tmp_path / "manifest.json")
    rows = [[ms("2025-01-15T00:00:00")], [ms("2025-02-10T00:00:00")]]
    assert fh.seed_periods_from_rows(manifest, "k", rows, "2026-12") == 2
    assert manifest.processed("k", "2025-01") and manifest.processed("k", "2025-02")

    manifest2 = fh.Manifest(tmp_path / "manifest2.json")
    current = [[ms("2026-12-05T00:00:00")]]
    fh.seed_periods_from_rows(manifest2, "k", current, "2026-12")
    assert manifest2.processed("k", "2026-12-05")
    assert not manifest2.processed("k", "2026-12")


def test_fetch_klines_falls_back_to_daily_and_is_idempotent(tmp_path, monkeypatch):
    daily_zip = zip_csv(KLINE_TEXT)
    daily_url = fh.klines_url("BTCUSDT", "1h", "2026-12-01", kind="daily")
    monthly_url = fh.klines_url("BTCUSDT", "1h", "2026-12")
    calls: list[str] = []

    def fake_fetch(url: str, timeout: int = 60):
        calls.append(url)
        if url == daily_url:
            return daily_zip
        if url == daily_url + ".CHECKSUM":
            return f"{fh.sha256_hex(daily_zip)}  file.zip\n".encode()
        return None

    monkeypatch.setattr(fh, "fetch", fake_fetch)
    monkeypatch.setattr(fh, "days_of_month", lambda month, until=None: ["2026-12-01"])

    out = tmp_path
    manifest = fh.Manifest(out / "manifest.json")
    added = fh.fetch_klines(out, manifest, "BTCUSDT", "1h", ["2026-12"], refresh=False)
    manifest.save()

    assert added == 2
    assert manifest.processed("klines/spot/BTCUSDT/1h.csv", "2026-12-01")
    csv_path = out / "klines" / "spot" / "BTCUSDT" / "1h.csv"
    assert csv_path.is_file()
    assert len(fh.read_csv_rows(csv_path)) == 2
    assert manifest.dataset("klines/spot/BTCUSDT/1h.csv")["rows"] == 2

    calls.clear()
    added_again = fh.fetch_klines(out, manifest, "BTCUSDT", "1h", ["2026-12"], refresh=False)
    assert added_again == 0
    # The daily file is not fetched again; the monthly URL is probed once in
    # case the monthly archive became available since the last run.
    assert daily_url not in calls
    assert monthly_url in calls
    assert len(fh.read_csv_rows(csv_path)) == 2


def test_checksum_mismatch_skips_the_period(tmp_path, monkeypatch):
    bad_zip = zip_csv(KLINE_TEXT)
    monthly_url = fh.klines_url("BTCUSDT", "1h", "2026-01")

    def fake_fetch(url: str, timeout: int = 60):
        if url == monthly_url:
            return bad_zip
        if url == monthly_url + ".CHECKSUM":
            return b"0" * 64 + b"  file.zip\n"
        return None

    monkeypatch.setattr(fh, "fetch", fake_fetch)
    manifest = fh.Manifest(tmp_path / "manifest.json")
    added = fh.fetch_klines(tmp_path, manifest, "BTCUSDT", "1h", ["2026-01"])
    assert added == 0
    assert not manifest.processed("klines/spot/BTCUSDT/1h.csv", "2026-01")
    assert fh.read_csv_rows(tmp_path / "klines" / "spot" / "BTCUSDT" / "1h.csv") == []


def test_network_error_does_not_trigger_daily_fallback(tmp_path, monkeypatch):
    monthly_url = fh.klines_url("BTCUSDT", "1h", "2026-01")
    daily_url = fh.klines_url("BTCUSDT", "1h", "2026-01-01", kind="daily")
    calls: list[str] = []

    def fake_fetch(url: str, timeout: int = 60):
        calls.append(url)
        if url == monthly_url:
            raise fh.FetchError("timeout simulado")
        return None

    monkeypatch.setattr(fh, "fetch", fake_fetch)
    monkeypatch.setattr(fh, "days_of_month", lambda month, until=None: ["2026-01-01"])
    manifest = fh.Manifest(tmp_path / "manifest.json")
    added = fh.fetch_klines(tmp_path, manifest, "BTCUSDT", "1h", ["2026-01"])
    assert added == 0
    assert daily_url not in calls
    assert not manifest.processed("klines/spot/BTCUSDT/1h.csv", "2026-01")


def test_fetch_fng_merges_existing(tmp_path, monkeypatch):
    raw = b'{"data":[{"value":"14","value_classification":"Extreme Fear","timestamp":"1797811200"}]}'
    monkeypatch.setattr(fh, "fetch", lambda url, timeout=60: raw)
    out = tmp_path
    fh.write_csv_rows(out / "fng.csv", fh.FNG_HEADER, [[1797724800000, "20", "Fear"]])
    manifest = fh.Manifest(out / "manifest.json")
    total = fh.fetch_fng(out, manifest)
    assert total == 2
    rows = fh.read_csv_rows(out / "fng.csv")
    assert len(rows) == 2
