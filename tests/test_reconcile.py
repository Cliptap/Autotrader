from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

import metrics
import reconcile as r


def plan(**overrides) -> dict:
    data = {
        "id": "p-1",
        "venue": "ccxt",
        "symbol": "BTC/USDT",
        "market": "crypto",
        "side": "long",
        "qty": 0.01,
        "status": "open",
        "closed_at": None,
    }
    data.update(overrides)
    return data


def paper(**overrides) -> dict:
    data = {
        "symbol": "BTC",
        "market": "crypto",
        "quantity": 0.01,
        "source": "self",
        "side": "long",
    }
    data.update(overrides)
    return data


def trade(symbol: str, closed_at: datetime, side: str = "long") -> metrics.Trade:
    return metrics.Trade(
        id="t-1", closed_at=closed_at, side=side, qty=1, entry=100, exit=101, symbol=symbol
    )


def kinds(findings: list[r.Finding]) -> set[str]:
    return {finding.kind for finding in findings}


def test_load_paper_book_returns_none_when_missing(tmp_path):
    assert r.load_paper_book(tmp_path / "paper.json") is None


def test_load_paper_book_maps_local_paper_positions(tmp_path):
    path = tmp_path / "paper.json"
    path.write_text(
        json.dumps({"cash": 9000.0, "positions": {"BTC/USDT": {"qty": 0.01}, "ETH/USDT": {"qty": 0}}}),
        encoding="utf-8",
    )
    rows = r.load_paper_book(path)
    assert rows == [
        {"symbol": "BTC", "market": "crypto", "quantity": 0.01, "source": "self", "side": "long"}
    ]


# ─── plans vs venue ───────────────────────────────────
def test_clean_book_has_no_findings():
    findings = r.reconcile(
        [plan()],
        [paper()],
        {"ccxt": [{"symbol": "BTC", "qty": 0.01}]},
        [],
    )
    assert findings == []


def test_missing_position_at_venue_is_an_error():
    findings = r.reconcile([plan()], [paper()], {"ccxt": [{"symbol": "BTC", "qty": 0.0}]}, [])
    assert kinds(findings) == {"plan_missing_at_venue"}
    assert findings[0].severity == "error"


def test_short_position_is_a_warning():
    findings = r.reconcile([plan()], [paper()], {"ccxt": [{"symbol": "BTC", "qty": 0.005}]}, [])
    assert kinds(findings) == {"plan_qty_short"}
    assert findings[0].severity == "warn"


def test_extra_position_is_informational():
    findings = r.reconcile([plan()], [paper()], {"ccxt": [{"symbol": "BTC", "qty": 0.02}]}, [])
    assert kinds(findings) == {"plan_qty_extra"}
    assert findings[0].severity == "info"


def test_unknown_quantity_when_venue_not_read():
    findings = r.reconcile([plan()], [paper()], {}, [])
    assert kinds(findings) == {"plan_qty_unknown"}


def test_tolerance_absorbs_rounding():
    findings = r.reconcile(
        [plan()], [paper()], {"ccxt": [{"symbol": "BTC", "qty": 0.01004}]}, [], tolerance=0.005
    )
    assert findings == []


def test_closed_plans_are_ignored_for_venue_checks():
    findings = r.reconcile(
        [plan(status="closed", closed_at="2026-11-01T00:00:00+00:00")],
        [],
        {"ccxt": [{"symbol": "BTC", "qty": 0.0}]},
        [trade("BTC/USDT", datetime(2026, 11, 1, tzinfo=timezone.utc))],
    )
    assert findings == []


# ─── venue positions without plan ─────────────────────
def test_unmanaged_alpaca_position_is_flagged():
    findings = r.reconcile(
        [plan(venue="alpaca", symbol="AAPL", market="us-stock", qty=1)],
        [paper(symbol="AAPL", market="us-stock", quantity=1)],
        {
            "alpaca": [
                {"symbol": "AAPL", "qty": 1},
                {"symbol": "NVDA", "qty": 3},
            ]
        },
        [],
    )
    assert kinds(findings) == {"venue_unmanaged"}
    assert "NVDA" in findings[0].subject


def test_ccxt_balances_are_not_treated_as_positions():
    findings = r.reconcile(
        [plan()],
        [paper()],
        {"ccxt": [{"symbol": "BTC", "qty": 0.01}, {"symbol": "ETH", "qty": 5}]},
        [],
    )
    assert findings == []


# ─── paper ────────────────────────────────────────────
def test_self_position_without_plan_is_reported():
    findings = r.reconcile([], [paper(symbol="ETH")], {}, [])
    assert kinds(findings) == {"paper_without_plan"}


def test_copied_positions_do_not_need_plans():
    findings = r.reconcile([], [paper(source="copied:3120")], {}, [])
    assert findings == []


def test_plan_without_paper_position_is_a_warning():
    findings = r.reconcile(
        [plan()],
        [paper(symbol="ETH")],
        {"ccxt": [{"symbol": "BTC", "qty": 0.01}]},
        [],
    )
    assert "plan_without_paper" in kinds(findings)


# ─── journal ──────────────────────────────────────────
def test_closed_plan_without_journal_row_is_reported():
    closed = datetime(2026, 11, 1, 12, tzinfo=timezone.utc)
    findings = r.reconcile(
        [plan(status="closed", closed_at=closed.isoformat())],
        [],
        {},
        [],
    )
    assert kinds(findings) == {"journal_missing"}


def test_closed_plan_matches_journal_within_window():
    closed = datetime(2026, 11, 1, 12, tzinfo=timezone.utc)
    findings = r.reconcile(
        [plan(status="closed", closed_at=closed.isoformat())],
        [],
        {},
        [trade("BTC/USDT", closed + timedelta(hours=3))],
    )
    assert findings == []


