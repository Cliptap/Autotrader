"""Performance metrics, deflated Sharpe, PBO and regime breakdown."""

from __future__ import annotations

import itertools
import math
from statistics import NormalDist

EULER = 0.5772156649015329
_NORMAL = NormalDist()


def returns_from_equity(equity: list[float]) -> list[float]:
    return [
        equity[i] / equity[i - 1] - 1.0
        for i in range(1, len(equity))
        if equity[i - 1] > 0
    ]


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _stdev(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean = _mean(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / (len(values) - 1))


def skewness(returns: list[float]) -> float:
    if len(returns) < 3:
        return 0.0
    mean = _mean(returns)
    m2 = sum((r - mean) ** 2 for r in returns) / len(returns)
    m3 = sum((r - mean) ** 3 for r in returns) / len(returns)
    return m3 / (m2 ** 1.5) if m2 > 0 else 0.0


def kurtosis(returns: list[float]) -> float:
    """Raw kurtosis (normal = 3)."""
    if len(returns) < 4:
        return 3.0
    mean = _mean(returns)
    m2 = sum((r - mean) ** 2 for r in returns) / len(returns)
    m4 = sum((r - mean) ** 4 for r in returns) / len(returns)
    return m4 / (m2 ** 2) if m2 > 0 else 3.0


def sharpe_per_period(returns: list[float]) -> float | None:
    if len(returns) < 2:
        return None
    std = _stdev(returns)
    return _mean(returns) / std if std > 0 else None


def max_drawdown(equity: list[float]) -> float:
    """Maximum peak-to-trough drawdown as a positive fraction (0.25 = 25%)."""
    peak = equity[0] if equity else 0.0
    worst = 0.0
    for value in equity:
        peak = max(peak, value)
        if peak > 0:
            worst = max(worst, (peak - value) / peak)
    return worst


def performance(equity: list[float], periods_per_year: float) -> dict[str, float | None]:
    if len(equity) < 2 or equity[0] <= 0:
        return {"total_return": 0.0}
    returns = returns_from_equity(equity)
    total_return = equity[-1] / equity[0] - 1.0
    years = len(returns) / periods_per_year if periods_per_year else 0.0
    cagr = (equity[-1] / equity[0]) ** (1 / years) - 1 if years > 0 and equity[-1] > 0 else None
    std = _stdev(returns)
    ann_vol = std * math.sqrt(periods_per_year) if std > 0 else 0.0
    sharpe = (_mean(returns) / std * math.sqrt(periods_per_year)) if std > 0 else None
    downside = [r for r in returns if r < 0]
    down_std = _stdev(downside) if len(downside) > 1 else 0.0
    sortino = (_mean(returns) / down_std * math.sqrt(periods_per_year)) if down_std > 0 else None
    drawdown = max_drawdown(equity)
    calmar = (cagr / drawdown) if (cagr is not None and drawdown > 0) else None
    return {
        "total_return": total_return,
        "cagr": cagr,
        "annual_volatility": ann_vol,
        "sharpe": sharpe,
        "sortino": sortino,
        "max_drawdown": drawdown,
        "calmar": calmar,
        "periods": len(returns),
    }


def probabilistic_sharpe(sr: float, n_obs: int, skew: float, kurt: float, benchmark: float = 0.0) -> float:
    """Probability that the true per-period Sharpe exceeds ``benchmark``."""
    if n_obs < 2:
        return 0.0
    variance = 1 - skew * sr + (kurt - 1) / 4 * sr * sr
    if variance <= 0:
        return 0.0
    z = (sr - benchmark) * math.sqrt(n_obs - 1) / math.sqrt(variance)
    return _NORMAL.cdf(z)


def deflated_sharpe(
    sr: float,
    n_obs: int,
    skew: float,
    kurt: float,
    trials: int = 1,
    trial_sr_variance: float = 0.0,
) -> dict[str, float]:
    """Deflated Sharpe Ratio (Bailey & López de Prado 2014).

    ``sr``, ``trial_sr_variance`` and the returned ``sr0`` are per period.
    """
    if trials <= 1 or trial_sr_variance <= 0:
        sr0 = 0.0
    else:
        z1 = _NORMAL.inv_cdf(1 - 1 / trials)
        z2 = _NORMAL.inv_cdf(1 - 1 / (trials * math.e))
        sr0 = math.sqrt(trial_sr_variance) * ((1 - EULER) * z1 + EULER * z2)
    psr_zero = probabilistic_sharpe(sr, n_obs, skew, kurt, benchmark=0.0)
    dsr = probabilistic_sharpe(sr, n_obs, skew, kurt, benchmark=sr0)
    return {"sr0": sr0, "dsr": dsr, "psr_zero": psr_zero}


def pbo(returns_by_trial: dict[str, list[float]], blocks: int = 8) -> dict[str, float | int] | None:
    """Probability of Backtest Overfitting via CSCV.

    Splits the return matrix into ``blocks`` contiguous slices, uses every
    combination of half of them as in-sample and the complement as out-of-sample,
    and counts how often the in-sample winner ranks below the out-of-sample
    median.
    """
    if len(returns_by_trial) < 2:
        return None
    if blocks < 2 or blocks % 2 != 0:
        raise ValueError("blocks debe ser par y >= 2")
    trials = list(returns_by_trial)
    total = min(len(returns_by_trial[name]) for name in trials)
    if total < blocks * 2:
        return None
    trimmed = {name: returns_by_trial[name][:total] for name in trials}
    size = total // blocks
    edges = [index * size for index in range(blocks)] + [blocks * size]

    def slice_returns(name: str, chosen: list[int]) -> list[float]:
        out: list[float] = []
        for block in chosen:
            out.extend(trimmed[name][edges[block] : edges[block + 1]])
        return out

    overfit = 0
    combinations = list(itertools.combinations(range(blocks), blocks // 2))
    for chosen in combinations:
        complement = [block for block in range(blocks) if block not in chosen]
        is_scores = {}
        for name in trials:
            score = sharpe_per_period(slice_returns(name, list(chosen)))
            is_scores[name] = float("-inf") if score is None else score
        winner = max(is_scores, key=is_scores.get)
        oos_scores = {}
        for name in trials:
            score = sharpe_per_period(slice_returns(name, complement))
            oos_scores[name] = float("-inf") if score is None else score
        rank = 1 + sum(1 for name in trials if oos_scores[name] < oos_scores[winner])
        if rank <= len(trials) / 2:
            overfit += 1

    return {
        "pbo": overfit / len(combinations),
        "combinations": len(combinations),
        "blocks": blocks,
        "trials": len(trials),
    }


def regime_breakdown(
    returns: list[float],
    labels: list[str | None],
    periods_per_year: float = 1.0,
) -> dict[str, dict[str, float | None]]:
    groups: dict[str, list[float]] = {}
    for value, label in zip(returns, labels):
        if label is None:
            continue
        groups.setdefault(label, []).append(value)
    result: dict[str, dict[str, float | None]] = {}
    for label, values in sorted(groups.items()):
        std = _stdev(values)
        result[label] = {
            "periods": len(values),
            "mean_return": _mean(values),
            "hit_rate": sum(1 for v in values if v > 0) / len(values) if values else 0.0,
            "sharpe": (_mean(values) / std * math.sqrt(periods_per_year)) if std > 0 else None,
        }
    return result


def classify_trend(closes: list[float], window: int = 200) -> list[str | None]:
    """Label each bar bull/bear by comparing close with its trailing SMA."""
    labels: list[str | None] = []
    running = 0.0
    for index, close in enumerate(closes):
        running += close
        if index >= window:
            running -= closes[index - window]
        if index + 1 < window:
            labels.append(None)
        else:
            sma = running / window
            labels.append("bull" if close >= sma else "bear")
    return labels
