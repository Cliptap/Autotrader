from __future__ import annotations

import pytest

from research.engine import Bar, Config, HistoryView, align_bars, run_backtest, scramble_after
from research.strategies.tsmom import Tsmom, TsmomParams


def make(closes: list[float], symbol: str = "BTCUSDT") -> dict[str, list[Bar]]:
    bars = [
        Bar(
            timestamp=index * 86_400_000,
            open=close,
            high=close,
            low=close,
            close=close,
            volume=1.0,
            available_at=index * 86_400_000 + 86_399_999,
        )
        for index, close in enumerate(closes)
    ]
    return {symbol: bars}


def view(series: dict[str, list[Bar]], idx: int | None = None) -> HistoryView:
    timeline, aligned = align_bars(series)
    return HistoryView(aligned, len(timeline) - 1 if idx is None else idx)


def params(**overrides) -> TsmomParams:
    base = TsmomParams(lookbacks=(5, 10), vol_window=5, vol_target=0.30, periods_per_year=365.0, max_weight=0.5)
    return TsmomParams(**{**base.__dict__, **overrides})


# ─── signals ──────────────────────────────────────────
def test_uptrend_breaks_out_and_is_capped_by_max_weight():
    closes = [100.0 + 0.1 * index for index in range(40)]
    strategy = Tsmom(["BTCUSDT"], params())
    weights = strategy(view(make(closes)))
    assert weights["BTCUSDT"] == pytest.approx(0.5)


def test_downtrend_has_no_signal():
    closes = [200.0 - 0.5 * index for index in range(40)]
    assert Tsmom(["BTCUSDT"], params())(view(make(closes))) == {}


def test_downtrend_gives_short_signal_when_long_short():
    closes = [200.0 - 0.5 * index for index in range(40)]
    strategy = Tsmom(["BTCUSDT"], params(long_short=True))
    weights = strategy(view(make(closes)))
    assert weights["BTCUSDT"] < 0


def test_warmup_is_empty():
    closes = [100.0 + index for index in range(8)]  # max lookback 10 -> needs 11 bars
    assert Tsmom(["BTCUSDT"], params())(view(make(closes))) == {}


def test_partial_breakout_gives_partial_weight():
    # A 200 spike 7 bars back blocks the 10-bar lookback but not the 5-bar one.
    closes = [100.0] * 8 + [200.0] + [100.0] * 6 + [105.0]
    strategy = Tsmom(["BTCUSDT"], params(lookbacks=(5, 10), vol_window=5, vol_target=10.0, max_weight=1.0))
    weights = strategy(view(make(closes)))
    assert weights["BTCUSDT"] == pytest.approx(0.5, rel=1e-6)


def test_higher_volatility_gets_smaller_weight():
    calm = [100.0 + 0.1 * index for index in range(40)]
    wild = [100.0, 120.0, 95.0, 130.0, 100.0, 140.0, 105.0, 150.0, 110.0, 160.0] * 4
    series = {**make(calm, "CALM"), **make(wild, "WILD")}
    strategy = Tsmom(["CALM", "WILD"], params(vol_target=10.0, max_weight=10.0))
    weights = strategy(view(series))
    assert weights["CALM"] > weights["WILD"] > 0


def test_unknown_symbol_is_ignored():
    strategy = Tsmom(["NOPE"], params())
    assert strategy(view(make([100.0 + index for index in range(30)]))) == {}


# ─── engine integration and no-lookahead ──────────────
def test_tsmom_runs_inside_the_engine_and_is_deterministic():
    closes = [100.0 + index for index in range(40)]
    series = make(closes)
    strategy = Tsmom(["BTCUSDT"], params())
    config = Config(fee_rate=0.001, slippage=0.0005)
    first = run_backtest(series, strategy, config)
    second = run_backtest(series, strategy, config)
    assert first.equity == second.equity
    assert first.trades, "should have opened at least one position"


def test_tsmom_does_not_look_ahead():
    closes = [100.0 + (index % 9) * 2 for index in range(60)]
    series = make(closes)
    strategy = Tsmom(["BTCUSDT"], params(lookbacks=(5, 10), vol_window=5))
    config = Config(fee_rate=0.0, slippage=0.0)
    original = run_backtest(series, strategy, config)
    cut = 35
    scrambled = run_backtest(
        scramble_after(series, series["BTCUSDT"][cut].timestamp),
        strategy,
        config,
    )
    assert original.weights[: cut + 1] == scrambled.weights[: cut + 1]
