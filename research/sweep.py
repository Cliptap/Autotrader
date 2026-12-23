"""Parameter sweep, PBO and deflated-Sharpe reporting for research backtests.

The core (:func:`run_sweep`) is deterministic and network-free: it receives
already loaded bars and concrete strategy callables and only runs
``research.engine.run_backtest`` over the same aligned timeline for every
configuration.

Trial accounting for DSR
------------------------
``research.metrics.deflated_sharpe`` needs a trial count and the variance of
per-period trial Sharpe ratios. A sweep is itself a family of trials, so every
configuration is deflated with:

* ``trials = family registry entries + number of sweep configs``
* ``trial_sr_variance = sample variance`` of the per-period Sharpe ratios of the
  matching registry trials that store ``result.sharpe_per_period`` plus every
  sweep config that produced a finite Sharpe ratio.

With ``family=None`` the whole registry is used for backwards compatibility;
callers should pass the search-family key from ``research.trials.infer_family``.
The registry is read from ``trial_path`` (``research/trials.jsonl`` by default)
and is never written by this module.
"""

from __future__ import annotations

import itertools
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import variance
from typing import Any, Mapping

from research.engine import Bar, Config, Strategy, align_bars, run_backtest
from research.metrics import (
    deflated_sharpe,
    kurtosis,
    performance,
    pbo,
    returns_from_equity,
    sharpe_per_period,
    skewness,
)
from research.trials import trial_stats

TUPLE_PARAMS = {"lookbacks"}
INT_PARAMS = {"vol_window", "top_k", "mr_window", "max_hold"}
FLOAT_PARAMS = {
    "vol_target",
    "max_weight",
    "max_total_weight",
    "fng_multiplier",
    "funding_threshold",
    "funding_multiplier",
    "mr_entry_z",
    "mr_exit_z",
    "mr_stop",
    "mr_target",
}
STRING_PARAMS = {"fng_class"}

# Parameters that can be swept and forwarded to the shared strategy builder.
SWEEP_PARAM_KEYS = TUPLE_PARAMS | INT_PARAMS | FLOAT_PARAMS | STRING_PARAMS


@dataclass(frozen=True)
class SweepConfig:
    """Named strategy configuration (kept for callers that want metadata)."""

    name: str
    strategy: Strategy
    params: dict[str, Any] | None = None


def _parse_lookbacks(token: str) -> tuple[int, ...]:
    text = token.strip()
    if not text:
        raise ValueError("lookbacks vacío")
    if text.startswith("(") and text.endswith(")"):
        text = text[1:-1].strip()
    parts = [part.strip() for part in text.split(",") if part.strip()]
    if not parts:
        raise ValueError("lookbacks vacío")
    try:
        values = tuple(int(part) for part in parts)
    except ValueError as exc:
        raise ValueError(f"lookbacks inválido: {token!r}") from exc
    if any(value <= 0 for value in values):
        raise ValueError(f"lookbacks debe ser positivo: {token!r}")
    return values


def _parse_scalar(key: str, token: str) -> Any:
    text = token.strip()
    if not text:
        raise ValueError(f"valor vacío para {key}")
    if key in STRING_PARAMS:
        if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
            return text[1:-1]
        return text
    if key in INT_PARAMS:
        try:
            return int(text)
        except ValueError as exc:
            raise ValueError(f"{key} requiere entero, recibido {token!r}") from exc
    if key in FLOAT_PARAMS:
        try:
            return float(text)
        except ValueError as exc:
            raise ValueError(f"{key} requiere número, recibido {token!r}") from exc
    # Unknown keys use a conservative generic coercion (validated later).
    if text.lstrip("-+").isdigit():
        return int(text)
    try:
        return float(text)
    except ValueError:
        return text


