from datetime import datetime, timezone
import pandas as pd
from atlas.provider_audit import classify_observation, extract_symbol_frame, alternate_yahoo_tickers, resolved_observation_status, resolved_session_status

def test_fresh_and_stale_observations():
    now=datetime(2026,12,21,12,tzinfo=timezone.utc)
    fresh=pd.DataFrame({"Close":[100.]},index=pd.to_datetime(["2026-12-20"]))
    stale=pd.DataFrame({"Close":[100.]},index=pd.to_datetime(["2026-12-10"]))
    assert classify_observation(fresh,evaluated_at=now,max_age_days=5)["status"]=="available_fresh"
    assert classify_observation(stale,evaluated_at=now,max_age_days=5)["status"]=="available_stale"

def test_missing_and_invalid_price():
    now=datetime(2026,12,21,12,tzinfo=timezone.utc)
    assert classify_observation(None,evaluated_at=now,max_age_days=5)["status"]=="missing"
    invalid=pd.DataFrame({"Close":[0.]},index=pd.to_datetime(["2026-12-20"]))
    assert classify_observation(invalid,evaluated_at=now,max_age_days=5)["status"]=="invalid_price"

def test_future_observation_is_invalid_timestamp():
    now=datetime(2026,12,21,12,tzinfo=timezone.utc)
    future=pd.DataFrame({"Close":[100.]},index=pd.to_datetime(["2026-12-22"]))
    assert classify_observation(future,evaluated_at=now,max_age_days=5)["status"]=="invalid_timestamp"

def test_extracts_both_yfinance_multiindex_orientations():
    dates=pd.to_datetime(["2026-12-20"])
    first=pd.DataFrame([[100.]],index=dates,columns=pd.MultiIndex.from_tuples([("ABC.NS","Close")]))
    second=pd.DataFrame([[100.]],index=dates,columns=pd.MultiIndex.from_tuples([("Close","ABC.NS")]))
    assert extract_symbol_frame(first,"ABC.NS",2).iloc[0]["Close"]==100.
    assert extract_symbol_frame(second,"ABC.NS",2).iloc[0]["Close"]==100.

    
def test_verified_yahoo_alias_is_explicit_and_unknown_symbols_have_none():
    assert alternate_yahoo_tickers("BAGMANE") == ("BAGMANE.BO",)
    assert alternate_yahoo_tickers("bagmane") == ("BAGMANE.BO",)
    assert alternate_yahoo_tickers("UNKNOWN") == ()


def test_resolved_status_uses_primary_when_available():
    assert resolved_observation_status("available_fresh", "available_stale") == "available_fresh"
    assert resolved_observation_status("available_stale", "available_fresh") == "available_stale"


def test_resolved_status_uses_successful_verified_fallback():
    assert resolved_observation_status("invalid_price", "available_fresh") == "available_fresh"
    assert resolved_observation_status("missing", "available_stale") == "available_stale"


def test_resolved_status_does_not_hide_unresolved_primary_failure():
    assert resolved_observation_status("invalid_price", "missing") == "invalid_price"
    assert resolved_observation_status("batch_error", "request_error") == "batch_error"


def test_audit_reports_exchange_local_timestamp_not_previous_utc_date():
    now = datetime(2026, 12, 21, 18, 46, tzinfo=timezone.utc)
    # 18:30 UTC is midnight on the next date in India.
    frame = pd.DataFrame(
        {"Close": [105.67]},
        index=pd.DatetimeIndex(["2026-12-17 18:30:00+00:00"]),
    )
    result = classify_observation(frame, evaluated_at=now, max_age_days=5)
    assert result["as_of"] == "2026-12-18T00:00:00+05:30"
    assert result["status"] == "available_fresh"


def test_december_18_observation_is_stale_after_december_21_session():
    now = datetime(2026, 12, 21, 18, 46, tzinfo=timezone.utc)
    frame = pd.DataFrame(
        {"Close": [100.]},
        index=pd.DatetimeIndex(["2026-12-18T00:00:00+00:00"]),
    )
    result = classify_observation(frame, evaluated_at=now, max_age_days=5)
    assert result["status"] == "available_fresh"  # Legacy calendar-day metric.
    assert result["session_status"] == "stale"
    assert result["session_lag"] == 1
    assert result["last_completed_session"] == "2026-12-21"


def test_resolved_session_status_prefers_usable_primary_then_fallback():
    assert resolved_session_status("fresh", "stale") == "fresh"
    assert resolved_session_status("unknown", "stale") == "stale"
    assert resolved_session_status("invalid_session_date", "fresh") == "fresh"
