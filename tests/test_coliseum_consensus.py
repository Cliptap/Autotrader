from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import eval_coliseum_consensus as ec

DAY = 86_400_000


def write_tape(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")


def trade_row(item_id: str, timestamp: str, symbol: str, agent: str, reasoning: str) -> dict:
    return {
        "item_id": f"trade:{item_id}",
        "raw": {
            "id": item_id,
            "timestamp": timestamp,
            "symbol": symbol,
            "agent_name": agent,
            "reasoning": reasoning,
        },
    }


def write_klines(path: Path, bars: list[tuple[int, float]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "available_at", "open", "high", "low", "close", "volume"])
        for timestamp, open_price in bars:
            writer.writerow(
                [timestamp, timestamp + 300_000 - 1, open_price, open_price, open_price, open_price, 1.0]
            )


def ms(hour: int, minute: int) -> int:
    return int(datetime(2026, 6, 14, hour, minute, tzinfo=timezone.utc).timestamp() * 1000)


def test_load_entries_filters_exits_and_exhibition(tmp_path):
    tape = tmp_path / "aicoliseum.jsonl"
    write_tape(
        tape,
        [
            trade_row("1", "2026-06-14 10:01:00", "ARB", "A", "MR-LONG: rsi"),
            trade_row("2", "2026-06-14 10:02:00", "ARB", "B", "MR-SHORT: rsi"),
            trade_row("3", "2026-06-14 10:03:00", "ARB", "B", "CLOSE LONG ARB"),
            trade_row("4", "2026-06-14 10:04:00", "HYPE", "C", "EXHIBITION trade"),
        ],
    )
    entries = ec.load_entries(tape)
    assert [(e.symbol, e.side, e.agent) for e in entries] == [("ARB", "long", "A"), ("ARB", "short", "B")]
    assert entries[0].timestamp == datetime(2026, 6, 14, 10, 1, tzinfo=timezone.utc)


def test_consensus_events_require_distinct_agents_and_apply_cooldown():
    entries = []
    for index, agent in enumerate(["A", "B", "C", "A"]):
        entries.append(ec.Entry(datetime(2026, 6, 14, 10, index, tzinfo=timezone.utc), "ARB", "long", agent))
    # only A + B in this bucket (2 distinct) -> no event
    entries.append(ec.Entry(datetime(2026, 6, 14, 10, 25, tzinfo=timezone.utc), "BTC", "long", "A"))
    entries.append(ec.Entry(datetime(2026, 6, 14, 10, 26, tzinfo=timezone.utc), "BTC", "long", "B"))
    # ARB event at 10:15; another at 11:15 should be suppressed by 4h cooldown
    entries.append(ec.Entry(datetime(2026, 6, 14, 11, 1, tzinfo=timezone.utc), "ARB", "long", "A"))
    entries.append(ec.Entry(datetime(2026, 6, 14, 11, 2, tzinfo=timezone.utc), "ARB", "long", "B"))
    entries.append(ec.Entry(datetime(2026, 6, 14, 11, 3, tzinfo=timezone.utc), "ARB", "long", "C"))
    entries.append(ec.Entry(datetime(2026, 6, 14, 15, 1, tzinfo=timezone.utc), "ARB", "short", "A"))
    entries.append(ec.Entry(datetime(2026, 6, 14, 15, 2, tzinfo=timezone.utc), "ARB", "short", "B"))
    entries.append(ec.Entry(datetime(2026, 6, 14, 15, 3, tzinfo=timezone.utc), "ARB", "short", "C"))
    events = ec.consensus_events(entries, bucket_minutes=15, min_agents=3, cooldown_hours=4.0)
    keys = [(event["symbol"], event["side"], event["signal_time"].hour) for event in events]
    assert keys == [("ARB", "long", 10), ("ARB", "short", 15)]


def test_evaluate_uses_next_bar_open_and_roundtrip_costs(tmp_path):
    data_dir = tmp_path / "history"
    # bars 10:00..10:35 with rising opens; signal bucket ends 10:15
    write_klines(data_dir / "klines" / "spot" / "ARBUSDT" / "5m.csv", [(ms(10, 0) + i * 300_000, 100.0 + i) for i in range(8)])
    events = [
        {"symbol": "ARB", "side": "long", "signal_time": datetime(2026, 6, 14, 10, 15, tzinfo=timezone.utc), "agents": 3},
        {"symbol": "ARB", "side": "short", "signal_time": datetime(2026, 6, 14, 10, 15, tzinfo=timezone.utc), "agents": 3},
    ]
    evaluation = ec.evaluate(events, data_dir, [1], fee=0.001, slippage=0.0005)
    summary = evaluation["horizons"]["1"]
    # entry at 10:20 open=104; exit at 10:25 open=105 -> +105/104-1; net subtracts 0.003
    expected_raw = 105.0 / 104.0 - 1.0
    assert summary["all"]["n"] == 2
    assert summary["all"]["mean"] == pytest.approx(-0.003)
    assert summary["long"]["n"] == 1
    assert summary["short"]["n"] == 1
    assert summary["long"]["mean"] == pytest.approx(expected_raw - 0.003)
    assert summary["short"]["mean"] == pytest.approx(-expected_raw - 0.003)


def test_events_before_price_history_are_skipped(tmp_path):
    data_dir = tmp_path / "history"
    write_klines(data_dir / "klines" / "spot" / "HYPEUSDT" / "5m.csv", [(ms(12, 0) + i * 300_000, 100.0 + i) for i in range(6)])
    events = [{"symbol": "HYPE", "side": "long", "signal_time": datetime(2026, 6, 14, 10, 15, tzinfo=timezone.utc), "agents": 3}]
    evaluation = ec.evaluate(events, data_dir, [1], fee=0.001, slippage=0.0005)
    assert evaluation["horizons"]["1"]["all"]["n"] == 0


def test_suggested_verdict_requires_sample_and_long_side_edge():
    evaluation = {
        "horizons": {
            "3": {
                "all": {"n": 100, "mean": 0.001, "hit_rate": 0.55, "t_stat": 2.0},
                "long": {"n": 50, "mean": 0.001},
                "short": {"n": 50, "mean": 0.001},
            }
        }
    }
    assert ec.suggested_verdict(evaluation, 3) == "candidate_research"
    evaluation["horizons"]["3"]["long"]["mean"] = -0.001
    assert ec.suggested_verdict(evaluation, 3) == "reject"
    evaluation["horizons"]["3"]["all"]["n"] = 10
    assert ec.suggested_verdict(evaluation, 3) == "insufficient_sample"
