from __future__ import annotations

from datetime import date

from research.portfolio import (
    combine_equal_monthly,
    correlation,
    daily_returns_from_equity,
)


def test_combine_equal_monthly_rebalances_at_month_boundary():
    returns = {
        "A": {date(2024, 1, 30): 1.0, date(2024, 1, 31): 0.0, date(2024, 2, 1): 1.0},
        "B": {date(2024, 1, 30): 0.0, date(2024, 1, 31): 0.0, date(2024, 2, 1): 0.0},
    }
    result = combine_equal_monthly(returns)
    # Two days Jan: A doubles once -> total 0.5*2+0.5=1.5; Feb rebalances to
    # 0.75/0.75, A doubles again -> 0.75*2+0.75=2.25.
    assert result["equity"][-1] == 2.25
    assert result["rebalance_events"] == 1


def test_combine_rebalance_cost_reduces_equity():
    returns = {
        "A": {date(2024, 1, 30): 1.0, date(2024, 1, 31): 0.0, date(2024, 2, 1): 1.0},
        "B": {date(2024, 1, 30): 0.0, date(2024, 1, 31): 0.0, date(2024, 2, 1): 0.0},
    }
    free = combine_equal_monthly(returns)
    cost = combine_equal_monthly(returns, rebalance_cost=0.01)
    assert cost["equity"][-1] < free["equity"][-1]


def test_daily_returns_and_correlation():
    timeline = [0, 86_400_000, 2 * 86_400_000]
    returns = daily_returns_from_equity(timeline, [100.0, 110.0, 99.0])
    assert len(returns) == 2
    assert correlation([1, 2, 3, 4], [2, 4, 6, 8]) == 1.0
    assert correlation([1, 2, 3], [3, 2, 1]) == -1.0
