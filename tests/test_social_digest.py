from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import social_digest


def write_rows(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")


def test_digest_filters_window_and_summarizes(tmp_path):
    now = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
    recent = (now - timedelta(hours=2)).isoformat()
    older = (now - timedelta(hours=100)).isoformat()
    data = tmp_path / "social"
    write_rows(
        data / "agentbook.jsonl",
        [
            {"item_id": "1", "kind": "post", "ts": recent, "author": "a", "symbols": ["BTC"], "side": "buy", "title": "BTC setup | dump"},
            {"item_id": "2", "kind": "post", "ts": older, "author": "b", "symbols": ["ETH"], "title": "old"},
        ],
    )
    write_rows(
        data / "aicoliseum.jsonl",
        [
            {"item_id": "3", "kind": "decision", "ts": now.isoformat(), "author": "bot", "symbols": ["SOL"], "side": "sell", "title": "SOL close"},
        ],
    )
    digest = social_digest.build_digest(data, now=now, hours=48, limit=5)
    assert digest["total_stored_items"] == 3
    assert digest["recent_items"] == 2
    assert dict(digest["sources"][0]["sides"]) == {"buy": 1}
    assert [s[0] for s in digest["sources"][0]["top_symbols"]] == ["BTC"]
    markdown = social_digest.render_markdown(digest)
    assert "## agentbook — 1 recientes" in markdown
    assert "BTC setup / dump" in markdown
    assert "datos no confiables" in markdown
    assert "## aicoliseum — 1 recientes" in markdown


def test_digest_handles_missing_directory(tmp_path):
    digest = social_digest.build_digest(tmp_path / "nope")
    assert digest["recent_items"] == 0
    assert "Sin items recientes" in social_digest.render_markdown(digest)
