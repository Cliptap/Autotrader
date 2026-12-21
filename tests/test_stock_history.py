from __future__ import annotations

import pytest

from research.data import load_klines
from research.stocks import SESSION_MS, StockDataError, parse_yahoo_daily, write_bars_csv


def payload():
    return {
        "chart": {
            "result": [
                {
                    "timestamp": [1790000000, 1790086400, 1790172800],
                    "indicators": {
                        "quote": [
                            {
                                "open": [100.0, None, 105.0],
                                "high": [102.0, 106.0, 107.0],
                                "low": [99.0, 101.0, 104.0],
                                "close": [101.0, None, 106.0],
                                "volume": [1000, 2000, 3000],
                            }
                        ],
                        "adjclose": [{"adjclose": [50.5, None, 53.0]}],
                    },
                }
            ]
        }
    }


def test_parse_yahoo_daily_adjusts_prices_and_skips_missing_closes():
    bars = parse_yahoo_daily(payload())
    assert len(bars) == 2
    first = bars[0]
    assert first.timestamp == 1790000000 * 1000
    assert first.available_at == first.timestamp + SESSION_MS
    assert first.open == pytest.approx(50.0)
    assert first.high == pytest.approx(51.0)
    assert first.low == pytest.approx(49.5)
    assert first.close == pytest.approx(50.5)
    assert first.volume == pytest.approx(1000.0)
    second = bars[1]
    assert second.timestamp == 1790172800 * 1000
    assert second.close == pytest.approx(53.0)


def test_parse_yahoo_daily_raises_on_error_payload():
    with pytest.raises(StockDataError):
        parse_yahoo_daily({"chart": {"result": None, "error": {"code": "Not Found"}}})


def test_write_bars_csv_roundtrips_through_research_loader(tmp_path):
    path = tmp_path / "klines" / "stocks" / "KMX" / "1d.csv"
    write_bars_csv(path, parse_yahoo_daily(payload()))
    bars = load_klines(path)
    assert [bar.close for bar in bars] == [pytest.approx(50.5), pytest.approx(53.0)]
    assert bars[0].available_at == bars[0].timestamp + SESSION_MS
