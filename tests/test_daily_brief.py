from __future__ import annotations

import json
from datetime import datetime, timezone

import daily_brief


def setup_state(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    data = tmp_path / "data"
    klines = data / "klines" / "spot" / "BTCUSDT"
    klines.mkdir(parents=True)
    (klines / "1d.csv").write_text(
        "timestamp,available_at,open,high,low,close,volume\n1700000000000,1700086400000,100,111,99,110,1\n",
        encoding="utf-8",
    )
    (state / "paper.json").write_text(
        json.dumps(
            {
                "cash": 1000.0,
                "positions": {
                    "BTC/USDT": {
                        "qty": 0.1,
                        "entry_price": 100.0,
                        "stop": 90.0,
                        "target": 120.0,
                    }
                },
                "equity_peak": 1000.0,
                "day_start_equity": 1000.0,
                "day": "2026-12-21",
            }
        ),
        encoding="utf-8",
    )
    (state / "trades.csv").write_text(
        "id,opened_at,closed_at,symbol,market,side,qty,entry,exit,fees,stop,target,risk_pct,thesis,notes\n"
        "t1,2026-12-01T00:00:00+00:00,2026-12-02T00:00:00+00:00,BTC/USDT,crypto,long,1,100,110,0,95,120,0.5,x,y\n",
        encoding="utf-8",
    )
    (state / "positions.json").write_text(
        json.dumps(
            {
                "positions": [
                    {
                        "id": "p-1",
                        "venue": "ccxt",
                        "symbol": "BTC/USDT",
                        "side": "long",
                        "qty": 0.1,
                        "stop": 90.0,
                        "status": "open",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    (state / "trader_log.jsonl").write_text(
        json.dumps({"ts": "2026-12-21T00:00:00+00:00", "action": "buy", "symbol": "BTC/USDT"}) + "\n",
        encoding="utf-8",
    )
    return state, data


def test_brief_contains_account_positions_and_metrics(tmp_path):
    state, data = setup_state(tmp_path)
    brief = daily_brief.build_brief(state, data, now=datetime(2026, 12, 21, tzinfo=timezone.utc))
    assert "# Daily brief" in brief
    assert "Equity estimada: $1,011.00" in brief
    assert "| BTC/USDT |" in brief
    assert "| p-1 | BTC/USDT |" in brief
    assert "Veredicto: **insufficient_sample**" in brief
    assert "Sin bloqueos" in brief
    assert "buy" in brief


def test_brief_reports_halt(tmp_path):
    state, data = setup_state(tmp_path)
    (state / "HALT").write_text("manual\n", encoding="utf-8")
    brief = daily_brief.build_brief(state, data)
    assert "BLOQUEADO: HALT activo" in brief


def test_brief_handles_missing_state(tmp_path):
    brief = daily_brief.build_brief(tmp_path / "empty", tmp_path / "nodata")
    assert "Sin posiciones en paper" in brief
    assert "Sin planes activos" in brief
    assert "Sin variantes paper con estado propio" in brief


def test_brief_compares_paper_variants(tmp_path):
    state, data = setup_state(tmp_path)
    (state / "paper_overlay.json").write_text(
        json.dumps({"cash": 2000.0, "positions": {}, "equity_peak": 2000.0, "day_start_equity": 2000.0}),
        encoding="utf-8",
    )
    (state / "trades_funding.csv").write_text(
        "id,opened_at,closed_at,symbol,market,side,qty,entry,exit,fees,stop,target,risk_pct,thesis,notes\n"
        "f1,2026-12-01T00:00:00+00:00,2026-12-02T00:00:00+00:00,BTC/USDT,crypto,long,1,100,104,0,95,120,0.5,funding,y\n",
        encoding="utf-8",
    )
    (state / "paper_funding.json").write_text(
        json.dumps({"cash": 3000.0, "positions": {}, "equity_peak": 3000.0, "day_start_equity": 3000.0}),
        encoding="utf-8",
    )
    brief = daily_brief.build_brief(state, data)
    assert "## Variantes paper" in brief
    assert "| overlay | $2,000.00 | $2,000.00 | 0 |" in brief
    assert "| funding | $3,000.00 | $3,000.00 | 0 | 1 | 100.0% | $4.00 |" in brief
