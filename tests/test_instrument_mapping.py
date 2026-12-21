from datetime import datetime, timezone

import pandas as pd
import pytest

from atlas.instrument_mapping import (
    fetch_mapped_batch_history,
    normalise_instrument_key,
    yahoo_instrument_route,
    yahoo_route_label,
)
from atlas.market_data import DataProvenance, MarketDataError, PriceHistory


def history(ticker):
    frame = pd.DataFrame(
        {"open": [10.0], "high": [11.0], "low": [9.0], "close": [10.5], "volume": [100]},
        index=pd.to_datetime(["2026-12-21"]),
    )
    return PriceHistory(
        symbol=ticker,
        frame=frame,
        provenance=DataProvenance(
            provider="fake", retrieved_at=datetime.now(timezone.utc).isoformat(),
            as_of="2026-12-21", data_status="test", is_exchange_authorised=False,
        ),
    )


class FakeProvider:
    def __init__(self, batch=None, singles=None):
        self.batch = batch or {}
        self.singles = singles or {}
        self.batch_calls = []
        self.single_calls = []

    def get_batch_history(self, symbols, *, period="5d", interval="1d", batch_size=50):
        self.batch_calls.append(list(symbols))
        return self.batch

    def get_history(self, symbol, *, period="1y", interval="1d"):
        self.single_calls.append(symbol)
        result = self.singles.get(symbol)
        if result is None:
            raise MarketDataError("not available")
        return result


def test_route_prefers_nse_and_uses_only_explicit_verified_alias():
    route = yahoo_instrument_route("bagmane")
    assert route.primary_ticker == "BAGMANE.NS"
    assert route.fallback_tickers == ("BAGMANE.BO",)
    assert yahoo_instrument_route("RELIANCE").fallback_tickers == ()
    assert yahoo_instrument_route("^NSEI").primary_ticker == "^NSEI"


def test_explicit_bse_ticker_is_not_silently_rerouted():
    route = yahoo_instrument_route("BAGMANE.BO")
    assert route.primary_ticker == "BAGMANE.BO"
    assert route.fallback_tickers == ()


def test_batch_primary_wins_without_calling_alias():
    provider = FakeProvider(batch={"BAGMANE.NS": history("BAGMANE.NS")})
    result = fetch_mapped_batch_history(provider, {"BAGMANE": "BAGMANE"})
    assert result["BAGMANE"].symbol == "BAGMANE.NS"
    assert provider.single_calls == []


def test_missing_primary_uses_verified_alias_and_preserves_canonical_key():
    provider = FakeProvider(singles={"BAGMANE.BO": history("BAGMANE.BO")})
    result = fetch_mapped_batch_history(provider, {"BAGMANE": "BAGMANE"})
    assert list(result) == ["BAGMANE"]
    assert result["BAGMANE"].symbol == "BAGMANE.BO"
    assert provider.single_calls == ["BAGMANE.BO"]


def test_unknown_symbol_never_gets_guessed_fallback():
    provider = FakeProvider()
    result = fetch_mapped_batch_history(provider, {"UNKNOWN": "UNKNOWN"})
    assert result == {}
    assert provider.single_calls == []


def test_normalisation_rejects_blank_symbol():
    with pytest.raises(ValueError):
        normalise_instrument_key("  ")


def test_route_label_identifies_primary_alias_and_unavailable():
    assert yahoo_route_label("BAGMANE.NS", "BAGMANE.NS") == "Primary"
    assert yahoo_route_label("BAGMANE.NS", "BAGMANE.BO") == "Verified alias"
    assert yahoo_route_label("BAGMANE.NS", None) == "Unavailable"