def parse_param_values(key: str, raw: str) -> list[Any]:
    """Parse the right-hand side of ``--param key=...`` into grid alternatives.

    ``|`` separates alternatives. For ``lookbacks`` (a tuple parameter) commas
    build the tuple, so ``lookbacks=10,20,40|20,40,80`` yields two tuples. Other
    parameters split on commas, e.g. ``vol_target=0.1,0.2`` yields two floats.
    """
    key = key.strip().replace("-", "_")
    if not key:
        raise ValueError("parámetro vacío")
    raw = raw.strip()
    if not raw:
        raise ValueError(f"valores vacíos para {key}")
    if key in TUPLE_PARAMS:
        parts = raw.split("|")
        values = [_parse_lookbacks(part) for part in parts if part.strip()]
        if not values:
            raise ValueError(f"valores vacíos para {key}")
        return values
    tokens = raw.split("|") if "|" in raw else raw.split(",")
    tokens = [token.strip() for token in tokens if token.strip()]
    if not tokens:
        raise ValueError(f"valores vacíos para {key}")
    return [_parse_scalar(key, token) for token in tokens]


def parse_param_specs(specs: list[str]) -> dict[str, list[Any]]:
    """Parse repeatable ``key=values`` specs into a grid mapping."""
    grid: dict[str, list[Any]] = {}
    for spec in specs:
        if "=" not in spec:
            raise ValueError(f"--param debe ser key=value, recibido {spec!r}")
        key, raw = spec.split("=", 1)
        key = key.strip().replace("-", "_")
        values = parse_param_values(key, raw)
        if key in grid:
            for value in values:
                if value not in grid[key]:
                    grid[key].append(value)
        else:
            grid[key] = values
    return grid


def _coerce_value(key: str, value: Any) -> Any:
    if key in TUPLE_PARAMS:
        if isinstance(value, str):
            return _parse_lookbacks(value)
        if isinstance(value, (list, tuple)):
            try:
                as_tuple = tuple(int(item) for item in value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"lookbacks inválido: {value!r}") from exc
            if any(item <= 0 for item in as_tuple):
                raise ValueError(f"lookbacks debe ser positivo: {value!r}")
            return as_tuple
        if isinstance(value, int):
            return (value,)
        raise ValueError(f"lookbacks inválido: {value!r}")
    if key in INT_PARAMS:
        if isinstance(value, bool):
            raise ValueError(f"{key} requiere entero: {value!r}")
        try:
            return int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{key} requiere entero: {value!r}") from exc
    if key in FLOAT_PARAMS:
        if isinstance(value, bool):
            raise ValueError(f"{key} requiere número: {value!r}")
        try:
            return float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{key} requiere número: {value!r}") from exc
    if key in STRING_PARAMS:
        return str(value)
    return value


def normalize_grid_values(key: str, values: Any) -> list[Any]:
    """Normalize one parameter's grid values into a list of alternatives.

    For tuple parameters a flat list such as ``[20, 40, 80]`` is one lookback
    tuple, while a nested list such as ``[[20, 40], [40, 80]]`` is two
    alternatives.
    """
    key = key.strip().replace("-", "_")
    if key in TUPLE_PARAMS:
        if isinstance(values, str):
            return parse_param_values(key, values)
        if isinstance(values, (list, tuple)) and values and all(
            isinstance(item, (list, tuple)) for item in values
        ):
            return [_coerce_value(key, item) for item in values]
        return [_coerce_value(key, values)]
    if isinstance(values, (list, tuple)):
        if not values:
            raise ValueError(f"valores vacíos para {key}")
        return [_coerce_value(key, value) for value in values]
    return [_coerce_value(key, values)]


