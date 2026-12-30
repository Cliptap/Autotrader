#!/usr/bin/env python3
"""One-shot social startup scan with retroactive fill for offline gaps.

Run when Docker starts (no hourly loop):
1. Read last radar snapshot timestamp.
2. Fetch all integrated sources with a backfill budget sized to the offline gap.
3. Reconstruct missing UTC day-end snapshots with publication-time basis (`ts`)
   and mark them ``reconstructed: true``.
4. Append the current snapshot (publication-time basis `ts`) and write the
   latest radar report.

Caveat: one-shot scans with backfill use item publication time (`ts`) for
activity windows because the machine was offline when those items appeared.
They are retrospective estimates, not proof of historical fetchability;
`stored_at` remains stored on every item for stricter audits. Reconstructed
day-end snapshots are marked ``reconstructed: true``.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from social import providers, store
from social.radar import (
    append_snapshot,
    build_snapshot,
    load_feed_items,
    load_snapshots,
    missed_daily_snapshots,
    parse_time,
    scan_budget,
    stock_symbols_from_cache,
)

SOCIAL_DIR = ROOT / "data" / "social"
RADAR_DIR = ROOT / "data" / "social_radar"
SNAPSHOT_FILE = RADAR_DIR / "snapshots.jsonl"
REPORT_FILE = ROOT / ".opencode" / "knowledge" / "SOCIAL_RADAR.md"


def run_scan(now: datetime | None = None) -> dict:
    now = (now or datetime.now(UTC)).astimezone(UTC)
    snapshots = load_snapshots(SNAPSHOT_FILE)
    last_ts = parse_time(snapshots[-1].get("snapshot_ts")) if snapshots else None
    existing_reconstructed = {
        ts.date().isoformat()
        for item in snapshots
        if item.get("reconstructed")
        and (ts := parse_time(item.get("snapshot_ts"))) is not None
    }
    limit, backfill = scan_budget(last_ts, now)
    fetch_report = []
    for name, meta in providers.PROVIDERS.items():
        if meta.get("fetch") is None:
            continue
        try:
            items = providers.fetch_source(name, limit, backfill=backfill)
        except providers.ProviderError as exc:
            fetch_report.append({"source": name, "status": "error", "error": str(exc)})
            continue
        added = store.store_items(items)
        fetch_report.append(
            {
                "source": name,
                "status": "ok",
                "fetched": len(items),
                "added": added.get(name, 0),
            }
        )

    items = load_feed_items(SOCIAL_DIR)
    stock_symbols = stock_symbols_from_cache(SOCIAL_DIR)
    reconstructed = []
    for day_end in missed_daily_snapshots(last_ts, now, existing_reconstructed):
        snapshot = build_snapshot(
            items,
            snapshot_ts=day_end,
            stock_symbols=stock_symbols,
            time_basis="ts",
            reconstructed=True,
        )
        append_snapshot(SNAPSHOT_FILE, snapshot)
        reconstructed.append(snapshot["snapshot_ts"])

    current = build_snapshot(
        items,
        snapshot_ts=now,
        stock_symbols=stock_symbols,
        time_basis="ts",
        reconstructed=False,
    )
    append_snapshot(SNAPSHOT_FILE, current)

    from social_radar import render_report

    report = render_report(current, top=25)
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text(report, encoding="utf-8")
    return {
        "ts": now.isoformat(timespec="seconds"),
        "gap_from": last_ts.isoformat(timespec="seconds") if last_ts else None,
        "limit": limit,
        "backfill": backfill,
        "fetch": fetch_report,
        "reconstructed": reconstructed,
        "snapshot_ts": current["snapshot_ts"],
        "symbols": len(current["symbols"]),
    }


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    result = run_scan()
    print(
        f"social scan {result['ts']} · gap_from={result['gap_from']} · "
        f"limit={result['limit']} backfill={result['backfill']} · "
        f"reconstructed={len(result['reconstructed'])} · {result['symbols']} símbolos"
    )
    for row in result["fetch"]:
        if row["status"] == "ok":
            print(f"  {row['source']:<14} ok fetched={row['fetched']} added={row['added']}")
        else:
            print(f"  {row['source']:<14} error {row['error'][:100]}")
    for stamp in result["reconstructed"]:
        print(f"  snapshot reconstruido (ts): {stamp}")
    print(f"  snapshot actual: {result['snapshot_ts']}")
    print(f"  reporte: {REPORT_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
