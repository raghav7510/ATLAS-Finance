import pandas as pd
import pytest

from atlas.market_data import (MarketDataError, PriceHistory, DataProvenance, latest_raw_close_prices, normalise_ohlcv)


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


def test_rejects_infinite_ohlcv_values():
    frame = valid_frame()
    frame.loc[frame.index[0], "Close"] = float("inf")
    with pytest.raises(MarketDataError, match="non-finite"):
        normalise_ohlcv(frame)


def test_latest_raw_close_does_not_use_adjusted_close():
    frame = valid_frame().assign(adjusted_close=[95.0, 96.0])
    history = PriceHistory(
        symbol="INFY.NS",
        frame=normalise_ohlcv(frame),
        provenance=DataProvenance(
            provider="test", retrieved_at="2026-12-21T00:00:00+00:00",
            as_of="2026-01-02T00:00:00", data_status="test",
            is_exchange_authorised=False,
        ),
    )
    assert latest_raw_close_prices({"INFY": history}) == {"INFY": 103.0}


def test_rejects_duplicate_dates():
    frame = valid_frame()
    frame.index = pd.to_datetime(["2026-01-01", "2026-01-01"])
    with pytest.raises(MarketDataError, match="duplicate"):
        normalise_ohlcv(frame)


def test_rejects_empty_provider_response():
    with pytest.raises(MarketDataError, match="no price"):
        normalise_ohlcv(pd.DataFrame())


def test_batch_provider_validates_and_returns_available_symbols(monkeypatch):
    import sys
    from types import SimpleNamespace

    from atlas.market_data import YahooFinanceProvider

    index = pd.to_datetime(["2026-12-18", "2026-12-19"])
    columns = pd.MultiIndex.from_product(
        [["ALPHA.NS", "BETA.NS"], ["Open", "High", "Low", "Close", "Volume"]]
    )
    data = pd.DataFrame(
        [
            [100, 103, 99, 102, 1000, 200, 205, 198, 203, 2000],
            [102, 105, 101, 104, 1100, 203, 208, 202, 206, 2100],
        ],
        index=index,
        columns=columns,
    )
    monkeypatch.setitem(sys.modules, "yfinance", SimpleNamespace(download=lambda *args, **kwargs: data))

    result = YahooFinanceProvider().get_batch_history(["ALPHA.NS", "BETA.NS", "ALPHA.NS"])
    assert set(result) == {"ALPHA.NS", "BETA.NS"}
    assert result["ALPHA.NS"].frame["close"].tolist() == [102, 104]
    assert result["BETA.NS"].provenance.is_exchange_authorised is False


def test_batch_provider_returns_empty_when_no_symbols(monkeypatch):
    from atlas.market_data import YahooFinanceProvider

    assert YahooFinanceProvider().get_batch_history([]) == {}


def test_normalise_ohlcv_converts_adjusted_close():
    frame = valid_frame().assign(**{"Adj Close": ["101.5", "102.5"]})
    result = normalise_ohlcv(frame)
    assert result["adjusted_close"].tolist() == [101.5, 102.5]


def test_batch_provider_splits_large_universe_into_bounded_requests(monkeypatch):
    import sys
    from types import SimpleNamespace

    from atlas.market_data import YahooFinanceProvider

    calls = []
    index = pd.to_datetime(["2026-12-18", "2026-12-19"])

    def download(tickers, **kwargs):
        calls.append(list(tickers))
        columns = pd.MultiIndex.from_product(
            [tickers, ["Open", "High", "Low", "Close", "Volume"]]
        )
        rows = []
        for day in range(2):
            row = []
            for number, _ in enumerate(tickers):
                close = 100 + number + day
                row.extend([close, close + 2, close - 2, close + 1, 1000])
            rows.append(row)
        return pd.DataFrame(rows, index=index, columns=columns)

    monkeypatch.setitem(sys.modules, "yfinance", SimpleNamespace(download=download))
    result = YahooFinanceProvider().get_batch_history(
        ["A.NS", "B.NS", "C.NS", "D.NS", "E.NS"], batch_size=2
    )

    assert calls == [["A.NS", "B.NS"], ["C.NS", "D.NS"], ["E.NS"]]
    assert set(result) == {"A.NS", "B.NS", "C.NS", "D.NS", "E.NS"}


def test_batch_provider_rejects_invalid_batch_size():
    from atlas.market_data import YahooFinanceProvider

    with pytest.raises(ValueError, match="batch_size"):
        YahooFinanceProvider().get_batch_history(["A.NS"], batch_size=0)


def test_naive_market_dates_are_localized_to_india_exchange_timezone():
    result = normalise_ohlcv(valid_frame())
    assert str(result.index.tz) == "Asia/Kolkata"
    assert result.index[0].isoformat() == "2026-01-01T00:00:00+05:30"


