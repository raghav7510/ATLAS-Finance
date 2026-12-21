import numpy as np
import pandas as pd
import pytest

from atlas.technical import calculate_indicators
from atlas.market_data import normalise_ohlcv


def ohlcv(rows=260):
    index = pd.bdate_range("2025-01-01", periods=rows)
    close = pd.Series(np.linspace(100, 180, rows) + np.sin(np.arange(rows) / 4), index=index)
    return pd.DataFrame({
        "Open": close - 0.5,
        "High": close + 2,
        "Low": close - 2,
        "Close": close,
        "Volume": np.arange(rows) + 1000,
    }, index=index)


def test_indicator_output_has_expected_columns_and_preserves_index():
    frame = ohlcv()
    result = calculate_indicators(frame)
    expected = {
        "sma_20", "sma_50", "sma_200", "ema_12", "ema_26",
        "rsi_14", "macd", "macd_signal", "macd_histogram",
        "bollinger_upper_20", "bollinger_lower_20", "atr_14",
        "plus_di_14", "minus_di_14", "adx_14", "volume_sma_20",
    }
    assert expected.issubset(result.columns)
    assert result.index.equals(normalise_ohlcv(frame).index)
    assert str(result.index.tz) == "Asia/Kolkata"
    assert result["sma_200"].notna().sum() == len(frame) - 199
    assert result["rsi_14"].dropna().between(0, 100).all()
    assert result["bollinger_upper_20"].dropna().ge(
        result["bollinger_lower_20"].dropna()
    ).all()


def test_indicator_warmup_periods_remain_missing():
    result = calculate_indicators(ohlcv(40))
    assert result["sma_50"].isna().all()
    assert result["sma_20"].first_valid_index() == result.index[19]
    assert result["macd_signal"].notna().any()


def test_indicators_reject_invalid_ohlcv():
    frame = ohlcv(40)
    frame.iloc[5, frame.columns.get_loc("High")] = -1
    with pytest.raises(Exception):
        calculate_indicators(frame)


def test_rsi_handles_monotonic_price_series():
    frame = ohlcv(40)
    frame["Close"] = np.arange(100, 140, dtype=float)
    frame["Open"] = frame["Close"] - 0.5
    frame["High"] = frame["Close"] + 1
    frame["Low"] = frame["Close"] - 1
    result = calculate_indicators(frame)
    assert result["rsi_14"].dropna().iloc[-1] == pytest.approx(100.0)
