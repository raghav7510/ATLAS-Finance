"""Provider-neutral market data contracts for ATLAS.

The interface deliberately labels third-party Yahoo Finance data as delayed/
unverified and does not present it as an exchange-authorised live feed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Protocol, runtime_checkable

import pandas as pd


EXCHANGE_TIMEZONE = "Asia/Kolkata"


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
    data.index = pd.DatetimeIndex(pd.to_datetime(data.index, errors="coerce"))
    if data.index.isna().any():
        raise MarketDataError("Provider returned invalid price dates.")
    # All Atlas instruments are Indian-listed equities or Indian benchmarks.
    # Naive daily labels represent exchange-local dates; aware timestamps are
    # converted to IST so UI dates and provenance never shift to the prior UTC day.
    if data.index.tz is None:
        data.index = data.index.tz_localize(EXCHANGE_TIMEZONE)
    else:
        data.index = data.index.tz_convert(EXCHANGE_TIMEZONE)
    if data.index.has_duplicates:
        raise MarketDataError("Provider returned duplicate price dates.")
    for column in required:
        data[column] = pd.to_numeric(data[column], errors="coerce")
    if data[list(required)].isna().any().any() or not data[list(required)].map(math.isfinite).all().all():
        raise MarketDataError("Provider returned missing, non-numeric or non-finite OHLCV values.")
    if "adjusted_close" in data.columns:
        data["adjusted_close"] = pd.to_numeric(data["adjusted_close"], errors="coerce")
    for action_column in ("dividends", "stock_splits"):
        if action_column in data.columns:
            data[action_column] = pd.to_numeric(data[action_column], errors="coerce")
            if data[action_column].isna().any() or not data[action_column].map(math.isfinite).all():
                raise MarketDataError(f"Corporate-action field {action_column} contains invalid values.")
            if (data[action_column] < 0).any():
                raise MarketDataError(f"Corporate-action field {action_column} cannot be negative.")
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


def adjusted_close_series(frame: pd.DataFrame) -> pd.Series:
    """Return validated adjusted closes for historical total-return analysis.

    Unlike raw close, adjusted close is required to account for provider-
    represented distributions and splits. Missing, partial, non-finite or
    non-positive adjusted data invalidates the series; callers must not
    silently substitute raw close.
    """
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise MarketDataError("Adjusted close is unavailable because price history is empty.")
    if "adjusted_close" not in frame.columns:
        raise MarketDataError(
            "Adjusted close is unavailable; historical total-return analysis was not calculated."
        )
    series = pd.to_numeric(frame["adjusted_close"], errors="coerce")
    values = series.to_numpy(dtype=float)
    if series.isna().any() or not all(math.isfinite(float(value)) for value in values):
        raise MarketDataError(
            "Adjusted close contains missing, non-numeric or non-finite observations; "
            "historical total-return analysis was not calculated."
        )
    if (series <= 0).any():
        raise MarketDataError(
            "Adjusted close contains non-positive observations; "
            "historical total-return analysis was not calculated."
        )
    return series.copy()


def corporate_action_events(frame: pd.DataFrame) -> pd.DataFrame:
    """Extract provider-reported dividend and split events without inferring events.

    A zero value means the provider reported no event for that session. Missing
    action columns mean event coverage is unknown, not that no events occurred.
    """
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise MarketDataError("Corporate-action observations are unavailable because price history is empty.")
    required = {"dividends", "stock_splits"}
    missing = required.difference(frame.columns)
    if missing:
        raise MarketDataError(
            "Corporate-action coverage is unknown; provider response omitted: "
            + ", ".join(sorted(missing)) + "."
        )
    events = []
    for date, row in frame.iterrows():
        dividend = float(row["dividends"])
        split = float(row["stock_splits"])
        if dividend > 0:
            events.append({"date": date, "event_type": "dividend", "value": dividend})
        if split > 0:
            events.append({"date": date, "event_type": "stock_split", "value": split})
    result = pd.DataFrame(events, columns=["date", "event_type", "value"])
    if not result.empty:
        result = result.sort_values(["date", "event_type"]).reset_index(drop=True)
    return result


def latest_raw_close_prices(histories: dict[str, PriceHistory]) -> dict[str, float]:
    """Return the latest unadjusted close by caller-supplied instrument key.

    This is for mark-to-market valuation. Historical return analysis may use
    adjusted_close, but portfolio market value must use the quoted raw close.
    """
    prices: dict[str, float] = {}
    for symbol, history in histories.items():
        if not isinstance(history, PriceHistory):
            continue
        frame = history.frame
        if not isinstance(frame, pd.DataFrame) or "close" not in frame.columns:
            continue
        close = pd.to_numeric(frame["close"], errors="coerce").dropna()
        if close.empty:
            continue
        value = float(close.iloc[-1])
        if math.isfinite(value) and value > 0:
            prices[str(symbol).strip().upper()] = value
    return prices


class YahooFinanceProvider:
    """Yahoo Finance adapter for research/EOD use, not an authorised live feed."""

    name = "yfinance"
    status = "third_party_delayed_or_eod"

    def get_history(
        self, symbol: str, *, period: str = "1y", interval: str = "1d"
    ) -> PriceHistory:
        import time
        import yfinance as yf

        ticker = str(symbol).strip().upper()
        if not ticker:
            raise ValueError("symbol is required.")

        # Yahoo occasionally returns an empty chart payload for a valid ticker.
        # Retry only transport/empty-response failures; malformed non-empty
        # OHLCV data must fail immediately rather than being hidden by retries.
        attempts = 3
        last_error: Exception | None = None
        clean: pd.DataFrame | None = None
        for attempt in range(attempts):
            try:
                raw = yf.Ticker(ticker).history(
                    period=period, interval=interval, auto_adjust=False, actions=True
                )
            except Exception as exc:
                last_error = exc
            else:
                if not isinstance(raw, pd.DataFrame) or raw.empty:
                    last_error = MarketDataError(
                        f"Yahoo Finance returned an empty history response for {ticker}."
                    )
                else:
                    # Validate non-empty payloads immediately; retries must not
                    # conceal malformed or economically invalid price data.
                    clean = normalise_ohlcv(raw)
                    break
            if attempt < attempts - 1:
                time.sleep(0.5 * (attempt + 1))

        if clean is None:
            raise MarketDataError(
                f"Yahoo Finance returned no usable history for {ticker} after {attempts} attempts."
            ) from last_error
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

    def get_batch_history(
        self, symbols: list[str], *, period: str = "5d", interval: str = "1d",
        batch_size: int = 50,
    ) -> dict[str, PriceHistory]:
        """Download symbols in bounded batches and validate each instrument.

        Batching avoids oversized provider requests when the universe expands
        beyond the original NIFTY 50. Unavailable symbols are omitted; callers
        must compare requested and returned symbols before treating coverage as
        complete.
        """
        import yfinance as yf

        tickers = list(dict.fromkeys(
            str(symbol).strip().upper() for symbol in symbols if str(symbol).strip()
        ))
        if not tickers:
            return {}
        if not isinstance(batch_size, int) or isinstance(batch_size, bool) or batch_size < 1:
            raise ValueError("batch_size must be a positive integer.")

        results: dict[str, PriceHistory] = {}
        retrieved = datetime.now(timezone.utc).isoformat()
        for offset in range(0, len(tickers), batch_size):
            chunk = tickers[offset:offset + batch_size]
            try:
                raw = yf.download(
                    chunk, period=period, interval=interval, group_by="ticker",
                    auto_adjust=False, actions=True, progress=False,
                    threads=True, timeout=25,
                )
            except Exception as exc:
                # A failed chunk must not prevent independent chunks from
                # returning usable data. The caller can detect missing symbols.
                continue

            for ticker in chunk:
                try:
                    if isinstance(raw.columns, pd.MultiIndex):
                        if (ticker, "Open") in raw.columns:
                            frame = raw[ticker].copy()
                        elif ("Open", ticker) in raw.columns:
                            frame = raw.xs(ticker, axis=1, level=1).copy()
                        else:
                            continue
                    elif len(chunk) == 1:
                        frame = raw.copy()
                    else:
                        continue
                    clean = normalise_ohlcv(frame)
                except (MarketDataError, KeyError, ValueError, AttributeError):
                    continue
                results[ticker] = PriceHistory(
                    symbol=ticker,
                    frame=clean,
                    provenance=DataProvenance(
                        provider=self.name,
                        retrieved_at=retrieved,
                        as_of=pd.Timestamp(clean.index[-1]).isoformat(),
                        data_status=self.status,
                        is_exchange_authorised=False,
                        notes=(
                            "Third-party data; not guaranteed real-time, complete, "
                            "or licensed for redistribution."
                        ),
                    ),
                )
        return results
