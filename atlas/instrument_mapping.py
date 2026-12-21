"""Canonical instrument to Yahoo ticker routing with explicit, auditable aliases.

Canonical portfolio/universe symbols remain unchanged. Provider-specific ticker
selection is isolated here so quote, history, scanner and portfolio paths use
the same deterministic routing policy.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from atlas.market_data import MarketDataError, PriceHistory, YahooFinanceProvider


# Add aliases only after independently verifying the provider listing and
# instrument identity. Never infer an alias from a similar company name.
YAHOO_TICKER_ALIASES: dict[str, tuple[str, ...]] = {
    "BAGMANE": ("BAGMANE.BO",),
}


@dataclass(frozen=True)
class YahooInstrumentRoute:
    instrument_key: str
    primary_ticker: str
    fallback_tickers: tuple[str, ...]


def normalise_instrument_key(value: str) -> str:
    """Normalise a user/universe instrument key without changing its identity."""
    key = str(value).strip().upper()
    if not key:
        raise ValueError("Instrument symbol cannot be blank.")
    return key


def yahoo_instrument_route(value: str) -> YahooInstrumentRoute:
    """Resolve a canonical symbol or explicit Yahoo ticker to ordered candidates."""
    key = normalise_instrument_key(value)
    if key.startswith("^"):
        return YahooInstrumentRoute(key, key, ())

    if key.endswith(".NS") or key.endswith(".BO"):
        base, suffix = key.rsplit(".", 1)
        primary = key
        # An explicit BSE ticker is an intentional provider choice. Do not
        # silently switch it to NSE or another exchange.
        fallbacks = YAHOO_TICKER_ALIASES.get(base, ()) if suffix == "NS" else ()
    else:
        base = key
        primary = f"{base}.NS"
        fallbacks = YAHOO_TICKER_ALIASES.get(base, ())

    candidates = tuple(dict.fromkeys(
        ticker.strip().upper() for ticker in (primary, *fallbacks) if ticker.strip()
    ))
    return YahooInstrumentRoute(key, candidates[0], candidates[1:])


def fetch_mapped_batch_history(
    provider: YahooFinanceProvider,
    instruments: Mapping[str, str],
    *,
    period: str = "5d",
    interval: str = "1d",
    batch_size: int = 50,
) -> dict[str, PriceHistory]:
    """Fetch provider histories and retry missing instruments through verified aliases.

    Keys in the result are the caller's instrument keys, not provider tickers.
    The returned PriceHistory.symbol and provenance identify the actual ticker
    used by the provider. Primary batch results always take precedence.
    """
    routes: dict[str, YahooInstrumentRoute] = {}
    for instrument_key, provider_symbol in instruments.items():
        key = normalise_instrument_key(instrument_key)
        route = yahoo_instrument_route(provider_symbol)
        routes[key] = route

    if not routes:
        return {}

    primary_tickers = list(dict.fromkeys(
        route.primary_ticker for route in routes.values()
    ))
    primary = provider.get_batch_history(
        primary_tickers, period=period, interval=interval, batch_size=batch_size
    )
    by_ticker = {str(ticker).strip().upper(): history for ticker, history in primary.items()}

    resolved: dict[str, PriceHistory] = {}
    for key, route in routes.items():
        history = by_ticker.get(route.primary_ticker)
        if history is not None:
            resolved[key] = history
            continue

        for ticker in route.fallback_tickers:
            try:
                history = provider.get_history(ticker, period=period, interval=interval)
            except MarketDataError:
                continue
            resolved[key] = history
            break

    return resolved


def fetch_mapped_history(
    provider: YahooFinanceProvider,
    symbol: str,
    *,
    period: str = "1y",
    interval: str = "1d",
) -> PriceHistory:
    """Fetch one canonical instrument through the same primary/alias policy."""
    key = normalise_instrument_key(symbol)
    histories = fetch_mapped_batch_history(
        provider, {key: symbol}, period=period, interval=interval, batch_size=1
    )
    if key not in histories:
        raise MarketDataError(f"No usable Yahoo Finance history was returned for {key}.")
    return histories[key]


def yahoo_route_label(primary_ticker: str, actual_ticker: str | None) -> str:
    """Describe whether a quote used its preferred ticker or a configured alias."""
    if not actual_ticker:
        return "Unavailable"
    return (
        "Primary"
        if normalise_instrument_key(primary_ticker) == normalise_instrument_key(actual_ticker)
        else "Verified alias"
    )
