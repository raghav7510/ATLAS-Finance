"""Deterministic technical market scanner built on validated daily OHLCV history."""
from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import pandas as pd

from atlas.market_data import MarketDataError, normalise_ohlcv
from atlas.technical import calculate_indicators


RESULT_COLUMNS = [
    "symbol", "as_of", "close", "change_1d_pct", "rsi_14",
    "sma_50", "sma_200", "trend", "macd_bullish",
    "volume_ratio", "volume_surge",
]


def scan_technical_universe(
    histories: Mapping[str, pd.DataFrame],
    *,
    volume_surge_multiple: float = 1.5,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Evaluate each symbol independently; unavailable inputs remain explicit.

    A valid row requires at least 200 daily observations so the long-term
    trend comparison is not based on a partial SMA-200 warm-up.
    """
    if not np.isfinite(volume_surge_multiple) or volume_surge_multiple <= 0:
        raise ValueError("volume_surge_multiple must be a positive finite number.")

    rows: list[dict] = []
    diagnostics: list[dict] = []
    for raw_symbol, frame in histories.items():
        symbol = str(raw_symbol).strip().upper()
        if not symbol:
            diagnostics.append({"symbol": str(raw_symbol), "status": "invalid_symbol", "detail": "Blank symbol."})
            continue
        try:
            clean = normalise_ohlcv(frame)
            indicators = calculate_indicators(clean)
            latest = indicators.iloc[-1]
            required = ["close", "sma_50", "sma_200", "rsi_14", "macd", "macd_signal"]
            if indicators[required].iloc[-1].isna().any():
                diagnostics.append({
                    "symbol": symbol, "status": "insufficient_history",
                    "detail": f"At least 200 valid daily observations are required; received {len(indicators)}.",
                })
                continue
            close = float(latest["close"])
            previous = float(indicators["close"].iloc[-2]) if len(indicators) > 1 else np.nan
            change = (close / previous - 1) * 100 if np.isfinite(previous) and previous > 0 else np.nan
            volume_average = latest.get("volume_sma_20", np.nan)
            volume_ratio = (
                float(clean["volume"].iloc[-1]) / float(volume_average)
                if pd.notna(volume_average) and float(volume_average) > 0
                else np.nan
            )
            sma50, sma200 = float(latest["sma_50"]), float(latest["sma_200"])
            trend = "Bullish" if close > sma50 > sma200 else (
                "Above SMA-200" if close > sma200 else "Below SMA-200"
            )
            rows.append({
                "symbol": symbol,
                "as_of": pd.Timestamp(indicators.index[-1]).isoformat(),
                "close": close,
                "change_1d_pct": change,
                "rsi_14": float(latest["rsi_14"]),
                "sma_50": sma50,
                "sma_200": sma200,
                "trend": trend,
                "macd_bullish": bool(latest["macd"] > latest["macd_signal"]),
                "volume_ratio": volume_ratio,
                "volume_surge": bool(pd.notna(volume_ratio) and volume_ratio >= volume_surge_multiple),
            })
            diagnostics.append({"symbol": symbol, "status": "scanned", "detail": ""})
        except (MarketDataError, ValueError, TypeError, KeyError, IndexError) as exc:
            diagnostics.append({"symbol": symbol, "status": "invalid_history", "detail": str(exc)})

    results = pd.DataFrame(rows, columns=RESULT_COLUMNS)
    if not results.empty:
        results = results.sort_values(
            ["trend", "change_1d_pct"], ascending=[True, False], na_position="last"
        ).reset_index(drop=True)
    return results, pd.DataFrame(diagnostics, columns=["symbol", "status", "detail"])