def parse_grid_json(source: str | Path) -> dict[str, list[Any]]:
    """Parse a JSON grid object from an inline string or a file path."""
    if isinstance(source, Path):
        text = source.read_text(encoding="utf-8")
    else:
        raw = str(source).strip()
        if raw.startswith("{"):
            text = raw
        else:
            path = Path(raw)
            if not path.is_file():
                raise ValueError(f"grid JSON inválido o archivo inexistente: {raw}")
            text = path.read_text(encoding="utf-8")
    try:
        payload = json.loads(text)
    except ValueError as exc:
        raise ValueError(f"grid JSON inválido: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("grid JSON debe ser un objeto {param: valores}")
    grid: dict[str, list[Any]] = {}
    for raw_key, values in payload.items():
        key = str(raw_key).strip().replace("-", "_")
        if not key:
            raise ValueError("grid JSON contiene una clave vacía")
        grid[key] = normalize_grid_values(key, values)
    return grid


def expand_grid(grid: Mapping[str, list[Any]]) -> list[dict[str, Any]]:
    """Cartesian product of a parameter grid, deterministic in key/value order."""
    keys = list(grid)
    if not keys:
        return [{}]
    alternatives: list[list[Any]] = []
    for key in keys:
        values = list(grid[key])
        if not values:
            raise ValueError(f"valores vacíos para {key}")
        alternatives.append(values)
    return [
        {key: value for key, value in zip(keys, combination)}
        for combination in itertools.product(*alternatives)
    ]


def config_label(params: Mapping[str, Any]) -> str:
    """Stable human-readable name for one sweep configuration."""
    if not params:
        return "defaults"
    parts: list[str] = []
    for key, value in params.items():
        if isinstance(value, tuple):
            rendered = ",".join(str(item) for item in value)
        elif isinstance(value, float):
            rendered = f"{value:g}"
        else:
            rendered = str(value)
        parts.append(f"{key}={rendered}")
    return " ".join(parts)


def run_sweep(
    series: dict[str, list[Bar]],
    strategies: Mapping[str, Strategy],
    config: Config | None = None,
    periods_per_year: float = 365.0,
    blocks: int = 8,
    trial_path: str | Path | None = None,
    params_by_name: Mapping[str, Mapping[str, Any]] | None = None,
    family: str | None = None,
) -> dict[str, Any]:
    """Evaluate several strategies on one aligned price series.

    Returns a dictionary with ``configs`` (per-config metrics, annualized
    Sharpe, per-period Sharpe, DSR and trade count), ``returns`` and ``equity``
    keyed by config name, ``pbo`` (CSCV, or ``None`` when there are fewer than
    two configs or too few returns), ``best`` (highest annualized Sharpe, first
    wins ties) and ``trial_accounting``.
    """
    if not strategies:
        raise ValueError("se requiere al menos una configuración")
    if blocks < 2 or blocks % 2 != 0:
        raise ValueError("blocks debe ser par y >= 2")
    timeline, aligned = align_bars(series)
    config = config or Config()

    entries: list[dict[str, Any]] = []
    returns_by_name: dict[str, list[float]] = {}
    equity_by_name: dict[str, list[float]] = {}
    sweep_sharpes: list[float] = []

    for name, strategy in strategies.items():
        result = run_backtest(aligned, strategy, config)
        if result.timeline != timeline:
            raise ValueError(f"la configuración {name!r} no comparte el timeline alineado")
        returns = returns_from_equity(result.equity)
        metrics = performance(result.equity, periods_per_year)
        per_period = sharpe_per_period(returns)
        if per_period is not None and math.isfinite(per_period):
            sweep_sharpes.append(per_period)
        params = dict(params_by_name.get(name, {})) if params_by_name else {}
        returns_by_name[name] = returns
        equity_by_name[name] = list(result.equity)
        entries.append(
            {
                "name": name,
                "params": params,
                "metrics": metrics,
                "sharpe_per_period": per_period,
                "trades": len(result.trades),
            }
        )

    registry = trial_stats(
        Path(trial_path) if trial_path is not None else None, family=family
    )
    registry_sharpes = [float(value) for value in registry.get("sharpes", [])]
    all_sharpes = registry_sharpes + sweep_sharpes
    sharpe_variance = variance(all_sharpes) if len(all_sharpes) > 1 else 0.0
    registry_trials = int(registry.get("n", 0))
    sweep_configs = len(entries)
    total_trials = registry_trials + sweep_configs

    for entry in entries:
        name = entry["name"]
        returns = returns_by_name[name]
        entry["deflated_sharpe"] = deflated_sharpe(
            entry["sharpe_per_period"] or 0.0,
            len(returns),
            skewness(returns),
            kurtosis(returns),
            trials=max(total_trials, 1),
            trial_sr_variance=sharpe_variance,
        )

    pbo_result = pbo(returns_by_name, blocks=blocks) if len(entries) >= 2 else None

    best_name: str | None = None
    best_key: tuple[bool, float, float] | None = None
    for entry in entries:
        metrics = entry["metrics"]
        sharpe = metrics.get("sharpe")
        total_return = metrics.get("total_return")
        key = (
            sharpe is not None,
            float(sharpe) if sharpe is not None else float("-inf"),
            float(total_return) if total_return is not None else float("-inf"),
        )
        if best_key is None or key > best_key:
            best_key = key
            best_name = entry["name"]

    return {
        "bars": len(timeline),
        "start_timestamp": timeline[0],
        "end_timestamp": timeline[-1],
        "periods_per_year": periods_per_year,
        "configs": entries,
        "returns": returns_by_name,
        "equity": equity_by_name,
        "pbo": pbo_result,
        "best": best_name,
        "trial_accounting": {
            "family": family,
            "registry_trials": registry_trials,
            "sweep_configs": sweep_configs,
            "total_trials": total_trials,
            "registry_sharpes": len(registry_sharpes),
            "sweep_sharpes": len(sweep_sharpes),
            "sharpe_variance": sharpe_variance,
            "blocks": blocks,
        },
    }


def _pct(value: float | None, signed: bool = False) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100:+.2f}%" if signed else f"{value * 100:.2f}%"


