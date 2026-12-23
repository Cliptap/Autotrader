from __future__ import annotations

import math

import pytest

from research import data as rdata
from research import metrics as rm
from research import trials as rt


# ─── basic metrics ────────────────────────────────────
def test_returns_from_equity():
    assert rm.returns_from_equity([100, 110, 99]) == pytest.approx([0.10, -0.10])


def test_max_drawdown():
    assert rm.max_drawdown([100, 120, 90, 130]) == pytest.approx(0.25)
    assert rm.max_drawdown([100, 110, 120]) == 0.0


def test_performance_basic():
    result = rm.performance([100, 110, 99, 121], periods_per_year=4)
    assert result["total_return"] == pytest.approx(0.21)
    assert result["max_drawdown"] == pytest.approx(0.10)
    assert result["periods"] == 3


def test_sharpe_is_none_for_constant_returns():
    assert rm.sharpe_per_period([0.01, 0.01, 0.01]) is None


def test_sharpe_positive_for_positive_returns():
    sr = rm.sharpe_per_period([0.01, 0.02, 0.015, 0.005])
    assert sr is not None and sr > 0


# ─── deflated sharpe ──────────────────────────────────
def test_single_trial_dsr_equals_psr_zero():
    returns = [0.01, -0.005, 0.02, 0.0, 0.015, -0.01, 0.03, 0.005]
    sr = rm.sharpe_per_period(returns)
    result = rm.deflated_sharpe(sr, len(returns), rm.skewness(returns), rm.kurtosis(returns), trials=1)
    assert result["sr0"] == 0.0
    assert result["dsr"] == pytest.approx(result["psr_zero"])


def test_dsr_decreases_with_more_trials():
    returns = [0.01, -0.005, 0.02, 0.0, 0.015, -0.01, 0.03, 0.005]
    sr = rm.sharpe_per_period(returns)
    one = rm.deflated_sharpe(sr, len(returns), 0.0, 3.0, trials=1)
    many = rm.deflated_sharpe(sr, len(returns), 0.0, 3.0, trials=100, trial_sr_variance=0.01)
    assert many["sr0"] > 0
    assert many["dsr"] < one["dsr"]


def test_dsr_matches_bailey_lopez_de_prado_example():
    # Treasury auction strategy: annual SR 2.5, 5 years of daily data,
    # N = 100 trials, variance of trial SRs = 0.5 annual, skew -3, kurtosis 10.
    periods = 252
    sr = 2.5 / math.sqrt(periods)
    variance = 0.5 / periods
    result = rm.deflated_sharpe(sr, 1250, -3.0, 10.0, trials=100, trial_sr_variance=variance)
    assert result["sr0"] == pytest.approx(0.1132, rel=0.01)
    assert result["dsr"] == pytest.approx(0.9004, abs=0.01)


# ─── PBO ──────────────────────────────────────────────
def test_pbo_returns_none_with_one_trial():
    assert rm.pbo({"a": [0.01, -0.01] * 4}) is None


def test_pbo_rejects_odd_blocks():
    with pytest.raises(ValueError):
        rm.pbo({"a": [0.01] * 8, "b": [0.02] * 8}, blocks=3)


def test_pbo_zero_for_dominant_strategy():
    good = [0.02, 0.03, 0.01, 0.025, 0.015, 0.02, 0.03, 0.01]
    bad = [-0.01, -0.02, -0.015, -0.005, -0.02, -0.01, -0.005, -0.015]
    result = rm.pbo({"good": good, "bad": bad}, blocks=4)
    assert result["pbo"] == 0.0


def test_pbo_high_when_winner_flips():
    a = [1.0, 1.1, 1.0, 0.9, -1.0, -1.1, -1.0, -0.9]
    b = [-1.0, -1.1, -1.0, -0.9, 1.0, 1.1, 1.0, 0.9]
    result = rm.pbo({"a": a, "b": b}, blocks=4)
    assert result["pbo"] >= 0.5


# ─── regimes ──────────────────────────────────────────
def test_regime_breakdown_groups_by_label():
    result = rm.regime_breakdown([0.1, -0.1, 0.2], ["bull", "bear", "bull"])
    assert result["bull"]["periods"] == 2
    assert result["bull"]["hit_rate"] == 1.0
    assert result["bear"]["mean_return"] == pytest.approx(-0.1)


def test_classify_trend_labels_after_window():
    labels = rm.classify_trend([1.0, 2.0, 3.0, 4.0], window=3)
    assert labels[0] is None and labels[1] is None
    assert labels[2] == "bull"
    labels = rm.classify_trend([4.0, 3.0, 2.0, 1.0], window=3)
    assert labels[3] == "bear"


# ─── trials ───────────────────────────────────────────
def test_trial_registry_roundtrip_and_stats(tmp_path):
    path = tmp_path / "trials.jsonl"
    rt.record_trial("h1", {"p": 1}, {"bars": 10}, {"sharpe_per_period": 0.1}, "reject", path=path)
    rt.record_trial("h2", {"p": 2}, {"bars": 10}, {"sharpe_per_period": 0.3}, "pending", path=path)
    trials = rt.read_trials(path)
    assert [trial["hypothesis"] for trial in trials] == ["h1", "h2"]
    stats = rt.trial_stats(path)
    assert stats["n"] == 2
    assert stats["sharpe_variance"] == pytest.approx(0.02)


