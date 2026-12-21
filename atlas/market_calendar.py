"""NSE cash-equity session calendar used for quote freshness diagnostics.

The 2026 holiday snapshot is transcribed from NSE's published equity-market
holiday schedule. Unsupported calendar years deliberately return unknown
rather than silently treating weekdays as confirmed trading sessions.

Source: https://www.nseindia.com/resources/exchange-communication-holidays
NSE cash-market regular session close: 15:30 Asia/Kolkata.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
import pandas as pd

EXCHANGE_TIMEZONE = "Asia/Kolkata"
REGULAR_SESSION_CLOSE = time(15, 30)

NSE_EQUITY_HOLIDAYS: dict[int, frozenset[date]] = {
    2026: frozenset(
        date.fromisoformat(value)
        for value in (
            "2026-01-15", "2026-01-26", "2026-03-03", "2026-03-26",
            "2026-03-31", "2026-04-03", "2026-04-14", "2026-05-01",
            "2026-05-28", "2026-06-26", "2026-09-14", "2026-10-02",
            "2026-10-20", "2026-11-10", "2026-11-24", "2026-12-25",
        )
    )
}

NSE_SPECIAL_SESSION_DATES = frozenset({date(2026, 11, 8)})


def _to_ist(value: datetime | pd.Timestamp | str) -> pd.Timestamp:
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is None:
        return stamp.tz_localize(EXCHANGE_TIMEZONE)
    return stamp.tz_convert(EXCHANGE_TIMEZONE)


def calendar_supported(day: date) -> bool:
    return day.year in NSE_EQUITY_HOLIDAYS


def is_nse_equity_session(day: date) -> bool | None:
    """Return session status, or None when that year's holiday calendar is absent."""
    if not calendar_supported(day):
        return None
    if day in NSE_SPECIAL_SESSION_DATES:
        return None
    return day.weekday() < 5 and day not in NSE_EQUITY_HOLIDAYS[day.year]


def latest_completed_nse_session(
    as_of: datetime | pd.Timestamp | str,
) -> date | None:
    """Find the latest completed NSE session, using the exchange-local close."""
    now = _to_ist(as_of)
    if not calendar_supported(now.date()):
        return None
    for offset in range(0, 15):
        candidate = now.date() - timedelta(days=offset)
        session = is_nse_equity_session(candidate)
        if session is None:
            return None
        close_time = REGULAR_SESSION_CLOSE
        if session and (candidate < now.date() or now.time() >= close_time):
            return candidate
    return None


def nse_session_freshness(
    observation_at: datetime | pd.Timestamp | str,
    *,
    evaluated_at: datetime | pd.Timestamp | str,
) -> dict:
    """Classify whether an observation belongs to the latest completed session.

    Unsupported years return unknown rather than guessing around holidays.
    """
    observed = _to_ist(observation_at)
    evaluated = _to_ist(evaluated_at)
    observed_day = observed.date()
    latest_session = latest_completed_nse_session(evaluated)

    if observed_day in NSE_SPECIAL_SESSION_DATES:
        return {
            "status": "unknown",
            "session_lag": None,
            "last_completed_session": latest_session.isoformat() if latest_session else None,
            "calendar_year": evaluated.year,
            "calendar_status": "special_session_hours_unverified",
        }

    if latest_session is None or not calendar_supported(observed_day):
        return {
            "status": "unknown",
            "session_lag": None,
            "last_completed_session": latest_session.isoformat() if latest_session else None,
            "calendar_year": evaluated.year,
            "calendar_status": "unsupported_year",
        }

    if observed_day > evaluated.date():
        return {
            "status": "invalid_timestamp",
            "session_lag": None,
            "last_completed_session": latest_session.isoformat(),
            "calendar_year": evaluated.year,
            "calendar_status": "supported",
        }

    if not is_nse_equity_session(observed_day):
        return {
            "status": "invalid_session_date",
            "session_lag": None,
            "last_completed_session": latest_session.isoformat(),
            "calendar_year": evaluated.year,
            "calendar_status": "supported",
        }

    lag = 0
    day = observed_day + timedelta(days=1)
    while day <= latest_session:
        session = is_nse_equity_session(day)
        if session is None:
            return {
                "status": "unknown",
                "session_lag": None,
                "last_completed_session": latest_session.isoformat(),
                "calendar_year": evaluated.year,
                "calendar_status": "unsupported_range",
            }
        if session:
            lag += 1
        day += timedelta(days=1)

    return {
        "status": "fresh" if lag == 0 else "stale",
        "session_lag": lag,
        "last_completed_session": latest_session.isoformat(),
        "calendar_year": evaluated.year,
        "calendar_status": "supported",
    }
