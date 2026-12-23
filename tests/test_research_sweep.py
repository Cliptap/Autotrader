from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from statistics import variance

import pytest

import research_sweep as sweep_cli
from research.engine import Bar, Config
from research.metrics import deflated_sharpe, kurtosis, skewness
from research.sweep import (
    config_label,
    expand_grid,
    parse_grid_json,
    parse_param_specs,
    parse_param_values,
    render_sweep_markdown,
    run_sweep,
)
from research.trials import read_trials, record_trial

DAY_MS = 86_400_000
START_MS = 1_600_732_800_000  # 2020-09-22T00:00:00Z


def make_bars(closes: list[float], start_ms: int = START_MS) -> list[Bar]:
    bars: list[Bar] = []
    for index, close in enumerate(closes):
        timestamp = start_ms + index * DAY_MS
        bars.append(
            Bar(
                timestamp=timestamp,
                open=close,
                high=close * 1.01,
                low=close * 0.99,
                close=close,
                volume=1.0,
                available_at=timestamp + DAY_MS - 1,
            )
        )
    return bars


def make_series(n: int = 120) -> dict[str, list[Bar]]:
    aaa = [100.0 * (1.005 ** i) * (1 + 0.01 * math.sin(i * 1.7)) for i in range(n)]
    bbb = [100.0 * (0.995 ** i) * (1 + 0.01 * math.sin(i * 1.3)) for i in range(n)]
    return {"AAA": make_bars(aaa), "BBB": make_bars(bbb)}


def hold(symbol: str, weight: float = 0.5):
    def strategy(history):
        return {symbol: weight}

    return strategy


