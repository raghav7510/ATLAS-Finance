"""Pure helpers for classifying provider quote-audit observations."""
from __future__ import annotations
from datetime import datetime
import math
import pandas as pd

def classify_observation(frame, *, evaluated_at: datetime, max_age_days: int) -> dict:
    if frame is None or frame.empty:
        return {"status":"missing","price":None,"as_of":None,"age_days":None,"rows":0}
    col = "Close" if "Close" in frame.columns else ("close" if "close" in frame.columns else None)
    if col is None:
        return {"status":"invalid_price","price":None,"as_of":None,"age_days":None,"rows":len(frame)}
    close = pd.to_numeric(frame[col], errors="coerce").dropna()
    if close.empty:
        return {"status":"invalid_price","price":None,"as_of":None,"age_days":None,"rows":len(frame)}
    price = float(close.iloc[-1])
    if not math.isfinite(price) or price <= 0:
        return {"status":"invalid_price","price":None,"as_of":None,"age_days":None,"rows":len(frame)}
    stamp = pd.to_datetime(close.index[-1], errors="coerce", utc=True)
    if pd.isna(stamp):
        return {"status":"invalid_timestamp","price":price,"as_of":None,"age_days":None,"rows":len(frame)}
    now = pd.Timestamp(evaluated_at)
    now = now.tz_localize("UTC") if now.tzinfo is None else now.tz_convert("UTC")
    if stamp > now:
        return {"status":"invalid_timestamp","price":price,"as_of":stamp.isoformat(),"age_days":None,"rows":len(frame)}
    age = (now-stamp).total_seconds()/86400
    return {"status":"available_fresh" if age <= max_age_days else "available_stale",
            "price":price,"as_of":stamp.isoformat(),"age_days":round(age,3),"rows":len(frame)}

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


# Verified Yahoo Finance alternatives for instruments whose NSE ticker is unavailable.
# Keep this explicit: never guess an exchange suffix or instrument identity.
YAHOO_TICKER_ALIASES = {
    "BAGMANE": ("BAGMANE.BO",),
}

def alternate_yahoo_tickers(symbol: str) -> tuple[str, ...]:
    """Return verified non-primary Yahoo tickers for a canonical NSE symbol."""
    return YAHOO_TICKER_ALIASES.get(str(symbol).strip().upper(), ())