def test_trial_registry_missing_file(tmp_path):
    assert rt.read_trials(tmp_path / "nope.jsonl") == []
    assert rt.trial_stats(tmp_path / "nope.jsonl")["n"] == 0


def test_family_inference_groups_comparable_searches():
    assert rt.infer_family("tsmom", "1d", market="spot") == "tsmom_crypto_1d"
    assert rt.infer_family("tsmom_overlay", "1d", market="spot") == "tsmom_crypto_1d"
    assert rt.infer_family("tsmom", "1h", market="spot") == "tsmom_crypto_1h"
    assert rt.infer_family("tsmom", "1d", market="stocks") == "tsmom_stocks_1d"
    assert rt.infer_family("mop", "1d", market="stocks") == "mop_stocks_1d"
    assert rt.infer_family("meanrev", "5m", market="spot") == "meanrev_crypto_5m"
    assert rt.infer_family("funding_carry_rebalanced", "1d") == "funding_carry_crypto_1d"
    assert rt.infer_family("stablecoin_flow", "1d", market="spot") == "stablecoin_flow_crypto_1d"
    assert (
        rt.infer_family(None, "1d", source="alpha_bazaar+yahoo", hypothesis="P6.1: ...")
        == "social_consensus"
    )


def test_trial_stats_filters_by_family_and_counts_valid_sharpes_only(tmp_path):
    path = tmp_path / "trials.jsonl"
    rt.record_trial(
        "tsmom crypto 1",
        {"strategy": "tsmom"},
        {"interval": "1d", "market": "spot"},
        {"sharpe_per_period": 0.05},
        "pending",
        path=path,
    )
    rt.record_trial(
        "tsmom crypto 2",
        {"strategy": "tsmom_overlay"},
        {"interval": "1d", "market": "spot"},
        {"sharpe_per_period": 0.07},
        "pending",
        path=path,
    )
    rt.record_trial(
        "tsmom stocks",
        {"strategy": "tsmom"},
        {"interval": "1d", "market": "stocks"},
        {"sharpe_per_period": -0.10},
        "reject",
        path=path,
    )
    rt.record_trial(
        "carry without result",
        {"strategy": "funding_carry_rebalanced"},
        {"interval": "1d"},
        {"sharpe_per_period": None},
        "pending",
        path=path,
    )
    assert [trial["family"] for trial in rt.read_trials(path)] == [
        "tsmom_crypto_1d",
        "tsmom_crypto_1d",
        "tsmom_stocks_1d",
        "funding_carry_crypto_1d",
    ]
    crypto = rt.trial_stats(path, family="tsmom_crypto_1d")
    assert crypto["n"] == 2
    assert crypto["records"] == 2
    assert crypto["sharpe_variance"] == pytest.approx(0.0002)
    stocks = rt.trial_stats(path, family="tsmom_stocks_1d")
    assert stocks["n"] == 1 and stocks["sharpe_variance"] == 0.0
    no_sharpe = rt.trial_stats(path, family="funding_carry_crypto_1d")
    assert no_sharpe["n"] == 0 and no_sharpe["records"] == 1


def test_load_funding_csv(tmp_path):
    path = tmp_path / "BTCUSDT.csv"
    path.write_text(
        "timestamp,interval_hours,funding_rate\n1735689600000,8,0.0001\n1735718400000,8,-0.0002\n",
        encoding="utf-8",
    )
    rates = rdata.load_funding(path)
    assert rates[1735689600000] == pytest.approx(0.0001)
    assert rates[1735718400000] == pytest.approx(-0.0002)


# ─── data loader ──────────────────────────────────────
def test_load_klines_from_fetch_history_csv(tmp_path):
    path = tmp_path / "1h.csv"
    path.write_text(
        "timestamp,available_at,open,high,low,close,volume\n"
        "1735689600000,1735693199999,100,101,99,100.5,10\n"
        "1735693200000,1735696799999,100.5,102,100,101,12\n",
        encoding="utf-8",
    )
    bars = rdata.load_klines(path)
    assert len(bars) == 2
    assert bars[0].timestamp == 1735689600000
    assert bars[0].available_at == 1735693199999
    assert bars[1].close == 101.0


def test_load_symbols_layout(tmp_path):
    symbol_dir = tmp_path / "klines" / "spot" / "BTCUSDT"
    symbol_dir.mkdir(parents=True)
    (symbol_dir / "1d.csv").write_text(
        "timestamp,available_at,open,high,low,close,volume\n1735689600000,1735775999999,1,2,0.5,1.5,3\n",
        encoding="utf-8",
    )
    series = rdata.load_symbols(tmp_path, ["BTCUSDT"], "1d")
    assert len(series["BTCUSDT"]) == 1
