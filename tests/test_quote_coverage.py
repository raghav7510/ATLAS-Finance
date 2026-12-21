import pandas as pd
import pytest

from atlas.quote_coverage import quote_coverage_summary


def quote_rows():
    return pd.DataFrame([
        {"Instrument": "ALPHA", "Price": 101.0, "As of": "2026-12-21T10:00:00+05:30"},
        {"Instrument": "BETA", "Price": 202.0, "As of": "2026-12-10T10:00:00+05:30"},
        {"Instrument": "GAMMA", "Price": float("nan"), "As of": pd.NaT},
        {"Instrument": "NIFTY 50", "Price": 25000.0, "As of": "2026-12-21T10:00:00+05:30"},
    ])


def test_coverage_distinguishes_available_missing_and_stale_quotes():
    result = quote_coverage_summary(
        quote_rows(), ["ALPHA", "BETA", "GAMMA", "DELTA"],
        as_of="2026-12-21T12:00:00+05:30", max_age_days=5,
    )
    assert result["expected"] == 4
    assert result["available"] == 2
    assert result["missing"] == 2
    assert result["fresh"] == 1
    assert result["stale"] == 1
    assert result["coverage_pct"] == 50.0
    assert result["missing_symbols"] == ["GAMMA", "DELTA"]
    assert result["fresh_symbols"] == ["ALPHA"]
    assert result["stale_symbols"] == ["BETA"]
    assert result["session_fresh_symbols"] == ["ALPHA"]
    assert result["session_stale_symbols"] == ["BETA"]


def test_default_universe_excludes_benchmark_rows():
    result = quote_coverage_summary(
        quote_rows(), as_of="2026-12-21T12:00:00+05:30"
    )
    assert result["expected"] == 3


def test_zero_quote_coverage_is_reported_without_division_error():
    frame = pd.DataFrame(columns=["Instrument", "Price", "As of"])
    result = quote_coverage_summary(frame, ["ALPHA", "BETA"])
    assert result["available"] == 0
    assert result["missing"] == 2
    assert result["coverage_pct"] == 0.0


def test_empty_expected_universe_returns_complete_result_schema():
    result = quote_coverage_summary(
        pd.DataFrame(columns=["Instrument", "Price", "As of"]), []
    )
    assert result["expected"] == 0
    assert result["fresh_symbols"] == []
    assert result["invalid_timestamp_symbols"] == []
    assert result["latest_observation"] is None


def test_future_or_invalid_timestamp_is_not_counted_as_fresh():
    frame = pd.DataFrame([
        {"Instrument": "ALPHA", "Price": 101.0, "As of": "2026-12-22T10:00:00+05:30"},
        {"Instrument": "BETA", "Price": 202.0, "As of": "not-a-date"},
    ])
    result = quote_coverage_summary(
        frame, ["ALPHA", "BETA"], as_of="2026-12-21T12:00:00+05:30"
    )
    assert result["available"] == 2
    assert result["fresh"] == 0
    assert result["invalid_timestamp"] == 2


def test_duplicate_symbols_use_last_row_and_symbols_are_normalised():
    frame = pd.DataFrame([
        {"Instrument": " alpha ", "Price": 100.0, "As of": "2026-12-21T10:00:00Z"},
        {"Instrument": "ALPHA", "Price": 0.0, "As of": "2026-12-21T11:00:00Z"},
        {"Instrument": " beta ", "Price": 20.0, "As of": "2026-12-21T11:00:00Z"},
    ])
    result = quote_coverage_summary(
        frame, [" alpha ", "BETA"], as_of="2026-12-21T12:00:00Z"
    )
    assert result["available"] == 1
    assert result["missing_symbols"] == ["ALPHA"]


def test_rejects_negative_freshness_window():
    with pytest.raises(ValueError, match="max_age_days"):
        quote_coverage_summary(quote_rows(), ["ALPHA"], max_age_days=-1)


def test_calendar_fresh_quote_can_be_session_stale():
    frame = pd.DataFrame([
        {"Instrument": "ALPHA", "Price": 100.0, "As of": "2026-12-18T00:00:00+05:30"},
    ])
    result = quote_coverage_summary(
        frame, ["ALPHA"], as_of="2026-12-22T00:16:00+05:30", max_age_days=5
    )
    assert result["fresh_symbols"] == ["ALPHA"]
    assert result["session_fresh_symbols"] == []
    assert result["session_stale_symbols"] == ["ALPHA"]
    assert result["last_completed_session"] == "2026-12-21"


def test_session_freshness_is_unknown_when_calendar_year_is_unsupported():
    frame = pd.DataFrame([
        {"Instrument": "ALPHA", "Price": 100.0, "As of": "2027-01-04T10:00:00+05:30"},
    ])
    result = quote_coverage_summary(
        frame, ["ALPHA"], as_of="2027-01-05T12:00:00+05:30"
    )
    assert result["session_unknown_symbols"] == ["ALPHA"]
    assert result["session_fresh_symbols"] == []
