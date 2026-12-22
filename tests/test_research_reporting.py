from __future__ import annotations

import csv
import json

import pytest

import research_backtest as backtest_cli
from research.reporting import (
    PNG_SIGNATURE,
    _write_equity_png_stdlib,
    write_equity_csv,
    write_equity_png,
)
from research.trials import read_trials

DAY_MS = 86_400_000
START_MS = 1_600_732_800_000  # 2020-09-22T00:00:00Z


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


def synthetic_closes(n: int = 60, drift: float = 0.004) -> list[float]:
    return [
        100.0 * (1 + drift) ** i * (1 + 0.01 * (1 if i % 2 else -1))
        for i in range(n)
    ]


def make_data_dir(tmp_path, symbols: dict[str, list[float]]):
    data = tmp_path / "history"
    for symbol, closes in symbols.items():
        write_klines_csv(data / "klines" / "spot" / symbol / "1d.csv", closes)
    return data


# ─── CSV ──────────────────────────────────────────────
def test_write_equity_csv_without_benchmark(tmp_path):
    timeline = [START_MS + index * DAY_MS for index in range(3)]
    target = tmp_path / "nested" / "equity.csv"
    returned = write_equity_csv(target, timeline, [10_000.0, 10_100.0, 10_050.0])
    assert returned == target
    with target.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == ["timestamp_ms", "datetime_utc", "equity"]
        rows = list(reader)
    assert len(rows) == 3
    assert int(rows[0]["timestamp_ms"]) == timeline[0]
    assert rows[0]["datetime_utc"].startswith("2020-09-22T00:00:00")
    assert float(rows[1]["equity"]) == pytest.approx(10_100.0)
    assert "benchmark_equity" not in rows[0]


def test_write_equity_csv_with_benchmark(tmp_path):
    timeline = [START_MS + index * DAY_MS for index in range(3)]
    target = tmp_path / "equity.csv"
    write_equity_csv(
        target,
        timeline,
        [10_000.0, 10_100.0, 10_050.0],
        benchmark_equity=[10_000.0, 10_050.0, 10_020.0],
    )
    with target.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == [
            "timestamp_ms",
            "datetime_utc",
            "equity",
            "benchmark_equity",
        ]
        rows = list(reader)
    assert len(rows) == 3
    assert float(rows[2]["benchmark_equity"]) == pytest.approx(10_020.0)


def test_equity_exports_validate_lengths(tmp_path):
    timeline = [START_MS, START_MS + DAY_MS]
    with pytest.raises(ValueError):
        write_equity_csv(tmp_path / "a.csv", timeline, [1.0])
    with pytest.raises(ValueError):
        write_equity_csv(
            tmp_path / "b.csv", timeline, [1.0, 2.0], benchmark_equity=[1.0]
        )
    with pytest.raises(ValueError):
        write_equity_png(tmp_path / "a.png", [], [])
    with pytest.raises(ValueError):
        write_equity_png(
            tmp_path / "b.png", timeline, [1.0, 2.0], benchmark_equity=[1.0]
        )


# ─── PNG ──────────────────────────────────────────────
def test_write_equity_png_produces_valid_png(tmp_path):
    timeline = [START_MS + index * DAY_MS for index in range(30)]
    equity = [10_000.0 + index * 25.0 for index in range(30)]
    benchmark = [10_000.0 + index * 10.0 for index in range(30)]
    target = tmp_path / "charts" / "equity.png"
    returned = write_equity_png(
        target,
        timeline,
        equity,
        benchmark_equity=benchmark,
        benchmark_symbol="BTCUSDT",
        title="test",
    )
    assert returned == target
    data = target.read_bytes()
    assert data.startswith(PNG_SIGNATURE)
    assert b"IHDR" in data
    assert b"IDAT" in data
    assert b"IEND" in data
    assert len(data) > 100


def test_stdlib_png_fallback_is_valid(tmp_path):
    timeline = [START_MS + index * DAY_MS for index in range(12)]
    equity = [100.0, 105.0, 103.0, 110.0, 108.0, 115.0, 112.0, 120.0, 118.0, 125.0, 127.0, 130.0]
    target = tmp_path / "fallback.png"
    _write_equity_png_stdlib(target, timeline, equity, benchmark_equity=[100.0] * 12)
    data = target.read_bytes()
    assert data.startswith(PNG_SIGNATURE)
    assert data.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82")
    assert len(data) > 100

    single = tmp_path / "single.png"
    _write_equity_png_stdlib(single, [START_MS], [10_000.0])
    assert single.read_bytes().startswith(PNG_SIGNATURE)


# ─── research_backtest benchmark + exports ────────────
def run_backtest_cli(args: list[str]):
    return backtest_cli.main(args)


