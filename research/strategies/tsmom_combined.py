"""TSMOM combined risk overlay: portfolio-vol sizing + extreme-funding filter.

Composition (no renormalisation after the funding haircut):
1. ``TsmomPortfolioOverlay`` produces inverse-vol / portfolio-vol-target weights.
2. ``TsmomFundingFilter.filter_weights`` halves each symbol's weight when its
   trailing 24h mean perpetual funding exceeds the threshold.
"""

from __future__ import annotations

from research.engine import History
from research.strategies.tsmom_filters import TsmomFundingFilter, TsmomFundingParams
from research.strategies.tsmom_overlay import TsmomOverlayParams, TsmomPortfolioOverlay


class TsmomOverlayFunding:
    def __init__(
        self,
        symbols: list[str],
        overlay_params: TsmomOverlayParams | None = None,
        funding_by_symbol: dict[str, dict[int, float]] | None = None,
        funding_params: TsmomFundingParams | None = None,
    ):
        self.overlay = TsmomPortfolioOverlay(symbols, overlay_params)
        self.funding = TsmomFundingFilter(
            symbols,
            base_params=None,
            funding_by_symbol=funding_by_symbol,
            params=funding_params,
        )

    def __call__(self, history: History) -> dict[str, float]:
        weights = self.overlay(history)
        return self.funding.filter_weights(weights, history.timestamp)
