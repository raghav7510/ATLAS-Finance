"""Auditable technical indicators computed from validated OHLCV history."""
from __future__ import annotations

import numpy as np
import pandas as pd

from atlas.market_data import normalise_ohlcv


def _wilder(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()


def calculate_indicators(frame: pd.DataFrame) -> pd.DataFrame:
    """Calculate trend, momentum and volatility indicators without filling gaps.

    Indicators are computed from raw OHLCV closes/highs/lows. The function
    requires at least two rows, preserves the source index, and leaves warm-up
    periods as NaN rather than manufacturing early values.
    """
    data = normalise_ohlcv(frame)
    if len(data) < 2:
        raise ValueError("At least two valid OHLCV observations are required.")
    close = data["close"].astype(float)
    high = data["high"].astype(float)
    low = data["low"].astype(float)
    out = pd.DataFrame(index=data.index)
    out["close"] = close

    for period in (20, 50, 200):
        out[f"sma_{period}"] = close.rolling(period, min_periods=period).mean()
    for period in (12, 20, 26, 50):
        out[f"ema_{period}"] = close.ewm(span=period, adjust=False, min_periods=period).mean()

    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = _wilder(gain, 14)
    avg_loss = _wilder(loss, 14)
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    rsi = rsi.mask((avg_loss == 0) & (avg_gain > 0), 100)
    rsi = rsi.mask((avg_gain == 0) & (avg_loss > 0), 0)
    rsi = rsi.mask((avg_gain == 0) & (avg_loss == 0), 50)
    out["rsi_14"] = rsi

    ema12 = close.ewm(span=12, adjust=False, min_periods=12).mean()
    ema26 = close.ewm(span=26, adjust=False, min_periods=26).mean()
    out["macd"] = ema12 - ema26
    out["macd_signal"] = out["macd"].ewm(span=9, adjust=False, min_periods=9).mean()
    out["macd_histogram"] = out["macd"] - out["macd_signal"]

    middle = close.rolling(20, min_periods=20).mean()
    deviation = close.rolling(20, min_periods=20).std(ddof=0)
    out["bollinger_mid_20"] = middle
    out["bollinger_upper_20"] = middle + 2 * deviation
    out["bollinger_lower_20"] = middle - 2 * deviation

    previous_close = close.shift(1)
    true_range = pd.concat(
        [high - low, (high - previous_close).abs(), (low - previous_close).abs()],
        axis=1,
    ).max(axis=1)
    out["atr_14"] = _wilder(true_range, 14)

    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)
    atr = out["atr_14"]
    plus_di = 100 * _wilder(plus_dm, 14) / atr.replace(0, np.nan)
    minus_di = 100 * _wilder(minus_dm, 14) / atr.replace(0, np.nan)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    out["plus_di_14"] = plus_di
    out["minus_di_14"] = minus_di
    out["adx_14"] = _wilder(dx, 14)

    out["volume_sma_20"] = data["volume"].astype(float).rolling(20, min_periods=20).mean()
    return out
