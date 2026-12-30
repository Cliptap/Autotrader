from __future__ import annotations

from pathlib import Path

import pytest

import trader
from research.engine import Bar
from research.stocks import write_bars_csv
from trader import PaperVenue, Paths, TraderConfig, run_cycle


@pytest.fixture(autouse=True)
def no_notify(monkeypatch):
    monkeypatch.setattr(trader, "notify", lambda *args, **kwargs: None)


def make_bars(closes: list[float], start: int = 1_700_000_000_000) -> list[Bar]:
    return [
        Bar(
            timestamp=start + index * 86_400_000,
            open=close,
            high=close,
            low=close,
            close=close,
            volume=1.0,
            available_at=start + (index + 1) * 86_400_000,
        )
        for index, close in enumerate(closes)
    ]


def feed_from(closes: list[float]):
    def feed(symbols, interval):
        return {symbol: make_bars(closes) for symbol in symbols}

    return feed


def make_config(**overrides) -> TraderConfig:
    base = TraderConfig(
        symbols=["BTC/USDT"],
        interval="1d",
        lookbacks=(5, 10),
        vol_window=5,
        vol_target=1.0,
        max_weight=0.5,
        fee_rate=0.001,
        slippage=0.0,
        stop_pct=10.0,
        target_r=2.0,
        rebalance_threshold=0.01,
        initial_equity=10_000.0,
    )
    for key, value in overrides.items():
        setattr(base, key, value)
    return base


def make_paths(tmp_path) -> Paths:
    return Paths(
        state_dir=tmp_path,
        journal=tmp_path / "trades.csv",
        halt=tmp_path / "HALT",
        log=tmp_path / "trader_log.jsonl",
    )


def make_venue(paths: Paths, config: TraderConfig) -> PaperVenue:
    return PaperVenue(paths.paper_file(), initial_equity=config.initial_equity, fee_rate=config.fee_rate, slippage=config.slippage)


UP = [100.0 + index for index in range(40)]


# ─── PaperVenue accounting ────────────────────────────
def test_paper_venue_buy_and_sell_accounting(tmp_path):
    venue = PaperVenue(tmp_path / "paper.json", initial_equity=10_000.0, fee_rate=0.001, slippage=0.0)
    trade = venue.buy("BTC/USDT", 1_000.0, 100.0, stop=90.0, target=120.0)
    assert trade["qty"] == pytest.approx(10.0)
    assert venue.cash() == pytest.approx(10_000.0 - 1_000.0 - 1.0)
    assert venue.equity({"BTC/USDT": 100.0}) == pytest.approx(9_999.0)

    sell = venue.sell("BTC/USDT", 10.0, 110.0, reason="target")
    assert sell["closed"] is True
    assert sell["pnl"] == pytest.approx((110.0 - 100.0) * 10 - 1.1 - 1.0)
    assert venue.positions() == {}
    assert venue.cash() == pytest.approx(10_000.0 - 1_000.0 - 1.0 + 1_100.0 - 1.1)


# ─── strategy variants / separate paper books ─────────
def test_paths_for_variants_separates_files():
    base = trader.paths_for("tsmom")
    assert base.paper_file().name == "paper.json"
    assert base.journal.name == "trades.csv"
    assert base.log.name == "trader_log.jsonl"
    for name in ("overlay", "funding", "combined", "macro"):
        paths = trader.paths_for(name)
        assert paths.paper_file().name == f"paper_{name}.json"
        assert paths.journal.name == f"trades_{name}.csv"
        assert paths.log.name == f"trader_log_{name}.jsonl"


def test_build_strategy_supports_research_variants(monkeypatch):
    monkeypatch.setattr(trader, "load_funding_history", lambda symbols, **kwargs: {})
    config = make_config()
    for name, expected in (
        ("overlay", trader.TsmomPortfolioOverlay),
        ("funding", trader.TsmomFundingFilter),
        ("combined", trader.TsmomOverlayFunding),
    ):
        config.strategy = name
        assert isinstance(trader.build_strategy(config), expected)


def test_variant_cycles_use_their_own_state_and_journal(tmp_path, monkeypatch):
    monkeypatch.setattr(trader, "load_funding_history", lambda symbols, **kwargs: {})
    for name in ("overlay", "funding", "combined"):
        config = make_config(strategy=name, lookbacks=(5, 10), vol_window=5)
        paths = trader.paths_for(name, state_dir=tmp_path)
        venue = make_venue(paths, config)
        outcome = run_cycle(venue, feed_from(UP), config, paths)
        assert outcome["actions"], name
        assert paths.paper_file().is_file()
        assert paths.paper_file().name == f"paper_{name}.json"
        crash = UP + [UP[-1] * 0.7]
        run_cycle(venue, feed_from(crash), config, paths)
        text = paths.journal.read_text(encoding="utf-8")
        assert name in text


