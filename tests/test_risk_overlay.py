from __future__ import annotations

import argparse

import pytest

import risk_controls as rc
import position_size as ps


# ─── volatility targeting ─────────────────────────────
def test_vol_target_weight_scales_inversely_with_vol():
    assert ps.vol_target_weight(60.0, 30.0, 1.0) == pytest.approx(0.5)
    assert ps.vol_target_weight(100.0, 30.0, 1.0) == pytest.approx(0.3)
    assert ps.vol_target_weight(15.0, 30.0, 1.0) == pytest.approx(1.0)  # capped
    assert ps.vol_target_weight(0.0) == 0.0


# ─── fractional Kelly ─────────────────────────────────
def test_fractional_kelly_caps_at_max_weight():
    # p=0.55, b=2 -> kelly=0.325, half=0.1625 -> capped at 0.10
    assert ps.fractional_kelly(0.55, 2.0, 0.5, 0.10) == pytest.approx(0.10)


def test_fractional_kelly_below_cap():
    # p=0.40, b=2 -> kelly=0.10, half=0.05
    assert ps.fractional_kelly(0.40, 2.0, 0.5, 0.10) == pytest.approx(0.05)


def test_fractional_kelly_zero_without_edge():
    assert ps.fractional_kelly(0.30, 2.0, 0.5, 0.10) == 0.0


def test_fractional_kelly_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        ps.fractional_kelly(0.5, 0.0)
    with pytest.raises(ValueError):
        ps.fractional_kelly(1.5, 2.0)


def test_apply_overlays_shrinks_when_vol_target_is_binding():
    result = ps.size_position(equity=10_000, risk_pct=0.5, entry=100, stop=99.9)
    args = argparse.Namespace(
        vol=600.0, vol_target=30.0, max_weight=0.5, win_rate=None, payoff=2.0,
        kelly_fraction=0.5, max_position_pct=10.0,
    )
    overlays = ps.apply_overlays(result, args)
    assert overlays["vol_applied"] is True
    assert result.qty == pytest.approx(5.0)  # 10000 * (30/600) / 100
    assert result.notional == pytest.approx(500.0)


def test_apply_overlays_leaves_position_when_not_binding():
    result = ps.size_position(equity=10_000, risk_pct=0.5, entry=100, stop=95)
    args = argparse.Namespace(
        vol=60.0, vol_target=30.0, max_weight=0.5, win_rate=None, payoff=2.0,
        kelly_fraction=0.5, max_position_pct=10.0,
    )
    overlays = ps.apply_overlays(result, args)
    assert overlays["vol_applied"] is False


# ─── circuit breakers ─────────────────────────────────
def test_halt_file_roundtrip(tmp_path):
    halt = tmp_path / "HALT"
    assert not rc.is_halted(halt)
    rc.set_halt("test", halt)
    assert rc.is_halted(halt)
    assert "test" in halt.read_text(encoding="utf-8")
    rc.clear_halt(halt)
    assert not rc.is_halted(halt)


def test_daily_loss_breaker():
    assert rc.daily_loss_breached(9_700, 10_000, 3.0)
    assert not rc.daily_loss_breached(9_800, 10_000, 3.0)


def test_drawdown_breaker():
    assert rc.drawdown_breached(9_000, 10_000, 10.0)
    assert not rc.drawdown_breached(9_100, 10_000, 10.0)


def write_journal(path, pnls):
    rows = ["id,closed_at,side,qty,entry,exit,fees"]
    for index, pnl in enumerate(pnls):
        exit_price = 100 + pnl
        rows.append(f"t{index},2026-01-0{index + 1},long,1,100,{exit_price},0")
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")


def test_consecutive_losses(tmp_path):
    journal = tmp_path / "trades.csv"
    write_journal(journal, [10, -5, -5, -5])
    assert rc.consecutive_losses(journal, 3)
    assert rc.consecutive_losses(journal, 3, today="2026-01-04")
    assert not rc.consecutive_losses(journal, 3, today="2026-01-05")
    write_journal(journal, [-5, -5, 10])
    assert not rc.consecutive_losses(journal, 3)
    write_journal(journal, [-5, -5])
    assert not rc.consecutive_losses(journal, 3)


def test_entry_gates_reports_all_reasons(tmp_path):
    journal = tmp_path / "trades.csv"
    write_journal(journal, [-5, -5, -5])
    halt = tmp_path / "HALT"
    rc.set_halt("manual", halt)
    reasons = rc.entry_gates(
        equity=8_000,
        day_start_equity=10_000,
        peak_equity=10_000,
        journal_path=journal,
        halt_path=halt,
    )
    assert any("HALT" in reason for reason in reasons)
    assert any("diaria" in reason for reason in reasons)
    assert any("drawdown" in reason for reason in reasons)
    assert any("consecutivas" in reason for reason in reasons)


def test_entry_gates_empty_when_healthy(tmp_path):
    reasons = rc.entry_gates(
        equity=10_000,
        day_start_equity=10_000,
        peak_equity=10_000,
        journal_path=tmp_path / "missing.csv",
        halt_path=tmp_path / "HALT",
    )
    assert reasons == []
