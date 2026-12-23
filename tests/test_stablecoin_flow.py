from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from research.data import load_onchain_series
from research.engine import Bar, Config, HistoryView, align_bars, run_backtest, scramble_after
from research.strategies.stablecoin_flow import StablecoinFlow, StablecoinFlowParams

BASE = datetime(2020, 1, 1, tzinfo=timezone.utc)
DAY_MS = 86_400_000


def timestamps(n: int) -> list[int]:
    return [int((BASE + timedelta(days=index)).timestamp() * 1000) for index in range(n)]


def bars(symbol_seed: float, n: int = 40) -> list[Bar]:
    out = []
    for index, ts in enumerate(timestamps(n)):
        close = symbol_seed + (index % 5) + 0.1 * index
        out.append(
            Bar(
                timestamp=ts,
                open=close,
                high=close * 1.01,
                low=close * 0.99,
                close=close,
                volume=1.0,
                available_at=ts + DAY_MS - 1,
            )
        )
    return out


def series(n: int = 40) -> dict[str, list[Bar]]:
    return {"BTCUSDT": bars(100.0, n), "ETHUSDT": bars(200.0, n)}


def supply(growing: bool, n: int = 40) -> dict[int, float]:
    ts = timestamps(n)
    return {ts[i]: 1000.0 * ((1.01 if growing else 0.99) ** i) for i in range(n)}


def view(n: int = 40, idx: int | None = None) -> HistoryView:
    timeline, aligned = align_bars(series(n))
    return HistoryView(aligned, n - 1 if idx is None else idx)


def test_positive_30d_growth_gives_vol_scaled_weights():
    strategy = StablecoinFlow(["BTCUSDT", "ETHUSDT"], supply(True), StablecoinFlowParams(max_weight=0.5))
    weights = strategy(view(idx=35))
    assert set(weights) == {"BTCUSDT", "ETHUSDT"}
    assert all(0 < weight <= 0.5 for weight in weights.values())


def test_signal_needs_30_day_lookback_and_negative_growth_goes_to_cash():
    strategy = StablecoinFlow(["BTCUSDT", "ETHUSDT"], supply(True))
    assert strategy(view(idx=10)) == {}

    declining = StablecoinFlow(["BTCUSDT", "ETHUSDT"], supply(False))
    assert declining(view(idx=35)) == {}

    missing = StablecoinFlow(["BTCUSDT", "ETHUSDT"], {})
    assert missing(view(idx=35)) == {}


def test_alpha_does_not_use_unknown_symbols():
    strategy = StablecoinFlow(["NOPE", "BTCUSDT"], supply(True))
    weights = strategy(view(idx=35))
    assert set(weights) == {"BTCUSDT"}


def test_loader_reads_onchain_csv(tmp_path):
    path = tmp_path / "supply.csv"
    path.write_text(
        "timestamp,available_at,total_usd\n1577836800000,1577836800000,1000\n1577923200000,1577923200000,1010\n",
        encoding="utf-8",
    )
    loaded = load_onchain_series(path)
    assert loaded == {1577836800000: 1000.0, 1577923200000: 1010.0}


def test_runs_in_engine_and_does_not_look_ahead():
    n = 200
    prices = series(n)
    ts = timestamps(n)
    fund = {ts[i]: 1000.0 * (1.005 ** i) for i in range(n)}
    strategy = StablecoinFlow(
        ["BTCUSDT", "ETHUSDT"], fund, StablecoinFlowParams(vol_target=0.10, max_weight=0.5)
    )
    config = Config(initial_cash=10_000.0, fee_rate=0.001, slippage=0.0005, rebalance_threshold=0.02)
    first = run_backtest(prices, strategy, config)
    second = run_backtest(prices, strategy, config)
    assert first.equity == second.equity
    assert first.trades

    cut = 120
    scrambled = run_backtest(scramble_after(prices, ts[cut]), strategy, config)
    assert first.weights[: cut + 1] == scrambled.weights[: cut + 1]
