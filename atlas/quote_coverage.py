"""Coverage and freshness diagnostics for market quote tables."""
from __future__ import annotations

from datetime import datetime
import math

import pandas as pd


BENCHMARK_SYMBOLS = {"NIFTY 50", "BANK NIFTY", "SENSEX"}


def quote_coverage_summary(
    quotes: pd.DataFrame,
    expected_symbols: list[str] | tuple[str, ...] | None = None,
    *,
    as_of: datetime | pd.Timestamp | str | None = None,
    max_age_days: int = 5,
) -> dict:
    """Measure quote availability and freshness against an explicit universe.

    Availability requires a finite positive price. Freshness additionally
    requires a parseable provider timestamp no older than max_age_days and
    not later than the evaluation timestamp. Age is calendar-based.
    """
    if not isinstance(max_age_days, int) or isinstance(max_age_days, bool) or max_age_days < 0:
        raise ValueError("max_age_days must be a non-negative integer.")
    if not isinstance(quotes, pd.DataFrame):
        raise TypeError("quotes must be a pandas DataFrame.")
    required = {"Instrument", "Price", "As of"}
    missing_columns = required.difference(quotes.columns)
    if missing_columns:
        raise ValueError("quotes missing columns: " + ", ".join(sorted(missing_columns)))

    expected = (
        [str(s).strip().upper() for s in expected_symbols if str(s).strip()]
        if expected_symbols is not None
        else [
            str(s).strip().upper()
            for s in quotes["Instrument"].dropna()
            if str(s).strip() and str(s).strip().upper() not in BENCHMARK_SYMBOLS
        ]
    )
    expected = list(dict.fromkeys(expected))
    if not expected:
        return {
            "expected": 0, "available": 0, "missing": 0, "fresh": 0,
            "stale": 0, "invalid_timestamp": 0, "coverage_pct": 0.0,
            "missing_symbols": [], "fresh_symbols": [], "stale_symbols": [],
            "invalid_timestamp_symbols": [], "latest_observation": None,
        }

    now = pd.Timestamp(as_of) if as_of is not None else pd.Timestamp.now(tz="UTC")
    now = now.tz_localize("UTC") if now.tzinfo is None else now.tz_convert("UTC")
    indexed = quotes.copy()
    indexed["Instrument"] = indexed["Instrument"].astype("string").str.strip().str.upper()
    indexed = indexed.dropna(subset=["Instrument"]).drop_duplicates("Instrument", keep="last").set_index("Instrument")

    available_symbols: list[str] = []
    fresh_symbols: list[str] = []
    stale_symbols: list[str] = []
    invalid_timestamp_symbols: list[str] = []
    observed: list[pd.Timestamp] = []
    for symbol in expected:
        if symbol not in indexed.index:
            continue
        row = indexed.loc[symbol]
        try:
            price = float(row["Price"])
        except (TypeError, ValueError):
            continue
        if not math.isfinite(price) or price <= 0:
            continue
        available_symbols.append(symbol)
        stamp = pd.to_datetime(row["As of"], errors="coerce", utc=True)
        if pd.isna(stamp) or stamp > now:
            invalid_timestamp_symbols.append(symbol)
            continue
        observed.append(stamp)
        if (now - stamp).total_seconds() <= max_age_days * 86400:
            fresh_symbols.append(symbol)
        else:
            stale_symbols.append(symbol)

    missing_symbols = [s for s in expected if s not in available_symbols]
    return {
        "expected": len(expected),
        "available": len(available_symbols),
        "missing": len(missing_symbols),
        "fresh": len(fresh_symbols),
        "stale": len(stale_symbols),
        "invalid_timestamp": len(invalid_timestamp_symbols),
        "coverage_pct": round(len(available_symbols) / len(expected) * 100, 2),
        "missing_symbols": missing_symbols,
        "fresh_symbols": fresh_symbols,
        "stale_symbols": stale_symbols,
        "invalid_timestamp_symbols": invalid_timestamp_symbols,
        "latest_observation": max(observed).isoformat() if observed else None,
    }
