from __future__ import annotations

import pytest

from research.data import load_fng
from research.engine import Bar, Config, HistoryView, align_bars, run_backtest, scramble_after
from research.strategies.tsmom import Tsmom, TsmomParams
from research.strategies.tsmom_filters import (
    TsmomFngFilter,
    TsmomFngParams,
    TsmomFundingFilter,
    TsmomFundingParams,
)
from research.strategies.tsmom_overlay import TsmomOverlayParams, TsmomPortfolioOverlay
from research.strategies.tsmom_combined import TsmomOverlayFunding

DAY_MS = 86_400_000


def make(closes: list[float], symbol: str, start: int = 0) -> dict[str, list[Bar]]:
    bars = [
        Bar(
            timestamp=(start + index) * DAY_MS,
            open=close,
            high=close,
            low=close,
            close=close,
            volume=1.0,
            available_at=(start + index) * DAY_MS + DAY_MS - 1,
        )
        for index, close in enumerate(closes)
    ]
    return {symbol: bars}


def trending(n: int, slope: float = 0.2, noise: float = 0.05) -> list[float]:
    return [100.0 + slope * index + noise * (1 if index % 2 else -1) for index in range(n)]


def view(series: dict[str, list[Bar]], idx: int | None = None) -> HistoryView:
    timeline, aligned = align_bars(series)
    return HistoryView(aligned, len(timeline) - 1 if idx is None else idx)


def tsmom_params(**overrides) -> TsmomParams:
    base = TsmomParams(lookbacks=(5, 10), vol_window=5, vol_target=0.30, periods_per_year=365.0, max_weight=0.5)
    return TsmomParams(**{**base.__dict__, **overrides})


# ─── F&G meta-label ──────────────────────────────────
def test_fng_filter_halves_exposure_on_extreme_greed():
    series = make(trending(40), "BTCUSDT")
    history = view(series)
    base = Tsmom(["BTCUSDT"], tsmom_params())(history)
    assert base
    row = [(history.timestamp, 85, "Extreme Greed")]
    strategy = TsmomFngFilter(["BTCUSDT"], tsmom_params(), row, TsmomFngParams())
    filtered = strategy(history)
    assert filtered == {symbol: weight * 0.5 for symbol, weight in base.items()}


def test_fng_filter_leaves_other_regimes_unchanged():
    series = make(trending(40), "BTCUSDT")
    history = view(series)
    base = Tsmom(["BTCUSDT"], tsmom_params())(history)
    for classification in ("Greed", "Neutral", "Fear", "Extreme Fear"):
        strategy = TsmomFngFilter(
            ["BTCUSDT"], tsmom_params(), [(history.timestamp, 55, classification)], TsmomFngParams()
        )
        assert strategy(history) == base


def test_fng_filter_ignores_future_rows():
    series = make(trending(40), "BTCUSDT")
    history = view(series)
    strategy = TsmomFngFilter(
        ["BTCUSDT"],
        tsmom_params(),
        [(history.timestamp + DAY_MS, 95, "Extreme Greed")],
        TsmomFngParams(),
    )
    assert strategy(history) == Tsmom(["BTCUSDT"], tsmom_params())(history)


def test_fng_filter_no_signal_stays_empty():
    series = make(list(reversed(trending(40))), "BTCUSDT")
    strategy = TsmomFngFilter(
        ["BTCUSDT"], tsmom_params(), [(39 * DAY_MS, 90, "Extreme Greed")], TsmomFngParams()
    )
    assert strategy(view(series)) == {}


def test_load_fng_parses_and_sorts(tmp_path):
    path = tmp_path / "fng.csv"
    path.write_text(
        "timestamp,value,classification\n2000,80,Extreme Greed\n1000,20,Fear\nbad,x,y\n",
        encoding="utf-8",
    )
    assert load_fng(path) == [(1000, 20, "Fear"), (2000, 80, "Extreme Greed")]


# ─── funding meta-label ──────────────────────────────
def test_funding_filter_halves_symbol_when_trailing_mean_is_extreme():
    series = make(trending(40), "BTCUSDT")
    history = view(series)
    base = Tsmom(["BTCUSDT"], tsmom_params())(history)
    ts = history.timestamp
    funding = {"BTCUSDT": {ts - 16 * 3_600_000: 0.0004, ts - 8 * 3_600_000: 0.0004, ts: 0.0004}}
    strategy = TsmomFundingFilter(["BTCUSDT"], tsmom_params(), funding, TsmomFundingParams())
    assert strategy(history) == {"BTCUSDT": base["BTCUSDT"] * 0.5}


def test_funding_filter_leaves_normal_or_missing_funding_unchanged():
    series = make(trending(40), "BTCUSDT")
    history = view(series)
    base = Tsmom(["BTCUSDT"], tsmom_params())(history)
    ts = history.timestamp
    low = TsmomFundingFilter(
        ["BTCUSDT"], tsmom_params(), {"BTCUSDT": {ts: 0.0001}}, TsmomFundingParams()
    )(history)
    assert low == base
    missing = TsmomFundingFilter(["BTCUSDT"], tsmom_params(), {}, TsmomFundingParams())(history)
    assert missing == base