def write_klines_csv(path, closes: list[float], start_ms: int = START_MS) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["timestamp,available_at,open,high,low,close,volume"]
    for index, close in enumerate(closes):
        timestamp = start_ms + index * DAY_MS
        lines.append(
            f"{timestamp},{timestamp + DAY_MS - 1},{close},{close * 1.02},"
            f"{close * 0.98},{close},10"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ─── grid parsing / expansion ─────────────────────────
def test_parse_param_values_types_and_alternatives():
    assert parse_param_values("lookbacks", "10,20,40|20,40,80") == [
        (10, 20, 40),
        (20, 40, 80),
    ]
    assert parse_param_values("lookbacks", "20,40,80") == [(20, 40, 80)]
    assert parse_param_values("lookbacks", "(5,10)|(10,20)") == [(5, 10), (10, 20)]
    assert parse_param_values("vol_target", "0.1,0.2") == [0.1, 0.2]
    assert parse_param_values("vol_target", "0.1|0.2") == [0.1, 0.2]
    assert parse_param_values("vol_window", "10,20") == [10, 20]
    assert parse_param_values("top_k", "1|2") == [1, 2]
    assert parse_param_values("fng_class", "Extreme Greed|Neutral") == [
        "Extreme Greed",
        "Neutral",
    ]
    with pytest.raises(ValueError):
        parse_param_values("lookbacks", "abc")
    with pytest.raises(ValueError):
        parse_param_values("vol_target", "fast")


def test_parse_param_specs_and_expand_grid_is_deterministic():
    grid = parse_param_specs(
        [
            "lookbacks=10,20|20,40",
            "vol_target=0.1,0.2",
            "top_k=1,2",
        ]
    )
    assert grid == {
        "lookbacks": [(10, 20), (20, 40)],
        "vol_target": [0.1, 0.2],
        "top_k": [1, 2],
    }
    combos = expand_grid(grid)
    assert len(combos) == 8
    assert combos[0] == {"lookbacks": (10, 20), "vol_target": 0.1, "top_k": 1}
    assert combos[-1] == {"lookbacks": (20, 40), "vol_target": 0.2, "top_k": 2}
    assert expand_grid({}) == [{}]
    assert config_label(combos[0]) == "lookbacks=10,20 vol_target=0.1 top_k=1"
    with pytest.raises(ValueError):
        parse_param_specs(["lookbacks"])
    with pytest.raises(ValueError):
        expand_grid({"vol_target": []})


def test_parse_grid_json_inline_and_file(tmp_path):
    inline = parse_grid_json(
        '{"lookbacks": [[10, 20], [20, 40]], "vol_target": [0.1, 0.2], "top_k": 1}'
    )
    assert inline == {
        "lookbacks": [(10, 20), (20, 40)],
        "vol_target": [0.1, 0.2],
        "top_k": [1],
    }
    assert len(expand_grid(inline)) == 4

    flat = parse_grid_json('{"lookbacks": [20, 40, 80]}')
    assert flat == {"lookbacks": [(20, 40, 80)]}

    grid_file = tmp_path / "grid.json"
    grid_file.write_text('{"vol_target": [0.15, 0.3], "lookbacks": [10, 20]}', encoding="utf-8")
    from_file = parse_grid_json(grid_file)
    assert from_file["lookbacks"] == [(10, 20)]
    assert from_file["vol_target"] == [0.15, 0.3]

    with pytest.raises(ValueError):
        parse_grid_json('[1, 2, 3]')
    with pytest.raises(ValueError):
        parse_grid_json(str(tmp_path / "missing.json"))


# ─── sweep core ───────────────────────────────────────
def test_run_sweep_deterministic_pbo_and_shared_timeline(tmp_path):
    series = make_series(120)
    strategies = {
        "good": hold("AAA", 0.5),
        "bad": hold("BBB", 0.5),
    }
    config = Config(initial_cash=10_000.0, fee_rate=0.0, slippage=0.0, max_weight=1.0)
    missing_trials = tmp_path / "missing.jsonl"
    first = run_sweep(series, strategies, config=config, blocks=4, trial_path=missing_trials)
    assert first["bars"] == 120
    assert len(first["configs"]) == 2
    assert {entry["name"] for entry in first["configs"]} == {"good", "bad"}
    for entry in first["configs"]:
        assert entry["metrics"]["periods"] == 119
        assert entry["trades"] >= 1
        assert "total_return" in entry["metrics"]
        assert "sharpe" in entry["metrics"]
        assert "max_drawdown" in entry["metrics"]
        assert "dsr" in entry["deflated_sharpe"]
        assert len(first["returns"][entry["name"]]) == 119
        assert len(first["equity"][entry["name"]]) == 120
    assert first["pbo"] is not None
    assert first["pbo"]["pbo"] == 0.0
    assert first["trial_accounting"]["sweep_configs"] == 2
    assert first["best"] == "good"

    second = run_sweep(series, strategies, config=config, blocks=4, trial_path=missing_trials)
    assert first == second
    assert not missing_trials.exists()


def test_run_sweep_pbo_none_when_insufficient(tmp_path):
    series = {"AAA": make_bars([100.0 + i for i in range(10)])}
    strategies = {"a": hold("AAA", 0.5), "b": hold("AAA", 0.25)}
    result = run_sweep(
        series,
        strategies,
        blocks=8,
        trial_path=tmp_path / "missing.jsonl",
    )
    assert result["pbo"] is None

    single = run_sweep(
        {"AAA": make_bars([100.0 + i for i in range(20)])},
        {"only": hold("AAA", 0.5)},
        blocks=4,
        trial_path=tmp_path / "missing.jsonl",
    )
    assert single["pbo"] is None
    assert single["trial_accounting"]["sweep_configs"] == 1


def test_run_sweep_rejects_bad_blocks():
    series = make_series(20)
    with pytest.raises(ValueError):
        run_sweep(series, {"a": hold("AAA")}, blocks=3)
    with pytest.raises(ValueError):
        run_sweep(series, {})


def test_dsr_trial_accounting_combines_registry_and_sweep(tmp_path):
    trials_path = tmp_path / "trials.jsonl"
    record_trial(
        "h1",
        {"p": 1},
        {"bars": 10},
        {"sharpe_per_period": 0.012},
        "pending",
        path=trials_path,
    )
    record_trial(
        "h2",
        {"p": 2},
        {"bars": 10},
        {"sharpe_per_period": 0.028},
        "pending",
        path=trials_path,
    )
    before = trials_path.read_text(encoding="utf-8")

    series = make_series(120)
    strategies = {"good": hold("AAA", 0.5), "bad": hold("BBB", 0.5)}
    config = Config(fee_rate=0.0, slippage=0.0, max_weight=1.0)
    result = run_sweep(
        series,
        strategies,
        config=config,
        blocks=4,
        trial_path=trials_path,
    )

    accounting = result["trial_accounting"]
    assert accounting["registry_trials"] == 2
    assert accounting["sweep_configs"] == 2
    assert accounting["total_trials"] == 4
    sweep_sharpes = [
        entry["sharpe_per_period"]
        for entry in result["configs"]
        if entry["sharpe_per_period"] is not None
    ]
    expected_variance = variance([0.012, 0.028] + sweep_sharpes)
    assert accounting["sharpe_variance"] == pytest.approx(expected_variance)

    for entry in result["configs"]:
        returns = result["returns"][entry["name"]]
        expected = deflated_sharpe(
            entry["sharpe_per_period"] or 0.0,
            len(returns),
            skewness(returns),
            kurtosis(returns),
            trials=4,
            trial_sr_variance=expected_variance,
        )
        assert entry["deflated_sharpe"] == pytest.approx(expected)

    # Read-only with respect to the registry.
    assert trials_path.read_text(encoding="utf-8") == before
    assert len(read_trials(trials_path)) == 2


def test_sweep_family_uses_only_registry_trials_from_that_family(tmp_path):
    trials_path = tmp_path / "trials.jsonl"
    record_trial(
        "tsmom crypto prior",
        {"strategy": "tsmom"},
        {"interval": "1d", "market": "spot"},
        {"sharpe_per_period": 0.05},
        "pending",
        path=trials_path,
    )
    record_trial(
        "carry prior (other family)",
        {"strategy": "funding_carry_rebalanced"},
        {"interval": "1d"},
        {"sharpe_per_period": 0.17},
        "candidate",
        path=trials_path,
    )
    series = make_series(120)
    strategies = {"good": hold("AAA", 0.5), "bad": hold("BBB", 0.5)}
    result = run_sweep(
        series,
        strategies,
        config=Config(fee_rate=0.0, slippage=0.0, max_weight=1.0),
        blocks=4,
        trial_path=trials_path,
        family="tsmom_crypto_1d",
    )
    accounting = result["trial_accounting"]
    assert accounting["family"] == "tsmom_crypto_1d"
    assert accounting["registry_trials"] == 1
    assert accounting["total_trials"] == 3
    sweep_sharpes = [
        entry["sharpe_per_period"]
        for entry in result["configs"]
        if entry["sharpe_per_period"] is not None
    ]
    assert accounting["sharpe_variance"] == pytest.approx(variance([0.05] + sweep_sharpes))


# ─── markdown report ──────────────────────────────────
def test_render_sweep_markdown_contains_metrics_pbo_and_accounting(tmp_path):
    series = make_series(120)
    config = Config(fee_rate=0.0, slippage=0.0, max_weight=1.0)
    result = run_sweep(
        series,
        {"good": hold("AAA", 0.5), "bad": hold("BBB", 0.5)},
        config=config,
        blocks=4,
        trial_path=tmp_path / "missing.jsonl",
    )
    report = render_sweep_markdown(
        result,
        strategy="custom",
        symbols=["AAA", "BBB"],
        interval="1d",
    )
    assert report.startswith("# Parameter sweep — custom")
    assert "Strategy: `custom`" in report
    assert "Symbols: AAA, BBB" in report
    assert "Interval: `1d`" in report
    assert "Bars: 120" in report
    assert "PBO (CSCV): 0.000" in report
    assert "DSR trial accounting: N=2 (registry 0 + sweep 2)" in report
    assert "Best by Sharpe: `good`" in report
    assert "| Configuración | Retorno total | CAGR | Vol anual | Sharpe | Max DD | Trades | DSR |" in report
    assert "| good |" in report and "| bad |" in report

    single = run_sweep(
        {"AAA": make_bars([100.0 + i for i in range(20)])},
        {"only": hold("AAA", 0.5)},
        blocks=4,
        trial_path=tmp_path / "missing.jsonl",
    )
    single_report = render_sweep_markdown(single, strategy="custom")
    assert "PBO (CSCV): n/a" in single_report
    assert "| only |" in single_report


def test_render_sweep_markdown_handles_missing_values():
    fake = {
        "bars": 2,
        "start_timestamp": START_MS,
        "end_timestamp": START_MS + DAY_MS,
        "configs": [
            {
                "name": "flat",
                "metrics": {
                    "total_return": 0.0,
                    "cagr": None,
                    "annual_volatility": 0.0,
                    "sharpe": None,
                    "max_drawdown": 0.0,
                },
                "trades": 0,
                "deflated_sharpe": {"dsr": None},
            }
        ],
        "pbo": None,
        "best": "flat",
        "trial_accounting": {
            "total_trials": 1,
            "registry_trials": 0,
            "sweep_configs": 1,
            "sharpe_variance": 0.0,
        },
    }
    report = render_sweep_markdown(fake)
    assert "| flat |" in report
    assert "n/a" in report


# ─── CLI ──────────────────────────────────────────────
def test_sweep_cli_json_report_and_no_registry_write(tmp_path, capsys):
    data = tmp_path / "history"
    aaa = [100.0 * (1.003 ** i) * (1 + 0.012 * (1 if i % 2 else -1)) for i in range(120)]
    bbb = [100.0 * (1.002 ** i) * (1 - 0.010 * (1 if i % 2 else -1)) for i in range(120)]
    write_klines_csv(data / "klines" / "spot" / "AAAUSDT" / "1d.csv", aaa)
    write_klines_csv(data / "klines" / "spot" / "BBBUSDT" / "1d.csv", bbb)
    out = tmp_path / "reports" / "sweep.md"
    trials_path = tmp_path / "trials.jsonl"
    code = sweep_cli.main(
        [
            "--data",
            str(data),
            "--symbols",
            "AAAUSDT,BBBUSDT",
            "--interval",
            "1d",
            "--strategy",
            "tsmom",
            "--param",
            "lookbacks=5,10|10,20",
            "--param",
            "vol_target=0.2,0.3",
            "--blocks",
            "4",
            "--out",
            str(out),
            "--trials-path",
            str(trials_path),
            "--json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["strategy"] == "tsmom"
    assert payload["symbols"] == ["AAAUSDT", "BBBUSDT"]
    assert len(payload["configs"]) == 4
    assert payload["pbo"] is not None
    accounting = payload["trial_accounting"]
    assert accounting["registry_trials"] == 0
    assert accounting["sweep_configs"] == 4
    assert accounting["total_trials"] == 4
    assert all(len(returns) == payload["bars"] - 1 for returns in payload["returns"].values())
    assert out.is_file()
    report = out.read_text(encoding="utf-8")
    assert "PBO (CSCV):" in report
    assert "lookbacks=5,10" in report
    assert not trials_path.exists()


def test_sweep_cli_records_into_injected_trial_path(tmp_path, capsys):
    data = tmp_path / "history"
    closes = [100.0 * (1.003 ** i) * (1 + 0.012 * (1 if i % 2 else -1)) for i in range(120)]
    write_klines_csv(data / "klines" / "spot" / "AAAUSDT" / "1d.csv", closes)
    trials_path = tmp_path / "trials.jsonl"
    code = sweep_cli.main(
        [
            "--data",
            str(data),
            "--symbols",
            "AAAUSDT",
            "--interval",
            "1d",
            "--strategy",
            "tsmom",
            "--param",
            "lookbacks=10,20",
            "--param",
            "vol_target=0.3",
            "--blocks",
            "4",
            "--trials-path",
            str(trials_path),
            "--record",
            "--verdict",
            "pending",
            "--notes",
            "unit test",
            "--json",
        ]
    )
    assert code == 0
    capsys.readouterr()
    trials = read_trials(trials_path)
    assert len(trials) == 1
    trial = trials[0]
    assert trial["params"]["strategy"] == "tsmom"
    assert trial["params"]["lookbacks"] == (10, 20) or trial["params"]["lookbacks"] == [10, 20]
    assert trial["verdict"] == "pending"
    assert "sharpe_per_period" in trial["result"]
    assert "dsr" in trial["result"]
    assert trial["data"]["start"] == "2020-09-22"
    assert trial["data"]["end"] == datetime.fromtimestamp(
        (START_MS + 119 * DAY_MS) / 1000, tz=timezone.utc
    ).date().isoformat()


def test_sweep_cli_rejects_unknown_param(tmp_path, capsys):
    code = sweep_cli.main(
        [
            "--data",
            str(tmp_path),
            "--symbols",
            "BTCUSDT",
            "--strategy",
            "tsmom",
            "--param",
            "nope=1,2",
        ]
    )
    assert code == 2
    assert "parámetro desconocido" in capsys.readouterr().err
