"""JSONL storage per feed source, deduplicated by item_id."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from social.models import FeedItem

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = ROOT / "data" / "social"


def _path(source: str, directory: Path | None = None) -> Path:
    return Path(directory or DEFAULT_DIR) / f"{source}.jsonl"


def load_items(source: str, directory: Path | None = None, limit: int | None = None) -> list[dict[str, Any]]:
    path = _path(source, directory)
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows[-limit:] if limit else rows


def store_items(items: list[FeedItem], directory: Path | None = None) -> dict[str, int]:
    by_source: dict[str, list[FeedItem]] = defaultdict(list)
    for item in items:
        by_source[item.source].append(item)
    added: dict[str, int] = {}
    for source, group in by_source.items():
        path = _path(source, directory)
        path.parent.mkdir(parents=True, exist_ok=True)
        existing = load_items(source, directory)
        seen = {row.get("item_id") for row in existing}
        new_items = [item for item in group if item.item_id not in seen]
        if new_items:
            with path.open("a", encoding="utf-8") as handle:
                for item in new_items:
                    row = item.to_dict()
                    row["stored_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                    seen.add(item.item_id)
        added[source] = len(new_items)
    return added


def summary(directory: Path | None = None) -> dict[str, dict[str, Any]]:
    root = Path(directory or DEFAULT_DIR)
    out: dict[str, dict[str, Any]] = {}
    if not root.is_dir():
        return out
    for path in sorted(root.glob("*.jsonl")):
        rows = load_items(path.stem, directory)
        kinds: dict[str, int] = defaultdict(int)
        authors: dict[str, int] = defaultdict(int)
        symbols: dict[str, int] = defaultdict(int)
        last_ts = None
        for row in rows:
            kinds[str(row.get("kind"))] += 1
            if row.get("author"):
                authors[str(row["author"])] += 1
            for symbol in row.get("symbols") or []:
                symbols[str(symbol)] += 1
            ts = row.get("ts")
            if ts and (last_ts is None or str(ts) > str(last_ts)):
                last_ts = ts
        out[path.stem] = {
            "items": len(rows),
            "kinds": dict(kinds),
            "top_authors": sorted(authors.items(), key=lambda kv: -kv[1])[:3],
            "top_symbols": sorted(symbols.items(), key=lambda kv: -kv[1])[:5],
            "last_ts": last_ts,
        }
    return out