def test_funding_filter_ignores_events_outside_trailing_window():
    series = make(trending(40), "BTCUSDT")
    history = view(series)
    base = Tsmom(["BTCUSDT"], tsmom_params())(history)
    ts = history.timestamp
    old = TsmomFundingFilter(
        ["BTCUSDT"], tsmom_params(), {"BTCUSDT": {ts - DAY_MS: 0.0009}}, TsmomFundingParams()
    )(history)
    future = TsmomFundingFilter(
        ["BTCUSDT"], tsmom_params(), {"BTCUSDT": {ts + 8 * 3_600_000: 0.0009}}, TsmomFundingParams()
    )(history)
    assert old == base
    assert future == base


def test_combined_overlay_funding_halves_extreme_funding_weights():
    series = {**make(trending(80), "AAA"), **make(trending(80, slope=0.3), "BBB")}
    history = view(series)
    overlay = TsmomPortfolioOverlay(["AAA", "BBB"], overlay_params(vol_window=15))
    overlay_weights = overlay(history)
    assert set(overlay_weights) == {"AAA", "BBB"}
    funding = {"AAA": {history.timestamp: 0.0005}, "BBB": {history.timestamp: 0.0001}}
    combined = TsmomOverlayFunding(
        ["AAA", "BBB"],
        overlay_params=overlay_params(vol_window=15),
        funding_by_symbol=funding,
        funding_params=TsmomFundingParams(),
    )
    weights = combined(history)
    assert weights["AAA"] == pytest.approx(overlay_weights["AAA"] * 0.5)
    assert weights["BBB"] == pytest.approx(overlay_weights["BBB"])


def test_combined_without_extreme_funding_matches_overlay():
    series = {**make(trending(80), "AAA"), **make(trending(80, slope=0.3), "BBB")}
    history = view(series)
    overlay = TsmomPortfolioOverlay(["AAA", "BBB"], overlay_params(vol_window=15))
    combined = TsmomOverlayFunding(
        ["AAA", "BBB"],
        overlay_params=overlay_params(vol_window=15),
        funding_by_symbol={"AAA": {history.timestamp: 0.0001}},
        funding_params=TsmomFundingParams(),
    )
    assert combined(history) == overlay(history)


# ─── portfolio-vol overlay ───────────────────────────
def overlay_params(**overrides) -> TsmomOverlayParams:
    base = TsmomOverlayParams(
        lookbacks=(5, 10), vol_window=5, target_vol=0.10, periods_per_year=365.0, max_weight=0.5, max_total_weight=1.0
    )
    return TsmomOverlayParams(**{**base.__dict__, **overrides})


def test_overlay_allocates_active_symbols_within_caps():
    series = {**make(trending(50), "AAA"), **make(trending(50, slope=0.3), "BBB")}
    strategy = TsmomPortfolioOverlay(["AAA", "BBB"], overlay_params())
    weights = strategy(view(series))
    assert set(weights) == {"AAA", "BBB"}
    assert all(0 < weight <= 0.5 for weight in weights.values())
    assert sum(weights.values()) <= 1.0 + 1e-9


def test_overlay_target_vol_scales_exposure_down():
    series = {**make(trending(50), "AAA"), **make(trending(50, slope=0.3), "BBB")}
    high = TsmomPortfolioOverlay(["AAA", "BBB"], overlay_params(target_vol=0.50))(view(series))
    low = TsmomPortfolioOverlay(["AAA", "BBB"], overlay_params(target_vol=0.01))(view(series))
    assert sum(low.values()) < sum(high.values())


def test_overlay_downtrend_is_empty():
    series = make(list(reversed(trending(50))), "AAA")
    strategy = TsmomPortfolioOverlay(["AAA"], overlay_params())
    assert strategy(view(series)) == {}


def test_overlay_does_not_look_ahead():
    series = {
        **make(trending(120, slope=0.15, noise=1.5), "AAA"),
        **make(trending(120, slope=0.12, noise=1.0), "BBB"),
    }
    strategy = TsmomPortfolioOverlay(["AAA", "BBB"], overlay_params(vol_window=10))
    config = Config(fee_rate=0.0, slippage=0.0, max_weight=0.5, rebalance_threshold=0.01)
    original = run_backtest(series, strategy, config)
    cut_index = 80
    cut_timestamp = series["AAA"][cut_index].timestamp
    scrambled = run_backtest(scramble_after(series, cut_timestamp), strategy, config)
    assert original.weights[: cut_index + 1] == scrambled.weights[: cut_index + 1]
    assert original.equity[: cut_index + 1] == scrambled.equity[: cut_index + 1]