def test_journal_row_for_another_symbol_does_not_match():
    closed = datetime(2026, 11, 1, 12, tzinfo=timezone.utc)
    findings = r.reconcile(
        [plan(status="closed", closed_at=closed.isoformat())],
        [],
        {},
        [trade("ETH/USDT", closed)],
    )
    assert kinds(findings) == {"journal_missing"}


# ─── rendering ────────────────────────────────────────
def test_markdown_reports_counts_and_rows():
    findings = [
        r.Finding("plan_missing_at_venue", "error", "ccxt:BTC", "sin posición"),
        r.Finding("paper_without_plan", "info", "crypto:ETH", "sin plan"),
    ]
    text = r.render_markdown(findings, datetime(2026, 11, 26, tzinfo=timezone.utc))
    assert "# Reconciliación" in text
    assert "| 1 | 0 | 1 |" in text
    assert "plan_missing_at_venue" in text


def test_markdown_for_clean_book():
    text = r.render_markdown([], datetime(2026, 11, 26, tzinfo=timezone.utc))
    assert "Sin diferencias" in text


def test_text_summary_counts_severities():
    findings = [
        r.Finding("a", "error", "x", "d"),
        r.Finding("b", "warn", "y", "d"),
        r.Finding("c", "warn", "z", "d"),
    ]
    text = r.render_text(findings)
    assert "1 errores" in text
    assert "2 advertencias" in text


# ─── in-flight orders ─────────────────────────────────
def in_flight(**overrides) -> dict:
    data = {
        "id": "order-1",
        "client_order_id": "cm-1",
        "symbol": "BTC/USDT",
        "status": "new",
        "side": "buy",
        "qty": 0.01,
        "order_type": "market",
    }
    data.update(overrides)
    return data


def test_in_flight_order_suppresses_missing_position():
    findings = r.reconcile(
        [plan()],
        [paper()],
        {"ccxt": [{"symbol": "BTC", "qty": 0.0}]},
        [],
        venue_orders={"ccxt": [in_flight()]},
    )
    assert kinds(findings) == {"order_in_flight"}
    assert findings[0].severity == "info"
    assert findings[0].subject == "ccxt:BTC"
    assert "order-1" in findings[0].detail
    assert "new" in findings[0].detail
    assert "buy" in findings[0].detail


def test_in_flight_order_suppresses_short_position():
    findings = r.reconcile(
        [plan()],
        [paper()],
        {"ccxt": [{"symbol": "BTC", "qty": 0.005}]},
        [],
        venue_orders={"ccxt": [in_flight(status="partially_filled")]},
    )
    assert kinds(findings) == {"order_in_flight"}
    assert findings[0].severity == "info"


def test_in_flight_order_does_not_hide_other_symbols():
    findings = r.reconcile(
        [plan(), plan(id="p-2", symbol="ETH/USDT", qty=1.0)],
        [paper(), paper(symbol="ETH", quantity=1.0)],
        {
            "ccxt": [
                {"symbol": "BTC", "qty": 0.0},
                {"symbol": "ETH", "qty": 0.0},
            ]
        },
        [],
        venue_orders={"ccxt": [in_flight()]},
    )
    assert kinds(findings) == {"order_in_flight", "plan_missing_at_venue"}
    subjects = {finding.subject for finding in findings}
    assert subjects == {"ccxt:BTC", "ccxt:ETH"}
    missing = next(f for f in findings if f.kind == "plan_missing_at_venue")
    assert missing.severity == "error"


def test_non_open_orders_are_ignored():
    for status in ("filled", "canceled", "cancelled", "rejected"):
        findings = r.reconcile(
            [plan()],
            [paper()],
            {"ccxt": [{"symbol": "BTC", "qty": 0.0}]},
            [],
            venue_orders={"ccxt": [in_flight(status=status)]},
        )
        assert kinds(findings) == {"plan_missing_at_venue"}


def test_in_flight_statuses_are_case_insensitive_and_accept_alt_fields():
    findings = r.reconcile(
        [plan()],
        [paper()],
        {"ccxt": [{"symbol": "BTC", "qty": 0.0}]},
        [],
        venue_orders={
            "ccxt": [
                {
                    "id": "order-9",
                    "symbol": "btc/usdt",
                    "status": "PARTIALLY_FILLED",
                    "side": "sell",
                    "amount": 0.004,
                    "type": "limit",
                }
            ]
        },
    )
    assert kinds(findings) == {"order_in_flight"}
    assert "order-9" in findings[0].detail
    assert "status=partially_filled" in findings[0].detail
    assert "qty=0.004" in findings[0].detail
    assert "type=limit" in findings[0].detail


def test_venue_orders_optional_argument_is_backwards_compatible():
    findings = r.reconcile(
        [plan()],
        [paper()],
        {"ccxt": [{"symbol": "BTC", "qty": 0.01}]},
        [],
    )
    assert findings == []


def test_gather_venue_orders_failure_is_a_warning_and_does_not_raise(monkeypatch, tmp_path):
    import risk_engine

    class BrokenVenue:
        def open_orders(self, symbol=None):
            raise RuntimeError("network down")

    monkeypatch.setattr(risk_engine, "build_venue", lambda name: BrokenVenue())
    orders, findings = r.gather_venue_orders([plan(), plan(id="p-closed", status="closed")])
    assert orders == {"ccxt": []}
    assert [finding.kind for finding in findings] == ["venue_orders_unavailable"]
    assert findings[0].severity == "warn"
