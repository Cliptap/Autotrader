from __future__ import annotations

import gzip
from pathlib import Path

import pytest

from research.orderbook import (
    analyze_day,
    forward_returns,
    load_snapshots,
    snapshot_metrics,
    spearman,
)

HEADER = [
    "timestamp_ms", "event_time_ms", "transaction_time_ms", "last_update_id",
    "bid_px_0", "bid_qty_0", "bid_px_1", "bid_qty_1",
    "ask_px_0", "ask_qty_0", "ask_px_1", "ask_qty_1",
]


def write_rows(path: Path, rows: list[list[str]]) -> None:
    with gzip.open(path, "wt", encoding="utf-8", newline="") as handle:
        handle.write(",".join(HEADER) + "\n")
        for row in rows:
            handle.write(",".join(row) + "\n")


def test_loader_and_metrics():
    path = Path(__file__).with_name("_tmp_orderbook.csv.gz")
    write_rows(
        path,
        [
            ["1000", "999", "998", "1", "100", "2", "99", "1", "101", "1", "102", "1"],
            ["6000", "5999", "5998", "2", "100.5", "1", "100", "1", "101.5", "2", "102", "1"],
        ],
    )
    try:
        snaps = load_snapshots(path)
    finally:
        path.unlink(missing_ok=True)
    assert len(snaps) == 2
    metrics = snapshot_metrics(snaps[0])
    assert metrics["mid"] == pytest.approx(100.5)
    assert metrics["spread"] == pytest.approx(1.0)
    assert metrics["spread_bps"] == pytest.approx(1.0 / 100.5 * 10_000)
    assert metrics["depth_bid_usd"] == pytest.approx(100 * 2 + 99 * 1)
    assert metrics["depth_ask_usd"] == pytest.approx(101 * 1 + 102 * 1)
    assert metrics["imbalance"] == pytest.approx((299 - 203) / 502)
    assert metrics["crossed"] is False


def test_forward_returns_and_analysis():
    path = Path(__file__).with_name("_tmp_orderbook2.csv.gz")
    rows = []
    prices = [100.0, 100.2, 100.4, 100.6, 100.8]
    for index, mid in enumerate(prices):
        ts = 1000 + index * 5000
        rows.append(
            [str(ts), str(ts), str(ts), str(index + 1),
             f"{mid - 0.01}", "1", "", "", f"{mid + 0.01}", "1", "", ""]
        )
    write_rows(path, rows)
    try:
        snaps = load_snapshots(path)
    finally:
        path.unlink(missing_ok=True)
    result = analyze_day(snaps, horizons_ms=(5_000, 10_000))
    summary = result["summary"]
    assert summary["snapshots"] == 5
    assert summary["crossed"] == 0
    horizon = result["horizons"][5_000]
    assert horizon["n"] == 4
    assert horizon["ic_imbalance"] is not None


def test_forward_returns_skip_gaps_and_spearman():
    timestamps = [0, 5_000, 20_000, 30_000]
    mids = [100.0, 101.0, 102.0, 103.0]
    fwd = forward_returns(timestamps, mids, 5_000, tolerance_ms=1_000)
    assert fwd[0] == pytest.approx(0.01)
    assert fwd[1] is None  # next is 15s later, outside tolerance
    assert spearman([1, 2, 3, 4], [2, 4, 6, 8]) == pytest.approx(1.0)
    assert spearman([1, 2, 3], [3, 2, 1]) == pytest.approx(-1.0)
