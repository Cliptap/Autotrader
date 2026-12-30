"""Order-book capture loader and descriptive microstructure metrics (P10.4).

Reads the sampled top-10 depth CSVs written by scripts/collect_orderbook.py.
This module is descriptive/feasibility only: no strategy is defined here.
"""

from __future__ import annotations

import bisect
import csv
import gzip
import math
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

DEFAULT_HORIZONS_MS = (5_000, 30_000, 60_000, 300_000)


@dataclass
class OrderbookSnapshot:
    timestamp_ms: int
    event_time_ms: int | None
    bids: list[tuple[float, float]]
    asks: list[tuple[float, float]]


def load_snapshots(path: str | Path) -> list[OrderbookSnapshot]:
    """Read one sampled day file; malformed/empty rows are skipped."""
    source = Path(path)
    out: list[OrderbookSnapshot] = []
    with gzip.open(source, "rt", encoding="utf-8", errors="ignore", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            try:
                ts = int(float(row["timestamp_ms"]))
            except (KeyError, TypeError, ValueError):
                continue
            bids: list[tuple[float, float]] = []
            asks: list[tuple[float, float]] = []
            for index in range(10):
                for side, target in (("bid", bids), ("ask", asks)):
                    px_raw = row.get(f"{side}_px_{index}")
                    qty_raw = row.get(f"{side}_qty_{index}")
                    if not px_raw or not qty_raw:
                        continue
                    try:
                        px = float(px_raw)
                        qty = float(qty_raw)
                    except (TypeError, ValueError):
                        continue
                    if px > 0 and qty > 0:
                        target.append((px, qty))
            if not bids or not asks:
                continue
            bids.sort(key=lambda item: -item[0])
            asks.sort(key=lambda item: item[0])
            event_raw = row.get("event_time_ms")
            try:
                event = int(float(event_raw)) if event_raw else None
            except (TypeError, ValueError):
                event = None
            out.append(OrderbookSnapshot(ts, event, bids, asks))
    out.sort(key=lambda snap: snap.timestamp_ms)
    return out


def snapshot_metrics(snap: OrderbookSnapshot) -> dict:
    best_bid = snap.bids[0][0]
    best_ask = snap.asks[0][0]
    mid = (best_bid + best_ask) / 2.0
    spread = best_ask - best_bid
    bid_depth = sum(px * qty for px, qty in snap.bids)
    ask_depth = sum(px * qty for px, qty in snap.asks)
    total = bid_depth + ask_depth
    imbalance = (bid_depth - ask_depth) / total if total > 0 else 0.0
    top_bid = snap.bids[0][0] * snap.bids[0][1]
    top_ask = snap.asks[0][0] * snap.asks[0][1]
    top_total = top_bid + top_ask
    top_imbalance = (top_bid - top_ask) / top_total if top_total > 0 else 0.0
    return {
        "best_bid": best_bid,
        "best_ask": best_ask,
        "mid": mid,
        "spread": spread,
        "spread_bps": spread / mid * 10_000.0 if mid > 0 else float("nan"),
        "depth_bid_usd": bid_depth,
        "depth_ask_usd": ask_depth,
        "depth_total_usd": total,
        "imbalance": imbalance,
        "top_imbalance": top_imbalance,
        "crossed": best_bid >= best_ask,
    }


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return ordered[lo]
    return ordered[lo] * (hi - pos) + ordered[hi] * (pos - lo)


def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) != len(ys) or len(xs) < 3:
        return None
    rx = _ranks(xs)
    ry = _ranks(ys)
    mx = sum(rx) / len(rx)
    my = sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    dx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    dy = math.sqrt(sum((b - my) ** 2 for b in ry))
    if dx <= 0 or dy <= 0:
        return None
    return num / (dx * dy)


def forward_returns(
    timestamps: list[int],
    mids: list[float],
    horizon_ms: int,
    tolerance_ms: int = 5_000,
) -> list[float | None]:
    out: list[float | None] = []
    for index, (ts, mid) in enumerate(zip(timestamps, mids)):
        target = ts + horizon_ms
        j = bisect.bisect_left(timestamps, target, lo=index + 1)
        if j >= len(timestamps) or timestamps[j] - target > tolerance_ms or mid <= 0:
            out.append(None)
        else:
            out.append(mids[j] / mid - 1.0)
    return out


