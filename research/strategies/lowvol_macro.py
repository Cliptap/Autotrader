"""Low-volatility crypto selection gated by a macro risk-on regime (P10.19).

Reuses LowVol selection/weights; returns cash unless SPY is above its 200-day
SMA and UUP is below its 200-day SMA at the latest available macro date.
"""

from __future__ import annotations

from bisect import bisect_right
from datetime import UTC, date, datetime

from research.engine import History
from research.strategies.lowvol import LowVol, LowVolParams


class LowVolMacro:
    def __init__(
        self,
        symbols: list[str],
        spy_trend: dict[date, bool],
        uup_trend: dict[date, bool],
        params: LowVolParams | None = None,
    ):
        self.lowvol = LowVol(symbols, params)
        self.spy_trend = dict(spy_trend)
        self.uup_trend = dict(uup_trend)
        self._spy_days = sorted(self.spy_trend)
        self._uup_days = sorted(self.uup_trend)

    @staticmethod
    def _latest(days: list[date], values: dict[date, bool], day: date) -> bool | None:
        index = bisect_right(days, day) - 1
        if index < 0:
            return None
        return values[days[index]]

    def _risk_on(self, day: date) -> bool:
        spy_above = self._latest(self._spy_days, self.spy_trend, day)
        uup_below = self._latest(self._uup_days, self.uup_trend, day)
        return spy_above is True and uup_below is False

    def __call__(self, history: History) -> dict[str, float]:
        day = datetime.fromtimestamp(history.timestamp / 1000, tz=UTC).date()
        if not self._risk_on(day):
            return {}
        return self.lowvol(history)
