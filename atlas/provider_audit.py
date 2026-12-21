"""Pure helpers for classifying provider quote-audit observations."""
from __future__ import annotations
from datetime import datetime
import math
import pandas as pd

from atlas.instrument_mapping import yahoo_instrument_route
from atlas.market_calendar import nse_session_freshness


EXCHANGE_TIMEZONE = "Asia/Kolkata"

def classify_observation(frame, *, evaluated_at: datetime, max_age_days: int) -> dict:
    if frame is None or frame.empty:
        return {"status":"missing","price":None,"as_of":None,"age_days":None,"rows":0,"session_status":"unknown","session_lag":None,"last_completed_session":None,"calendar_status":"unknown"}
    col = "Close" if "Close" in frame.columns else ("close" if "close" in frame.columns else None)
    if col is None:
        return {"status":"invalid_price","price":None,"as_of":None,"age_days":None,"rows":len(frame),"session_status":"unknown","session_lag":None,"last_completed_session":None,"calendar_status":"unknown"}
    close = pd.to_numeric(frame[col], errors="coerce").dropna()
    if close.empty:
        return {"status":"invalid_price","price":None,"as_of":None,"age_days":None,"rows":len(frame),"session_status":"unknown","session_lag":None,"last_completed_session":None,"calendar_status":"unknown"}
    price = float(close.iloc[-1])
    if not math.isfinite(price) or price <= 0:
        return {"status":"invalid_price","price":None,"as_of":None,"age_days":None,"rows":len(frame)}
    stamp = pd.to_datetime(close.index[-1], errors="coerce")
    if pd.isna(stamp):
        return {"status":"invalid_timestamp","price":price,"as_of":None,"age_days":None,"rows":len(frame),"session_status":"invalid_timestamp","session_lag":None,"last_completed_session":None,"calendar_status":"unknown"}
    stamp = pd.Timestamp(stamp)
    # Naive Yahoo daily labels are exchange-local. Preserve an explicit IST
    # timestamp in audit output while calculating elapsed age in UTC.
    stamp = (
        stamp.tz_localize(EXCHANGE_TIMEZONE)
        if stamp.tzinfo is None
        else stamp.tz_convert(EXCHANGE_TIMEZONE)
    )
    now = pd.Timestamp(evaluated_at)
    now = now.tz_localize("UTC") if now.tzinfo is None else now.tz_convert("UTC")
    stamp_utc = stamp.tz_convert("UTC")
    if stamp_utc > now:
        return {"status":"invalid_timestamp","price":price,"as_of":stamp.isoformat(),"age_days":None,"rows":len(frame),"session_status":"invalid_timestamp","session_lag":None,"last_completed_session":None,"calendar_status":"unknown"}
    age = (now-stamp_utc).total_seconds()/86400
    session = nse_session_freshness(stamp, evaluated_at=now)
    return {
        "status":"available_fresh" if age <= max_age_days else "available_stale",
        "price":price,"as_of":stamp.isoformat(),"age_days":round(age,3),"rows":len(frame),
        "session_status":session["status"],
        "session_lag":session["session_lag"],
        "last_completed_session":session["last_completed_session"],
        "calendar_status":session["calendar_status"],
    }

def extract_symbol_frame(raw: pd.DataFrame, ticker: str, batch_size: int):
    if not isinstance(raw,pd.DataFrame) or raw.empty:
        return None
    if isinstance(raw.columns,pd.MultiIndex):
        for level in range(raw.columns.nlevels):
            if ticker in raw.columns.get_level_values(level):
                try:
                    return raw.xs(ticker,axis=1,level=level,drop_level=True)
                except (KeyError,ValueError):
                    return None
        return None
    return raw if batch_size == 1 else None


def alternate_yahoo_tickers(symbol: str) -> tuple[str, ...]:
    """Compatibility wrapper backed by the central instrument routing registry."""
    return yahoo_instrument_route(symbol).fallback_tickers


def resolved_observation_status(primary_status: str, fallback_status: str) -> str:
    """Return the usable primary status, else a successful verified fallback status."""
    successful = {"available_fresh", "available_stale"}
    if primary_status in successful:
        return primary_status
    if fallback_status in successful:
        return fallback_status
    return primary_status


def resolved_session_status(primary_status: str, fallback_status: str) -> str:
    """Resolve session freshness without allowing an unusable primary to mask fallback."""
    successful = {"fresh", "stale"}
    if primary_status in successful:
        return primary_status
    if fallback_status in successful:
        return fallback_status
    if primary_status not in {"unknown", "unavailable"}:
        return primary_status
    return fallback_status