def _num(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    return f"{value:.{digits}f}"


def _date(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp / 1000, tz=timezone.utc).date().isoformat()


def render_sweep_markdown(
    sweep: Mapping[str, Any],
    *,
    strategy: str = "",
    symbols: list[str] | None = None,
    interval: str = "",
    title: str | None = None,
) -> str:
    """Render a sweep result as a deterministic Markdown report."""
    heading = title or (f"Parameter sweep — {strategy}" if strategy else "Parameter sweep")
    lines: list[str] = [f"# {heading}", ""]
    if strategy:
        lines.append(f"- Strategy: `{strategy}`")
    if symbols:
        lines.append(f"- Symbols: {', '.join(symbols)}")
    if interval:
        lines.append(f"- Interval: `{interval}`")
    if sweep.get("bars"):
        lines.append(
            f"- Bars: {sweep['bars']} ({_date(sweep['start_timestamp'])} → {_date(sweep['end_timestamp'])})"
        )
    lines.append(f"- Configurations: {len(sweep.get('configs', []))}")
    pbo_result = sweep.get("pbo")
    if pbo_result:
        lines.append(
            f"- PBO (CSCV): {pbo_result['pbo']:.3f} · {pbo_result['combinations']} combinaciones · "
            f"{pbo_result['blocks']} bloques · {pbo_result['trials']} trials"
        )
    else:
        lines.append("- PBO (CSCV): n/a (configs/retornos insuficientes)")
    accounting = sweep.get("trial_accounting", {})
    lines.append(
        "- DSR trial accounting: N={total} (registry {registry} + sweep {sweep_n}) · "
        "varianza Sharpe/período {var:.6g}".format(
            total=accounting.get("total_trials", 0),
            registry=accounting.get("registry_trials", 0),
            sweep_n=accounting.get("sweep_configs", 0),
            var=accounting.get("sharpe_variance", 0.0),
        )
    )
    if sweep.get("best"):
        lines.append(f"- Best by Sharpe: `{sweep['best']}`")
    lines.extend(
        [
            "",
            "## Resultados",
            "",
            "| Configuración | Retorno total | CAGR | Vol anual | Sharpe | Max DD | Trades | DSR |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for entry in sweep.get("configs", []):
        metrics = entry.get("metrics", {})
        label = str(entry.get("name", "")).replace("|", "\\|")
        dsr = entry.get("deflated_sharpe", {}).get("dsr")
        lines.append(
            "| {name} | {ret} | {cagr} | {vol} | {sharpe} | {dd} | {trades} | {dsr} |".format(
                name=label,
                ret=_pct(metrics.get("total_return"), signed=True),
                cagr=_pct(metrics.get("cagr"), signed=True),
                vol=_pct(metrics.get("annual_volatility")),
                sharpe=_num(metrics.get("sharpe")),
                dd=_pct(metrics.get("max_drawdown")),
                trades=entry.get("trades", 0),
                dsr=_num(dsr, 3),
            )
        )
    lines.append("")
    return "\n".join(lines)
