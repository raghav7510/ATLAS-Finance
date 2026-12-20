"""Provider-neutral market data contracts for ATLAS.

The interface deliberately labels third-party Yahoo Finance data as delayed/
unverified and does not present it as an exchange-authorised live feed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol, runtime_checkable

import pandas as pd


class MarketDataError(RuntimeError):
    """Raised when a market-data provider returns unusable data."""


@dataclass(frozen=True)
class DataProvenance:
    provider: str
    retrieved_at: str
    as_of: str
    data_status: str
    is_exchange_authorised: bool
    notes: str = ""


@dataclass(frozen=True)
class PriceHistory:
    symbol: str
    frame: pd.DataFrame
    provenance: DataProvenance


@runtime_checkable
class MarketDataProvider(Protocol):
    name: str

    def get_history(
        self, symbol: str, *, period: str = "1y", interval: str = "1d"
    ) -> PriceHistory:
        """Return validated OHLCV history for one instrument."""


def normalise_ohlcv(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a clean, sorted OHLCV frame or fail without fabricating values."""
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise MarketDataError("Provider returned no price observations.")
    data = frame.copy()
    if isinstance(data.columns, pd.MultiIndex):
        raise MarketDataError("Multi-symbol provider output is not accepted by the single-symbol contract.")
    data.columns = [str(column).strip().lower().replace(" ", "_") for column in data.columns]
    aliases = {"adj_close": "adjusted_close"}
    data = data.rename(columns=aliases)
    required = {"open", "high", "low", "close", "volume"}
    missing = required.difference(data.columns)
    if missing:
        raise MarketDataError(f"OHLCV response is missing: {', '.join(sorted(missing))}.")
    data.index = pd.to_datetime(data.index, errors="coerce")
    if data.index.isna().any():
        raise MarketDataError("Provider returned invalid price dates.")
    if data.index.has_duplicates:
        raise MarketDataError("Provider returned duplicate price dates.")
    for column in required:
        data[column] = pd.to_numeric(data[column], errors="coerce")
    if data[list(required)].isna().any().any():
        raise MarketDataError("Provider returned missing or non-numeric OHLCV values.")
    if (data[["open", "high", "low", "close"]] <= 0).any().any():
        raise MarketDataError("OHLC prices must be positive.")
    if (data["volume"] < 0).any():
        raise MarketDataError("Volume cannot be negative.")
    invalid_ohlc = (
        (data["high"] < data[["open", "close", "low"]].max(axis=1))
        | (data["low"] > data[["open", "close", "high"]].min(axis=1))
    )
    if invalid_ohlc.any():
        raise MarketDataError("Provider returned inconsistent OHLC ranges.")
    return data.sort_index()


class YahooFinanceProvider:
    """Yahoo Finance adapter for research/EOD use, not an authorised live feed."""

    name = "yfinance"
    status = "third_party_delayed_or_eod"

    def get_history(
        self, symbol: str, *, period: str = "1y", interval: str = "1d"
    ) -> PriceHistory:
        import yfinance as yf

        ticker = str(symbol).strip().upper()
        if not ticker:
            raise ValueError("symbol is required.")
        try:
            raw = yf.Ticker(ticker).history(
                period=period, interval=interval, auto_adjust=False, actions=False
            )
        except Exception as exc:
            raise MarketDataError(f"Yahoo Finance request failed for {ticker}: {exc}") from exc
        clean = normalise_ohlcv(raw)
        retrieved = datetime.now(timezone.utc).isoformat()
        as_of = pd.Timestamp(clean.index[-1]).isoformat()
        provenance = DataProvenance(
            provider=self.name,
            retrieved_at=retrieved,
            as_of=as_of,
            data_status=self.status,
            is_exchange_authorised=False,
            notes="Third-party data. Not guaranteed real-time, complete, or licensed for redistribution.",
        )
        return PriceHistory(symbol=ticker, frame=clean, provenance=provenance)
