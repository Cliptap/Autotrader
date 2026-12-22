from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

import risk_controls as rc

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def server_module():
    path = ROOT / "mcp" / "ccxt" / "server.py"
    spec = importlib.util.spec_from_file_location("ccxt_mcp_server_test", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


# ─── risk_controls kill switch ────────────────────────
def test_halt_file_and_environment_block_entry_gates(tmp_path, monkeypatch):
    halt = tmp_path / "HALT"
    journal = tmp_path / "missing.csv"
    monkeypatch.delenv("TRADING_HALTED", raising=False)

    rc.set_halt("manual", halt)
    assert rc.is_halted(halt)
    reasons = rc.entry_gates(
        equity=10_000,
        day_start_equity=10_000,
        peak_equity=10_000,
        journal_path=journal,
        halt_path=halt,
    )
    assert any("HALT" in reason for reason in reasons)
    rc.clear_halt(halt)

    monkeypatch.setenv("TRADING_HALTED", "true")
    assert rc.is_halted(halt)
    assert rc.halt_env_active()
    reasons = rc.entry_gates(
        equity=10_000,
        day_start_equity=10_000,
        peak_equity=10_000,
        journal_path=journal,
        halt_path=halt,
    )
    assert any("HALT" in reason for reason in reasons)


# ─── CCXT MCP server kill switch ──────────────────────
def test_server_halt_active_checks_file_and_env(server_module, tmp_path, monkeypatch):
    monkeypatch.setattr(server_module, "REPO_ROOT", tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TRADING_HALTED", raising=False)

    assert not server_module.halt_active()
    assert server_module.halt_reason() is None

    halt = tmp_path / "state" / "HALT"
    halt.parent.mkdir(parents=True)
    halt.write_text("manual\n", encoding="utf-8")
    assert server_module.halt_active()
    assert "HALT" in (server_module.halt_reason() or "")

    halt.unlink()
    monkeypatch.setenv("TRADING_HALTED", "true")
    assert server_module.halt_active()
    assert "TRADING_HALTED" in (server_module.halt_reason() or "")


def test_server_blocks_order_entry_tools_when_halted(server_module, tmp_path, monkeypatch):
    monkeypatch.setattr(server_module, "REPO_ROOT", tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TRADING_HALTED", raising=False)
    halt = tmp_path / "state" / "HALT"
    halt.parent.mkdir(parents=True)
    halt.write_text("kill switch\n", encoding="utf-8")

    def no_exchange():
        raise AssertionError("halted order must not initialize the exchange")

    monkeypatch.setattr(server_module, "_get_exchange", no_exchange)

    result = server_module.create_order("BTC/USDT", "buy", 0.01)
    assert result["error"] == "HALTED"
    assert result["halted"] is True
    assert "kill switch" in result["message"]

    oco = server_module.create_oco_order("BTC/USDT", "sell", 0.01, 120.0, 90.0)
    assert oco["error"] == "HALTED"

    bracket = server_module.create_bracket_order("BTC/USDT", "buy", 0.01, 120.0, 90.0)
    assert bracket["error"] == "HALTED"


def test_server_blocks_orders_when_halt_environment_set(server_module, tmp_path, monkeypatch):
    monkeypatch.setattr(server_module, "REPO_ROOT", tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TRADING_HALTED", "true")

    result = server_module.create_order("BTC/USDT", "buy", 0.01)
    assert result["error"] == "HALTED"
    assert "TRADING_HALTED" in result["reason"]


def test_server_cancel_and_info_remain_allowed_when_halted(server_module, tmp_path, monkeypatch):
    monkeypatch.setattr(server_module, "REPO_ROOT", tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TRADING_HALTED", raising=False)
    halt = tmp_path / "state" / "HALT"
    halt.parent.mkdir(parents=True)
    halt.write_text("manual\n", encoding="utf-8")

    info = server_module.exchange_info()
    assert info["halted"] is True

    monkeypatch.setattr(server_module, "DRY_RUN", True)
    canceled = server_module.cancel_order("order-1", "BTC/USDT")
    assert canceled.get("ok") is True
    assert canceled.get("error") != "HALTED"
