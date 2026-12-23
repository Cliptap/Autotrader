from __future__ import annotations

import pytest

from research.engine import Bar, Config, HistoryView, align_bars, run_backtest, scramble_after
from research.strategies.csmom import Csmom, CsmomParams


def closes_trend(n: int, drift_pct: float, noise_pct: float = 1.0, base: float = 100.0) -> list[float]:
    return [
        base * (1 + drift_pct / 100 * i) * (1 + (noise_pct / 100) * (1 if i % 2 else -1))
        for i in range(n)
    ]


def make(closes: list[float], symbol: str) -> dict[str, list[Bar]]:
    bars = [
        Bar(
            timestamp=index * 86_400_000,
            open=close,
            high=close * 1.01,
            low=close * 0.99,
            close=close,
            volume=1.0,
            available_at=index * 86_400_000 + 86_399_999,
        )
        for index, close in enumerate(closes)
    ]
    return {symbol: bars}


def series_map(symbols: dict[str, list[float]]) -> dict[str, list[Bar]]:
    out: dict[str, list[Bar]] = {}
    for symbol, closes in symbols.items():
        out.update(make(closes, symbol))
    return out


def view(series: dict[str, list[Bar]], idx: int | None = None) -> HistoryView:
    timeline, aligned = align_bars(series)
    return HistoryView(aligned, len(timeline) - 1 if idx is None else idx)


def test_selects_strongest_and_respects_absolute_filter():
    series = series_map(
        {
            "AAA": closes_trend(100, drift_pct=0.6),
            "BBB": closes_trend(100, drift_pct=0.2),
            "CCC": closes_trend(100, drift_pct=-0.3),
        }
    )
    strategy = Csmom(["AAA", "BBB", "CCC"], CsmomParams(top_k=1, max_weight=0.5))
    weights = strategy(view(series))
    assert list(weights) == ["AAA"]
    assert 0 < weights["AAA"] <= 0.5


def test_top_k_two_and_total_exposure_cap():
    series = series_map(
        {
            "AAA": closes_trend(100, drift_pct=0.6),
            "BBB": closes_trend(100, drift_pct=0.4),
            "CCC": closes_trend(100, drift_pct=0.2),
        }
    )
    strategy = Csmom(
        ["AAA", "BBB", "CCC"],
        CsmomParams(top_k=2, vol_target=0.50, max_weight=0.8, max_total_weight=0.5),
    )
    weights = strategy(view(series))
    assert set(weights) == {"AAA", "BBB"}
    assert sum(weights.values()) <= 0.5 + 1e-9
    assert all(weight <= 0.8 for weight in weights.values())


def test_downtrend_has_no_signal():
    series = series_map(
        {
            "AAA": closes_trend(100, drift_pct=-0.5),
            "BBB": closes_trend(100, drift_pct=-0.2),
        }
    )
    strategy = Csmom(["AAA", "BBB"], CsmomParams())
    assert strategy(view(series)) == {}


def test_warmup_returns_empty():
    series = series_map({"AAA": closes_trend(50, drift_pct=0.6)})
    strategy = Csmom(["AAA"], CsmomParams())
    assert strategy(view(series)) == {}


def test_unknown_symbol_is_ignored():
    series = series_map({"AAA": closes_trend(100, drift_pct=0.6)})
    strategy = Csmom(["NOPE", "AAA"], CsmomParams(top_k=2))
    assert set(strategy(view(series))) == {"AAA"}


def test_csmom_runs_in_engine_deterministically():
    series = series_map(
        {
            "AAA": closes_trend(120, drift_pct=0.5, noise_pct=2.0),
            "BBB": closes_trend(120, drift_pct=0.3, noise_pct=1.5),
            "CCC": closes_trend(120, drift_pct=-0.2, noise_pct=1.0),
        }
    )
    strategy = Csmom(["AAA", "BBB", "CCC"], CsmomParams())
    config = Config(fee_rate=0.001, slippage=0.0005, max_weight=0.5, rebalance_threshold=0.01)
    first = run_backtest(series, strategy, config)
    second = run_backtest(series, strategy, config)
    assert first.equity == second.equity
    assert first.trades


def test_csmom_does_not_look_ahead():
    series = series_map(
        {
            "AAA": closes_trend(140, drift_pct=0.4, noise_pct=3.0),
            "BBB": closes_trend(140, drift_pct=0.3, noise_pct=2.0),
            "CCC": closes_trend(140, drift_pct=-0.1, noise_pct=1.0),
        }
    )
    strategy = Csmom(["AAA", "BBB", "CCC"], CsmomParams())
    config = Config(fee_rate=0.0, slippage=0.0, max_weight=0.5, rebalance_threshold=0.01)
    original = run_backtest(series, strategy, config)
    cut_index = 100
    cut_timestamp = series["AAA"][cut_index].timestamp
    scrambled = run_backtest(scramble_after(series, cut_timestamp), strategy, config)
    assert original.weights[: cut_index + 1] == scrambled.weights[: cut_index + 1]
    assert original.equity[: cut_index + 1] == scrambled.equity[: cut_index + 1]


# ─── long/short cross-sectional mode ─────────────────
def test_long_short_selects_top_and_bottom_dollar_neutral():
    series = series_map(
        {
            "AAA": closes_trend(100, drift_pct=0.6),
            "BBB": closes_trend(100, drift_pct=0.2),
            "CCC": closes_trend(100, drift_pct=-0.3),
            "DDD": closes_trend(100, drift_pct=-0.6),
        }
    )
    strategy = Csmom(
        ["AAA", "BBB", "CCC", "DDD"],
        CsmomParams(top_k=1, long_short=True, vol_target=0.5, max_weight=0.5, max_total_weight=1.0),
    )
    weights = strategy(view(series))
    assert set(weights) == {"AAA", "DDD"}
    assert weights["AAA"] > 0 and weights["DDD"] < 0
    assert weights["AAA"] == pytest.approx(-weights["DDD"])
    assert sum(abs(weight) for weight in weights.values()) <= 1.0 + 1e-9


def test_long_short_needs_enough_symbols():
    series = series_map(
        {
            "AAA": closes_trend(100, drift_pct=0.6),
            "BBB": closes_trend(100, drift_pct=-0.6),
            "CCC": closes_trend(100, drift_pct=0.2),
        }
    )
    # top_k=2 needs at least 4 symbols (2 long + 2 short, disjoint)
    strategy = Csmom(["AAA", "BBB", "CCC"], CsmomParams(top_k=2, long_short=True))
    assert strategy(view(series)) == {}


def test_long_short_runs_in_engine_with_monthly_rebalance_and_shorts():
    series = series_map(
        {
            "AAA": closes_trend(300, drift_pct=0.15, noise_pct=2.0),
            "BBB": closes_trend(300, drift_pct=0.05, noise_pct=1.5),
            "CCC": closes_trend(300, drift_pct=-0.05, noise_pct=1.5),
            "DDD": closes_trend(300, drift_pct=-0.15, noise_pct=2.0),
        }
    )
    strategy = Csmom(
        ["AAA", "BBB", "CCC", "DDD"],
        CsmomParams(top_k=1, long_short=True, vol_target=0.2, max_weight=0.5, max_total_weight=1.0),
    )
    config = Config(
        fee_rate=0.001,
        slippage=0.0005,
        max_weight=0.5,
        allow_short=True,
        rebalance_every="month",
        rebalance_threshold=0.02,
    )
    first = run_backtest(series, strategy, config)
    second = run_backtest(series, strategy, config)
    assert first.equity == second.equity
    assert first.trades
    assert any(weight < 0 for snapshot in first.weights for weight in snapshot.values())
