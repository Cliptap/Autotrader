from __future__ import annotations

import json
from datetime import UTC, datetime

from portfolio_paper import CARRY_SYMBOLS, update_portfolio


def make_state_dir(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    (state / "paper_combined.json").write_text(
        json.dumps({"cash": 10_000.0, "positions": {}}), encoding="utf-8"
    )
    (state / "paper_macro.json").write_text(
        json.dumps({"cash": 10_000.0, "positions": {}}), encoding="utf-8"
    )
    spot = {symbol: 100.0 for symbol in CARRY_SYMBOLS}
    perp = {symbol: 100.0 for symbol in CARRY_SYMBOLS}
    carry = {
        "cash": 8_000.0,
        "spot": {"BTCUSDT": {"qty": 20.0, "entry_price": 100.0}},
        "perp": {"BTCUSDT": {"qty": 20.0, "entry_price": 100.0}},
    }
    (state / "carry_paper_11.json").write_text(json.dumps(carry), encoding="utf-8")
    return state, spot, perp


def test_portfolio_paper_allocates_and_rebalances(tmp_path):
    state, spot, perp = make_state_dir(tmp_path)
    first = update_portfolio(
        state, spot, perp, now=datetime(2026, 12, 30, 12, tzinfo=UTC)
    )
    assert first["rebalanced"] is True
    assert first["equity"] == 10_000.0
    assert all(abs(value - 10_000.0 / 3) < 1e-6 for value in first["sleeve_values"].values())

    # TSMOM book gains 10%; no rebalance in same month, portfolio gains 1/3 * 10%.
    (state / "paper_combined.json").write_text(
        json.dumps({"cash": 0.0, "positions": {"BTC/USDT": {"qty": 110.0, "entry_price": 100.0}}}),
        encoding="utf-8",
    )
    spot["BTCUSDT"] = 100.0
    second = update_portfolio(
        state, spot, perp, now=datetime(2026, 12, 31, 12, tzinfo=UTC)
    )
    assert second["rebalanced"] is False
    assert abs(second["equity"] - (10_000.0 * (1 + 0.1 / 3))) < 1e-6

    # New month rebalances back to equal thirds.
    third = update_portfolio(
        state, spot, perp, now=datetime(2027, 1, 1, 1, tzinfo=UTC)
    )
    assert third["rebalanced"] is True
    assert all(abs(value - third["equity"] / 3) < 1e-6 for value in third["sleeve_values"].values())
    assert (state / "portfolio_paper.json").is_file()
    assert (state / "portfolio_paper_log.jsonl").is_file()
