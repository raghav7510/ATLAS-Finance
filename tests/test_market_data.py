import pandas as pd
import pytest

from atlas.market_data import MarketDataError, normalise_ohlcv


def valid_frame():
    return pd.DataFrame(
        {
            "Open": [100.0, 101.0],
            "High": [103.0, 104.0],
            "Low": [99.0, 100.0],
            "Close": [102.0, 103.0],
            "Volume": [1000, 1200],
        },
        index=pd.to_datetime(["2026-01-01", "2026-01-02"]),
    )


def test_normalise_ohlcv_standardises_columns_and_sorts():
    result = normalise_ohlcv(valid_frame().iloc[::-1])
    assert result.index.is_monotonic_increasing
    assert {"open", "high", "low", "close", "volume"}.issubset(result.columns)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda frame: frame.drop(columns=["Volume"]),
        lambda frame: frame.assign(Close=[102.0, None]),
        lambda frame: frame.assign(Close=[102.0, -1.0]),
        lambda frame: frame.assign(Volume=[1000, -2]),
        lambda frame: frame.assign(High=[99.0, 104.0]),
    ],
)
def test_rejects_invalid_ohlcv(mutate):
    with pytest.raises(MarketDataError):
        normalise_ohlcv(mutate(valid_frame()))


def test_rejects_duplicate_dates():
    frame = valid_frame()
    frame.index = pd.to_datetime(["2026-01-01", "2026-01-01"])
    with pytest.raises(MarketDataError, match="duplicate"):
        normalise_ohlcv(frame)


def test_rejects_empty_provider_response():
    with pytest.raises(MarketDataError, match="no price"):
        normalise_ohlcv(pd.DataFrame())