def analyze_day(snapshots: list[OrderbookSnapshot], horizons_ms: tuple[int, ...] = DEFAULT_HORIZONS_MS) -> dict:
    valid = [snap for snap in snapshots if snap.bids and snap.asks]
    metrics = [snapshot_metrics(snap) for snap in valid]
    valid_pairs = [
        (snap, metric)
        for snap, metric in zip(valid, metrics)
        if metric["mid"] > 0 and metric["spread"] > 0 and not metric["crossed"]
    ]
    timestamps = [snap.timestamp_ms for snap, _ in valid_pairs]
    mids = [metric["mid"] for _, metric in valid_pairs]
    imbalances = [metric["imbalance"] for _, metric in valid_pairs]
    top_imbalances = [metric["top_imbalance"] for _, metric in valid_pairs]
    gaps = [b - a for a, b in pairwise(timestamps) if b > a]
    summary = {
        "snapshots": len(valid),
        "valid_snapshots": len(valid_pairs),
        "crossed": sum(1 for m in metrics if m["crossed"]),
        "median_gap_ms": _percentile([float(g) for g in gaps], 0.5),
        "p95_gap_ms": _percentile([float(g) for g in gaps], 0.95),
        "median_spread_bps": _percentile([m["spread_bps"] for _, m in valid_pairs], 0.5),
        "p95_spread_bps": _percentile([m["spread_bps"] for _, m in valid_pairs], 0.95),
        "median_depth_usd": _percentile([m["depth_total_usd"] for _, m in valid_pairs], 0.5),
        "mean_imbalance": sum(imbalances) / len(imbalances) if imbalances else None,
    }
    by_horizon: dict[int, dict] = {}
    for horizon in horizons_ms:
        fwd = forward_returns(timestamps, mids, horizon)
        pairs = [
            (imbalance, top_imbalance, ret)
            for imbalance, top_imbalance, ret in zip(imbalances, top_imbalances, fwd)
            if ret is not None
        ]
        if len(pairs) < 3:
            by_horizon[horizon] = {"n": len(pairs), "ic_imbalance": None, "ic_top_imbalance": None}
            continue
        by_horizon[horizon] = {
            "n": len(pairs),
            "ic_imbalance": spearman([p[0] for p in pairs], [p[2] for p in pairs]),
            "ic_top_imbalance": spearman([p[1] for p in pairs], [p[2] for p in pairs]),
            "mean_abs_return_bps": sum(abs(p[2]) for p in pairs) / len(pairs) * 10_000.0,
        }
    return {"summary": summary, "horizons": by_horizon}


def analyze_orderbook_dir(
    data_dir: str | Path,
    symbols: tuple[str, ...] = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"),
    horizons_ms: tuple[int, ...] = DEFAULT_HORIZONS_MS,
) -> dict:
    root = Path(data_dir)
    result: dict = {"data_dir": str(root), "symbols": {}, "horizons_ms": list(horizons_ms)}
    for symbol in symbols:
        files = sorted((root / symbol).glob("*.csv.gz"))
        days: dict[str, dict] = {}
        for path in files:
            snapshots = load_snapshots(path)
            if not snapshots:
                continue
            days[path.name.replace(".csv.gz", "")] = analyze_day(snapshots, horizons_ms)
        aggregated_horizons: dict[str, dict] = {}
        for horizon in horizons_ms:
            ics = []
            top_ics = []
            ns = []
            abs_returns = []
            for day in days.values():
                row = day["horizons"].get(horizon, {})
                if row.get("ic_imbalance") is not None:
                    ics.append(row["ic_imbalance"])
                if row.get("ic_top_imbalance") is not None:
                    top_ics.append(row["ic_top_imbalance"])
                if row.get("mean_abs_return_bps") is not None:
                    abs_returns.append(row["mean_abs_return_bps"])
                ns.append(row.get("n", 0))
            aggregated_horizons[str(horizon)] = {
                "n": sum(ns),
                "mean_ic": sum(ics) / len(ics) if ics else None,
                "mean_top_ic": sum(top_ics) / len(top_ics) if top_ics else None,
                "mean_abs_return_bps": sum(abs_returns) / len(abs_returns) if abs_returns else None,
                "days": len(days),
            }
        result["symbols"][symbol] = {
            "files": len(files),
            "days": days,
            "horizons": aggregated_horizons,
        }
    return result
