"""Equal-weight multi-sleeve portfolio combination utilities (P10.22)."""

from __future__ import annotations

from datetime import UTC, date, datetime


def daily_returns_from_equity(timeline: list[int], equity: list[float]) -> dict[date, float]:
    """Map daily returns to the date of the later equity point."""
    out: dict[date, float] = {}
    for index in range(1, len(equity)):
        previous = equity[index - 1]
        if previous <= 0:
            continue
        day = datetime.fromtimestamp(timeline[index] / 1000, tz=UTC).date()
        out[day] = equity[index] / previous - 1.0
    return out


def combine_equal_monthly(
    returns_by_sleeve: dict[str, dict[date, float]],
    rebalance_cost: float = 0.0,
) -> dict:
    """Combine sleeve return maps with equal weights, monthly rebalance.

    ``rebalance_cost`` is a one-way cost rate applied to rebalanced notional
    when resetting sleeve values to equal weights at month boundaries.
    """
    names = list(returns_by_sleeve)
    if not names:
        raise ValueError("sin sleeves")
    common = set.intersection(*(set(returns_by_sleeve[name]) for name in names))
    dates = sorted(common)
    if not dates:
        return {"dates": [], "equity": [1.0], "weights": {name: 1 / len(names) for name in names}}
    weight = 1.0 / len(names)
    values = {name: weight for name in names}
    equity = [1.0]
    turnover_events = 0
    for index, day in enumerate(dates):
        if index > 0 and day.month != dates[index - 1].month:
            total = sum(values.values())
            target = total * weight
            turnover = sum(abs(values[name] - target) for name in names) / 2.0
            cost = turnover * rebalance_cost
            total_after = max(0.0, total - cost)
            values = {name: total_after * weight for name in names}
            turnover_events += 1
        for name in names:
            values[name] *= 1.0 + returns_by_sleeve[name].get(day, 0.0)
        equity.append(sum(values.values()))
    return {
        "dates": dates,
        "equity": equity,
        "weights": {name: weight for name in names},
        "rebalance_events": turnover_events,
    }


def correlation(xs: list[float], ys: list[float]) -> float | None:
    n = min(len(xs), len(ys))
    if n < 3:
        return None
    x = xs[-n:]
    y = ys[-n:]
    mx = sum(x) / n
    my = sum(y) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(x, y)) / (n - 1)
    vx = sum((a - mx) ** 2 for a in x) / (n - 1)
    vy = sum((b - my) ** 2 for b in y) / (n - 1)
    if vx <= 0 or vy <= 0:
        return None
    return cov / ((vx * vy) ** 0.5)