def test_utc_market_timestamp_is_converted_to_india_exchange_date():
    frame = valid_frame()
    frame.index = pd.DatetimeIndex(["2026-01-01 18:30:00+00:00", "2026-01-02 18:30:00+00:00"])
    result = normalise_ohlcv(frame)
    assert result.index[0].isoformat() == "2026-01-02T00:00:00+05:30"


def test_adjusted_close_series_returns_valid_total_return_prices():
    from atlas.market_data import adjusted_close_series

    frame = normalise_ohlcv(valid_frame().assign(**{"Adj Close": [99.5, 100.5]}))
    result = adjusted_close_series(frame)
    assert result.tolist() == [99.5, 100.5]


@pytest.mark.parametrize(
    "frame, message",
    [
        (normalise_ohlcv(valid_frame()), "unavailable"),
        (
            normalise_ohlcv(valid_frame().assign(**{"Adj Close": [99.5, None]})),
            "missing",
        ),
        (
            normalise_ohlcv(valid_frame().assign(**{"Adj Close": [99.5, float("inf")]})),
            "non-finite",
        ),
        (
            normalise_ohlcv(valid_frame().assign(**{"Adj Close": [99.5, 0.0]})),
            "non-positive",
        ),
    ],
)
def test_adjusted_close_series_rejects_unusable_data(frame, message):
    from atlas.market_data import adjusted_close_series

    with pytest.raises(MarketDataError, match=message):
        adjusted_close_series(frame)


def test_raw_close_remains_available_when_adjusted_close_is_missing():
    frame = normalise_ohlcv(valid_frame())
    history = PriceHistory(
        symbol="INFY.NS",
        frame=frame,
        provenance=DataProvenance(
            provider="test", retrieved_at="2026-12-21T00:00:00+00:00",
            as_of="2026-01-02T00:00:00", data_status="test",
            is_exchange_authorised=False,
        ),
    )
    assert latest_raw_close_prices({"INFY": history}) == {"INFY": 103.0}


def test_corporate_action_events_extracts_provider_reported_dividends_and_splits():
    from atlas.market_data import corporate_action_events

    frame = normalise_ohlcv(
        valid_frame().assign(
            Dividends=[0.0, 2.5],
            **{"Stock Splits": [0.0, 2.0]},
        )
    )
    events = corporate_action_events(frame)
    assert events[["event_type", "value"]].to_dict("records") == [
        {"event_type": "dividend", "value": 2.5},
        {"event_type": "stock_split", "value": 2.0},
    ]


def test_corporate_action_events_distinguishes_unknown_from_no_events():
    from atlas.market_data import corporate_action_events

    frame = normalise_ohlcv(valid_frame())
    with pytest.raises(MarketDataError, match="coverage is unknown"):
        corporate_action_events(frame)


def test_corporate_action_events_returns_empty_when_provider_reports_zero_events():
    from atlas.market_data import corporate_action_events

    frame = normalise_ohlcv(
        valid_frame().assign(Dividends=[0.0, 0.0], **{"Stock Splits": [0.0, 0.0]})
    )
    assert corporate_action_events(frame).empty


@pytest.mark.parametrize(
    "column, values",
    [
        ("Dividends", [0.0, -1.0]),
        ("Stock Splits", [0.0, -2.0]),
        ("Dividends", [0.0, float("inf")]),
    ],
)
def test_normalise_ohlcv_rejects_invalid_corporate_action_values(column, values):
    frame = valid_frame().assign(**{column: values})
    with pytest.raises(MarketDataError, match="Corporate-action field"):
        normalise_ohlcv(frame)


def test_single_provider_retries_transient_empty_history(monkeypatch):
    import sys
    from types import SimpleNamespace

    from atlas.market_data import YahooFinanceProvider

    calls = []

    class FakeTicker:
        def __init__(self, ticker):
            assert ticker == "GAIL.NS"

        def history(self, **kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                return pd.DataFrame()
            return valid_frame()

    monkeypatch.setitem(sys.modules, "yfinance", SimpleNamespace(Ticker=FakeTicker))
    monkeypatch.setattr("time.sleep", lambda _: None)

    result = YahooFinanceProvider().get_history("GAIL.NS", period="5y")

    assert len(calls) == 2
    assert result.symbol == "GAIL.NS"
    assert result.frame["close"].tolist() == [102.0, 103.0]


def test_single_provider_does_not_retry_malformed_nonempty_history(monkeypatch):
    import sys
    from types import SimpleNamespace

    from atlas.market_data import YahooFinanceProvider

    calls = []

    class FakeTicker:
        def __init__(self, ticker):
            assert ticker == "GAIL.NS"

        def history(self, **kwargs):
            calls.append(kwargs)
            return valid_frame().drop(columns=["Volume"])

    monkeypatch.setitem(sys.modules, "yfinance", SimpleNamespace(Ticker=FakeTicker))
    monkeypatch.setattr("time.sleep", lambda _: None)

    with pytest.raises(MarketDataError, match="missing"):
        YahooFinanceProvider().get_history("GAIL.NS")

    assert len(calls) == 1
