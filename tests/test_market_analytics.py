import pandas as pd
import pytest

from atlas.market_analytics import market_breadth, sector_performance


def quote_frame():
    return pd.DataFrame({
        "Instrument": ["NIFTY 50", "ALPHA", "BETA", "GAMMA", "DELTA"],
        "Change %": [0.5, 2.0, -1.0, 0.0, None],
        "Sector": ["Index", "IT", "IT", "Banks", "Banks"],
    })


def test_market_breadth_excludes_indices_and_missing_returns():
    result = market_breadth(quote_frame())
    assert result == {
        "advancing": 1,
        "declining": 1,
        "unchanged": 1,
        "observed": 3,
    }


def test_sector_performance_uses_median_constituent_return():
    result = sector_performance(quote_frame())
    assert result["Sector"].tolist() == ["IT", "Banks"]
    assert result["Constituents"].tolist() == [2, 1]
    assert result["Median change (%)"].tolist() == [0.5, 0.0]


def test_sector_performance_excludes_unclassified_and_indices():
    frame = quote_frame()
    frame.loc[1, "Sector"] = "Unclassified"
    result = sector_performance(frame)
    assert result["Sector"].tolist() == ["Banks", "IT"] or result["Sector"].tolist() == ["Banks"]


def test_invalid_market_quote_schema_fails():
    with pytest.raises(ValueError):
        market_breadth(pd.DataFrame({"Price": [100]}))
