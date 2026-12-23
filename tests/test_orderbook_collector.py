from __future__ import annotations

import csv
import gzip
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import collect_orderbook as collector  # noqa: E402


def payload(bids, asks, update_id=123):
    return {"lastUpdateId": update_id, "bids": bids, "asks": asks}


def futures_payload(bids, asks, update_id=456):
    return {"e": "depthUpdate", "E": 1700000000123, "T": 1700000000120, "u": update_id, "b": bids, "a": asks}


def sample_payload(levels: int = 10, mid: float = 100.0):
    bids = [[str(mid - 1 - i), str(0.1 + i)] for i in range(levels)]
    asks = [[str(mid + 1 + i), str(0.2 + i)] for i in range(levels)]
    return payload(bids, asks)


def read_rows(path: Path) -> list[list[str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle))


def test_sampler_throttles_interval_and_writes_gzip_csv(tmp_path):
    sampler = collector.OrderbookSampler(
        tmp_path, ["BTCUSDT", "ETHUSDT"], interval_seconds=5.0, levels=10
    )
    t0 = 1_704_067_200_000  # 2024-01-01 00:00 UTC
    assert sampler.handle_message("BTCUSDT", sample_payload(), t0) is True
    assert sampler.handle_message("BTCUSDT", sample_payload(mid=101), t0 + 1_000) is False
    assert sampler.handle_message("ETHUSDT", sample_payload(mid=200), t0 + 500) is True
    assert sampler.handle_message("BTCUSDT", sample_payload(mid=102), t0 + 5_000) is True
    sampler.close()

    path = tmp_path / "BTCUSDT" / "2024-01-01.csv.gz"
    assert path.is_file()
    rows = read_rows(path)
    assert rows[0] == collector.depth_columns(10)
    assert len(rows) == 3
    assert rows[1][0] == str(t0)
    assert rows[1][1] == ""
    assert rows[1][3] == "123"
    assert float(rows[1][4]) == 99.0  # best bid
    assert float(rows[1][5]) == 0.1
    assert float(rows[1][4 + 20]) == 101.0  # best ask (after 10 bid levels)
    assert len(rows[1]) == 4 + 4 * 10
    assert (tmp_path / "ETHUSDT" / "2024-01-01.csv.gz").is_file()


def test_bids_and_asks_are_sorted_top_first(tmp_path):
    sampler = collector.OrderbookSampler(tmp_path, ["BTCUSDT"], interval_seconds=1.0, levels=5)
    data = payload(
        [["99", "1"], ["100", "2"], ["98", "3"]],
        [["103", "1"], ["101", "2"], ["102", "3"]],
    )
    assert sampler.handle_message("BTCUSDT", data, 1_700_000_000_000) is True
    sampler.close()
    row = read_rows(tmp_path / "BTCUSDT" / "2023-11-14.csv.gz")[1]
    assert [row[4], row[6], row[8]] == ["100", "99", "98"]
    assert [row[4 + 10], row[4 + 12], row[4 + 14]] == ["101", "102", "103"]
    # missing levels are padded with empty values
    assert row[10] == "" and row[4 + 16] == ""


def test_futures_payload_with_b_a_and_event_times(tmp_path):
    sampler = collector.OrderbookSampler(tmp_path, ["BTCUSDT"], interval_seconds=1.0, levels=10)
    data = futures_payload(
        [["99", "1"], ["100", "2"]],
        [["101", "1"], ["102", "2"]],
    )
    assert sampler.handle_message("BTCUSDT", data, 1_700_000_000_000) is True
    sampler.close()
    row = read_rows(tmp_path / "BTCUSDT" / "2023-11-14.csv.gz")[1]
    assert row[0] == "1700000000000"
    assert row[1] == "1700000000123"
    assert row[2] == "1700000000120"
    assert row[3] == "456"
    assert float(row[4]) == 100.0 and float(row[5]) == 2.0
    assert float(row[4 + 20]) == 101.0


def test_unknown_symbol_and_invalid_payload_are_ignored(tmp_path):
    sampler = collector.OrderbookSampler(tmp_path, ["BTCUSDT"])
    assert sampler.handle_message("ETHUSDT", sample_payload(), 1_700_000_000_000) is False
    assert sampler.handle_message("BTCUSDT", {"bids": [], "asks": []}, 1_700_000_000_000) is False
    assert sampler.handle_message("BTCUSDT", "not a dict", 1_700_000_000_000) is False
    sampler.close()


def test_day_boundary_rotates_files(tmp_path):
    sampler = collector.OrderbookSampler(tmp_path, ["BTCUSDT"], interval_seconds=1.0, levels=10)
    day1 = 1_704_067_199_000  # 2023-12-31 23:59:59 UTC
    day2 = 1_704_067_201_000  # 2024-01-01 00:00:01 UTC
    assert sampler.handle_message("BTCUSDT", sample_payload(), day1) is True
    assert sampler.handle_message("BTCUSDT", sample_payload(), day2) is True
    sampler.close()
    assert (tmp_path / "BTCUSDT" / "2023-12-31.csv.gz").is_file()
    assert (tmp_path / "BTCUSDT" / "2024-01-01.csv.gz").is_file()


def test_stream_url_lists_depth_streams():
    url = collector.stream_url(["BTCUSDT", "ETHUSDT"], levels=10)
    assert url.startswith("wss://fstream.binance.com/stream?streams=")
    assert "btcusdt@depth10@100ms" in url
    assert "ethusdt@depth10@100ms" in url