# ─── cycle ────────────────────────────────────────────
def test_cycle_opens_position_and_is_idempotent(tmp_path):
    config = make_config()
    paths = make_paths(tmp_path)
    venue = make_venue(paths, config)

    outcome = run_cycle(venue, feed_from(UP), config, paths)
    assert any(action["type"] == "buy" for action in outcome["actions"])
    position = venue.positions()["BTC/USDT"]
    assert position["stop"] == pytest.approx(UP[-1] * 0.9)
    assert position["target"] == pytest.approx(UP[-1] * 1.2)
    assert paths.log.is_file()

    again = run_cycle(venue, feed_from(UP), config, paths)
    assert again["actions"] == []
    assert venue.positions()["BTC/USDT"]["qty"] == pytest.approx(position["qty"])


def test_stop_closes_position_and_writes_journal(tmp_path):
    config = make_config()
    paths = make_paths(tmp_path)
    venue = make_venue(paths, config)
    run_cycle(venue, feed_from(UP), config, paths)

    crash = UP + [UP[-1] * 0.7]
    outcome = run_cycle(venue, feed_from(crash), config, paths)
    assert any(action["reason"] == "stop" for action in outcome["actions"])
    assert "BTC/USDT" not in venue.positions()
    journal = paths.journal.read_text(encoding="utf-8")
    assert "stop" in journal
    assert "tsmom" in journal


def test_build_macro_strategy_and_cycle_without_stops(tmp_path):
    data_dir = Path(tmp_path) / "data"
    start_ms = 1_700_000_000_000
    day_ms = 86_400_000
    macro_start = start_ms - 260 * day_ms
    spy_bars = [
        Bar(
            timestamp=macro_start + index * day_ms,
            open=100.0 + index,
            high=100.0 + index,
            low=100.0 + index,
            close=100.0 + index,
            volume=1.0,
            available_at=macro_start + (index + 1) * day_ms,
        )
        for index in range(300)
    ]
    uup_bars = [
        Bar(
            timestamp=macro_start + index * day_ms,
            open=1000.0 - index,
            high=1000.0 - index,
            low=1000.0 - index,
            close=1000.0 - index,
            volume=1.0,
            available_at=macro_start + (index + 1) * day_ms,
        )
        for index in range(300)
    ]
    write_bars_csv(data_dir / "klines" / "stocks" / "SPY" / "1d.csv", spy_bars)
    write_bars_csv(data_dir / "klines" / "stocks" / "UUP" / "1d.csv", uup_bars)
    config = make_config(
        strategy="macro",
        symbols=["BTC/USDT"],
        vol_window=5,
        vol_target=1.0,
        max_weight=0.5,
        rebalance_threshold=0.02,
        use_stops=False,
    )
    strategy = trader._build_macro_strategy(config, data_dir=data_dir, refresh=False)
    paths = trader.paths_for("macro", state_dir=tmp_path)
    venue = make_venue(paths, config)
    outcome = run_cycle(venue, feed_from(UP), config, paths, strategy=strategy)
    assert any(action["type"] == "buy" for action in outcome["actions"])
    position = venue.positions()["BTC/USDT"]
    assert position["stop"] is None
    assert position["target"] is None


def test_rebalance_sells_when_signal_disappears(tmp_path):
    config = make_config()
    paths = make_paths(tmp_path)
    venue = make_venue(paths, config)
    run_cycle(venue, feed_from(UP), config, paths)

    downtrend = [200.0 - index for index in range(40)]
    outcome = run_cycle(venue, feed_from(downtrend), config, paths)
    assert any(action["type"] == "sell" for action in outcome["actions"])
    assert "BTC/USDT" not in venue.positions()


def test_halt_blocks_entries(tmp_path):
    config = make_config()
    paths = make_paths(tmp_path)
    paths.halt.write_text("manual\n", encoding="utf-8")
    venue = make_venue(paths, config)

    outcome = run_cycle(venue, feed_from(UP), config, paths)
    assert outcome["actions"] == []
    assert any("HALT" in reason for reason in outcome["blocked"])
    assert venue.positions() == {}


def test_daily_loss_gate_blocks_entries(tmp_path):
    config = make_config()
    paths = make_paths(tmp_path)
    venue = make_venue(paths, config)
    venue.state["day_start_equity"] = 12_000.0  # 10000/12000 = -16.7% intraday
    venue.state["equity_peak"] = 12_000.0

    outcome = run_cycle(venue, feed_from(UP), config, paths)
    assert outcome["actions"] == []
    assert any("diaria" in reason for reason in outcome["blocked"])


def test_dry_run_does_not_mutate_venue(tmp_path):
    config = make_config(dry_run=True)
    paths = make_paths(tmp_path)
    venue = make_venue(paths, config)

    outcome = run_cycle(venue, feed_from(UP), config, paths)
    assert any(action.get("dry_run") for action in outcome["actions"])
    assert venue.positions() == {}
    assert not paths.paper_file().exists()
