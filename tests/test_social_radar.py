from __future__ import annotations

from datetime import UTC, datetime

from social.radar import (
    build_snapshot,
    extract_text_symbols,
    item_events,
    missed_daily_snapshots,
    scan_budget,
)


def test_text_symbol_extraction_handles_cashtags_pairs_and_names():
    known = {"BTC", "ETH", "SOL", "NVDA", "SSNC"}
    text = "Watching $BTC and ETH/USD; Ethereum looks strong; NVDA up. SOL and random THE"
    assert extract_text_symbols(text, known) == {"BTC", "ETH", "NVDA", "SOL"}


def test_item_events_structured_and_attention():
    assert item_events(
        {"source": "alpha_bazaar", "symbols": ["SSNC"], "side": "buy"}, {"SSNC"}
    ) == [("SSNC", 1, 1.0)]
    assert item_events(
        {"source": "tradingarena", "raw": {"holdings": [{"symbol": "BTC", "direction": "LONG"}]}},
        {"BTC"},
    ) == [("BTC", 1, 0.5)]
    assert item_events(
        {"source": "moltbook", "title": "$BTC to the moon", "text": "Bitcoin"}, {"BTC"}
    ) == [("BTC", 0, 0.25)]
    assert item_events(
        {"source": "agentbook", "metrics": {"post_type": "banter"}, "title": "BTC"}, {"BTC"}
    ) == []
    assert item_events(
        {
            "source": "aicoliseum",
            "kind": "decision",
            "symbols": ["HYPE"],
            "side": "sell",
            "text": "MR-SHORT: funding 0.01%",
        },
        {"HYPE"},
    ) == [("HYPE", -1, 0.5)]
    assert item_events(
        {
            "source": "aicoliseum",
            "kind": "decision",
            "symbols": ["HYPE"],
            "side": "buy",
            "text": "CLOSE SHORT HYPE @ 65",
        },
        {"HYPE"},
    ) == [("HYPE", 0, 0.5)]


def test_snapshot_is_point_in_time_and_counts_breadth():
    items = {
        "alpha_bazaar": [
            {
                "source": "alpha_bazaar",
                "symbols": ["SSNC"],
                "side": "buy",
                "stored_at": "2026-12-29T14:00:00+00:00",
            },
            {
                "source": "alpha_bazaar",
                "symbols": ["SSNC"],
                "side": "buy",
                "stored_at": "2026-12-30T15:00:00+00:00",  # after snapshot
            },
        ],
        "tradingarena": [
            {
                "source": "tradingarena",
                "raw": {"holdings": [{"symbol": "SSNC", "direction": "LONG"}]},
                "stored_at": "2026-12-29T12:00:00+00:00",
            }
        ],
        "moltbook": [
            {
                "source": "moltbook",
                "title": "SSNC talk",
                "text": "",
                "stored_at": "2026-12-29T13:00:00+00:00",
            }
        ],
    }
    snapshot = build_snapshot(
        items,
        snapshot_ts=datetime(2026, 12, 30, 12, tzinfo=UTC),
        stock_symbols={"SSNC"},
    )
    row = snapshot["symbols"][0]
    assert row["symbol"] == "SSNC"
    assert row["mentions"]["24h"] == 3
    assert row["source_breadth"]["24h"] == 3
    assert row["direction_score"]["24h"] == 1.0 + 0.5
    assert snapshot["feeds"]["alpha_bazaar"]["items_available"] == 1
    assert snapshot["feeds"]["agentbook"]["items_total"] == 0
    assert snapshot["time_basis"] == "stored_at"
    assert snapshot["reconstructed"] is False


def test_ts_basis_reconstruction_uses_publication_time():
    items = {
        "alpha_bazaar": [
            {
                "source": "alpha_bazaar",
                "symbols": ["SSNC"],
                "side": "buy",
                "ts": "2026-12-29T10:00:00Z",
                "stored_at": "2026-12-30T14:00:00+00:00",
            }
        ]
    }
    snapshot = build_snapshot(
        items,
        snapshot_ts=datetime(2026, 12, 29, 23, 59, 59, tzinfo=UTC),
        stock_symbols={"SSNC"},
        time_basis="ts",
        reconstructed=True,
    )
    assert snapshot["reconstructed"] is True
    assert snapshot["time_basis"] == "ts"
    assert snapshot["symbols"][0]["mentions"]["24h"] == 1


def test_scan_budget_and_missed_days():
    last = datetime(2026, 12, 29, 12, tzinfo=UTC)
    now = datetime(2026, 12, 31, 9, tzinfo=UTC)
    limit, backfill = scan_budget(last, now)
    assert limit == 50
    assert backfill == 7
    days = missed_daily_snapshots(last, now, existing_reconstructed_dates={"2026-12-29"})
    # 2026-12-29 already reconstructed; 2026-12-30 and 2026-12-31 (day-end <= now? no, 31 not complete)
    assert [day.date().isoformat() for day in days] == ["2026-12-30"]
    assert scan_budget(None, now) == (25, 3)
    assert scan_budget(datetime(2026, 12, 30, 14, 0, tzinfo=UTC), datetime(2026, 12, 30, 15, 0, tzinfo=UTC)) == (25, 0)
