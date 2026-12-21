from datetime import datetime, timezone

from atlas.market_calendar import (
    is_nse_equity_session,
    latest_completed_nse_session,
    nse_session_freshness,
)


def test_december_21_2026_is_a_regular_nse_session():
    assert is_nse_equity_session(datetime(2026, 12, 21).date()) is True


def test_nse_holiday_is_not_a_session():
    assert is_nse_equity_session(datetime(2026, 12, 25).date()) is False


def test_latest_completed_session_respects_1530_ist_close():
    before_close = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)
    after_close = datetime(2026, 12, 21, 10, 1, tzinfo=timezone.utc)
    assert latest_completed_nse_session(before_close).isoformat() == "2026-12-18"
    assert latest_completed_nse_session(after_close).isoformat() == "2026-12-21"


def test_friday_quote_remains_fresh_before_monday_close():
    result = nse_session_freshness(
        "2026-12-18T00:00:00+05:30",
        evaluated_at="2026-12-21T12:00:00+05:30",
    )
    assert result["status"] == "fresh"
    assert result["session_lag"] == 0


def test_friday_quote_is_stale_after_monday_session_closes():
    result = nse_session_freshness(
        "2026-12-18T00:00:00+05:30",
        evaluated_at="2026-12-22T00:16:00+05:30",
    )
    assert result["status"] == "stale"
    assert result["session_lag"] == 1
    assert result["last_completed_session"] == "2026-12-21"


def test_unknown_year_does_not_fall_back_to_weekday_guess():
    result = nse_session_freshness(
        "2027-01-04T00:00:00+05:30",
        evaluated_at="2027-01-05T00:16:00+05:30",
    )
    assert result["status"] == "unknown"
    assert result["calendar_status"] == "unsupported_year"


def test_weekend_observation_is_invalid_unless_special_session():
    weekend = nse_session_freshness(
        "2026-12-19T00:00:00+05:30",
        evaluated_at="2026-12-21T18:00:00+05:30",
    )
    muhurat = nse_session_freshness(
        "2026-11-08T00:00:00+05:30",
        evaluated_at="2026-11-08T20:00:00+05:30",
    )
    assert weekend["status"] == "invalid_session_date"
    assert muhurat["status"] == "unknown"
    assert muhurat["calendar_status"] == "special_session_hours_unverified"
