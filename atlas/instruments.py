"""Canonical exchange instrument master and constituent reconciliation.

This layer accepts an explicitly supplied security-master snapshot. It does not
fetch, infer, or silently substitute exchange instruments.
"""
from __future__ import annotations

from io import BytesIO
from hashlib import sha256
from pathlib import Path
from typing import BinaryIO, TextIO
import re

import pandas as pd


MASTER_COLUMNS = [
    "instrument_id", "exchange", "symbol", "company_name", "isin", "series",
    "security_code", "instrument_type", "currency", "status", "source_name",
    "source_url", "retrieved_at", "source_hash",
]
ALIASES = {
    "symbol": ("symbol", "trading symbol", "nse symbol", "ticker", "tradingsymbol"),
    "company_name": ("company name", "name", "security name", "company"),
    "isin": ("isin", "isin code", "isin number"),
    "series": ("series", "security series"),
    "security_code": ("security code", "security id", "scrip code"),
    "instrument_type": ("instrument type", "type", "asset type"),
    "currency": ("currency",),
    "status": ("status", "listing status"),
}


def _key(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value).strip().lower()).strip()


def _read(source: pd.DataFrame | str | Path | BinaryIO | TextIO) -> tuple[pd.DataFrame, bytes]:
    if isinstance(source, pd.DataFrame):
        frame = source.copy()
        payload = frame.to_csv(index=False).encode("utf-8")
    elif isinstance(source, (str, Path)):
        payload = Path(source).read_bytes()
        frame = pd.read_csv(BytesIO(payload))
    elif hasattr(source, "read"):
        raw = source.read()
        payload = raw.encode("utf-8") if isinstance(raw, str) else raw
        frame = pd.read_csv(BytesIO(payload))
    else:
        raise TypeError("source must be a DataFrame, path, or readable CSV stream")
    if frame.empty:
        raise ValueError("Security master source is empty.")
    return frame, payload


def normalise_security_master(
    source: pd.DataFrame | str | Path | BinaryIO | TextIO,
    *,
    exchange: str = "NSE",
    source_name: str,
    source_url: str,
    retrieved_at: str,
) -> pd.DataFrame:
    """Validate and normalise an exchange security-master snapshot."""
    exchange = str(exchange).strip().upper()
    if not exchange:
        raise ValueError("exchange is required.")
    if not source_name.strip() or not source_url.startswith("https://"):
        raise ValueError("source_name and an HTTPS source_url are required.")
    retrieved = pd.Timestamp(retrieved_at)
    if retrieved.tzinfo is None:
        raise ValueError("retrieved_at must include a timezone.")
    retrieved = retrieved.tz_convert("UTC")

    raw, payload = _read(source)
    columns = {_key(column): column for column in raw.columns}
    selected = {}
    for target, aliases in ALIASES.items():
        found = next((columns[a] for a in aliases if a in columns), None)
        if found is not None:
            selected[target] = found
    missing = {"symbol", "series", "isin"}.difference(selected)
    if missing:
        raise ValueError(f"Security master is missing required fields: {', '.join(sorted(missing))}.")

    result = pd.DataFrame()
    for field in ALIASES:
        result[field] = raw[selected[field]] if field in selected else pd.NA
    for field in ALIASES:
        result[field] = result[field].astype("string").str.strip().replace("", pd.NA)

    if result[["symbol", "series", "isin"]].isna().any().any():
        raise ValueError("Security master contains blank symbol, series or ISIN values.")
    result["symbol"] = result["symbol"].str.upper()
    result["series"] = result["series"].str.upper()
    if result["isin"].notna().any():
        valid = result["isin"].str.fullmatch(r"IN[A-Z0-9]{10}", na=False)
        if not valid.all():
            raise ValueError("Security master contains malformed ISIN values.")
    if result.duplicated(["symbol", "series"]).any():
        raise ValueError("Security master contains duplicate exchange symbol/series keys.")

    result.insert(0, "exchange", exchange)
    result.insert(0, "instrument_id", exchange + ":" + result["symbol"] + ":" + result["series"])
    result["instrument_id"] = result["instrument_id"].where(
        result["isin"].isna(), exchange + ":" + result["isin"]
    )
    result["source_name"] = source_name.strip()
    result["source_url"] = source_url
    result["retrieved_at"] = retrieved
    result["source_hash"] = sha256(payload).hexdigest()
    return result[MASTER_COLUMNS].sort_values(["symbol", "series"]).reset_index(drop=True)


def reconcile_constituents(
    constituents: pd.DataFrame,
    security_master: pd.DataFrame,
    *,
    exchange: str = "NSE",
) -> pd.DataFrame:
    """Map index members to exchange instruments using ISIN, then symbol+series.

    Ambiguous and unresolved rows are retained with explicit statuses.
    """
    required_members = {"symbol", "isin", "series"}
    required_master = {"instrument_id", "exchange", "symbol", "isin", "series"}
    if not required_members.issubset(constituents.columns):
        raise ValueError("Constituent snapshot must contain symbol, isin and series.")
    if not required_master.issubset(security_master.columns):
        raise ValueError("Security master is missing canonical instrument fields.")

    master = security_master.loc[
        security_master["exchange"].astype(str).str.upper().eq(exchange.upper())
    ].copy()
    rows = []
    for member in constituents.itertuples(index=False):
        symbol = str(member.symbol).strip().upper()
        isin = getattr(member, "isin", pd.NA)
        series = getattr(member, "series", pd.NA)
        candidates = master.iloc[0:0]
        method = "unresolved"
        if pd.notna(isin) and str(isin).strip():
            candidates = master.loc[master["isin"].astype(str).eq(str(isin).strip())]
            method = "isin"
            # ISIN and symbol/series must agree. A valid ISIN attached to a
            # different constituent symbol is a source conflict, not a match.
            if len(candidates) == 1:
                candidate = candidates.iloc[0]
                if (
                    str(candidate["symbol"]).strip().upper() != symbol
                    or (
                        pd.notna(series)
                        and str(series).strip()
                        and str(candidate["series"]).strip().upper() != str(series).strip().upper()
                    )
                ):
                    candidates = master.iloc[0:0]
        # A supplied ISIN is authoritative. Never fall back to a symbol match
        # when that ISIN fails: symbols can be reused or changed over time.
        if pd.isna(isin) or not str(isin).strip():
            if pd.notna(series) and str(series).strip():
                candidates = master.loc[
                    master["symbol"].astype(str).str.upper().eq(symbol)
                    & master["series"].astype(str).str.upper().eq(str(series).strip().upper())
                ]
                method = "symbol_series"
        if len(candidates) == 1:
            instrument_id = candidates.iloc[0]["instrument_id"]
            status = "matched"
        elif len(candidates) > 1:
            instrument_id = pd.NA
            status = "ambiguous"
        else:
            instrument_id = pd.NA
            status = "unresolved"
        rows.append({
            "symbol": symbol,
            "isin": isin,
            "series": series,
            "instrument_id": instrument_id,
            "match_method": method if status == "matched" else status,
            "match_status": status,
        })
    return pd.DataFrame(rows)