def test_backtest_cli_benchmark_exports_and_record(tmp_path, capsys):
    data = make_data_dir(tmp_path, {"BTCUSDT": synthetic_closes()})
    csv_path = tmp_path / "out" / "equity.csv"
    png_path = tmp_path / "out" / "equity.png"
    trials_path = tmp_path / "trials.jsonl"
    code = run_backtest_cli(
        [
            "--data",
            str(data),
            "--symbols",
            "BTCUSDT",
            "--interval",
            "1d",
            "--strategy",
            "buyhold",
            "--fee",
            "0",
            "--slippage",
            "0",
            "--max-weight",
            "1.0",
            "--max-total-weight",
            "1.0",
            "--benchmark",
            "BTCUSDT",
            "--equity-csv",
            str(csv_path),
            "--equity-png",
            str(png_path),
            "--record",
            "--trials-path",
            str(trials_path),
            "--json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    for key in (
        "strategy",
        "symbols",
        "interval",
        "bars",
        "trades",
        "metrics",
        "deflated_sharpe",
        "trials",
        "regimes",
        "benchmark",
    ):
        assert key in payload
    benchmark = payload["benchmark"]
    assert benchmark is not None
    assert benchmark["symbol"] == "BTCUSDT"
    assert benchmark["total_return"] == pytest.approx(
        benchmark["metrics"]["total_return"]
    )
    assert benchmark["sharpe"] == pytest.approx(benchmark["metrics"]["sharpe"])
    assert benchmark["max_drawdown"] == pytest.approx(
        benchmark["metrics"]["max_drawdown"]
    )
    assert benchmark["total_return"] > 0
    assert benchmark["excess_return"] == pytest.approx(0.0, abs=1e-12)
    assert benchmark["excess_sharpe"] == pytest.approx(0.0, abs=1e-12)

    # CSV pairs strategy and benchmark equity on the same timeline.
    with csv_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert "benchmark_equity" in reader.fieldnames
        rows = list(reader)
    assert len(rows) == payload["bars"]
    assert float(rows[-1]["equity"]) == pytest.approx(
        float(rows[-1]["benchmark_equity"]), rel=1e-6
    )
    assert png_path.read_bytes().startswith(PNG_SIGNATURE)

    trials = read_trials(trials_path)
    assert len(trials) == 1
    result = trials[0]["result"]
    assert result["benchmark_symbol"] == "BTCUSDT"
    assert result["benchmark_total_return"] == pytest.approx(benchmark["total_return"])
    assert result["excess_return"] == pytest.approx(0.0, abs=1e-12)
    assert "excess_sharpe" in result


def test_backtest_cli_loads_benchmark_not_in_symbols(tmp_path, capsys):
    data = make_data_dir(
        tmp_path,
        {
            "ETHUSDT": synthetic_closes(60, drift=0.002),
            "BTCUSDT": synthetic_closes(60, drift=0.005),
        },
    )
    code = run_backtest_cli(
        [
            "--data",
            str(data),
            "--symbols",
            "ETHUSDT",
            "--interval",
            "1d",
            "--strategy",
            "buyhold",
            "--fee",
            "0",
            "--slippage",
            "0",
            "--max-weight",
            "1.0",
            "--max-total-weight",
            "1.0",
            "--benchmark",
            "BTCUSDT",
            "--json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    benchmark = payload["benchmark"]
    assert benchmark is not None
    assert benchmark["symbol"] == "BTCUSDT"
    assert benchmark["total_return"] > payload["metrics"]["total_return"]
    assert benchmark["excess_return"] == pytest.approx(
        payload["metrics"]["total_return"] - benchmark["total_return"]
    )


def test_backtest_cli_missing_benchmark_warns_and_skips(tmp_path, capsys):
    data = make_data_dir(tmp_path, {"ETHUSDT": synthetic_closes()})
    csv_path = tmp_path / "equity.csv"
    png_path = tmp_path / "equity.png"
    code = run_backtest_cli(
        [
            "--data",
            str(data),
            "--symbols",
            "ETHUSDT",
            "--interval",
            "1d",
            "--strategy",
            "buyhold",
            "--benchmark",
            "BTCUSDT",
            "--equity-csv",
            str(csv_path),
            "--equity-png",
            str(png_path),
            "--json",
        ]
    )
    assert code == 0
    captured = capsys.readouterr()
    assert "warning" in captured.err.lower()
    assert "BTCUSDT" in captured.err
    payload = json.loads(captured.out)
    assert payload["benchmark"] is None
    assert payload["bars"] == 60
    with csv_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == ["timestamp_ms", "datetime_utc", "equity"]
        assert len(list(reader)) == 60
    assert png_path.read_bytes().startswith(PNG_SIGNATURE)


def test_backtest_cli_human_output_shows_benchmark(tmp_path, capsys):
    data = make_data_dir(tmp_path, {"BTCUSDT": synthetic_closes()})
    code = run_backtest_cli(
        [
            "--data",
            str(data),
            "--symbols",
            "BTCUSDT",
            "--interval",
            "1d",
            "--strategy",
            "buyhold",
            "--benchmark",
            "BTCUSDT",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "benchmark BTCUSDT" in out
    assert "exceso vs benchmark" in out
