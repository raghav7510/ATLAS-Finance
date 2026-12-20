"""Source-traceable index constituent snapshot normalisation.

This module deliberately does not fetch data. A provider adapter must retrieve a
permitted source file and pass its bytes/DataFrame plus provenance to this layer.
"""
from __future__ import annotations

from datetime import date
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from typing import BinaryIO, TextIO
import re

import pandas as pd


INDEX_CODE = "NIFTY500"
OUTPUT_COLUMNS = [
    "index_code", "symbol", "company_name", "isin", "industry", "series",
    "effective_from", "effective_to", "snapshot_id", "source_name",
    "source_url", "retrieved_at",
]
COLUMN_ALIASES = {
    "symbol": ("symbol", "trading symbol", "nse symbol", "ticker"),
    "company_name": ("company name", "company", "name", "security name"),
    "isin": ("isin", "isin code", "isin number"),
    "industry": ("industry", "sector", "industry name"),
    "series": ("series", "security series"),
}


def _column_key(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value).strip().lower()).strip()


def _read_source(source: pd.DataFrame | str | Path | BinaryIO | TextIO) -> tuple[pd.DataFrame, bytes]:
    if isinstance(source, pd.DataFrame):
        frame = source.copy()
        payload = frame.to_csv(index=False).encode("utf-8")
    elif isinstance(source, (str, Path)):
        payload = Path(source).read_bytes()
        frame = pd.read_csv(BytesIO(payload))
    elif hasattr(source, "read"):
        content = source.read()
        if isinstance(content, str):
            payload = content.encode("utf-8")
            frame = pd.read_csv(StringIO(content))
        else:
            payload = content
            frame = pd.read_csv(BytesIO(content))
    else:
        raise TypeError("source must be a DataFrame, path, or readable CSV stream")
    if frame.empty:
        raise ValueError("Constituent source is empty.")
    return frame, payload


def normalise_constituent_snapshot(
    source: pd.DataFrame | str | Path | BinaryIO | TextIO,
    *,
    snapshot_date: date | str,
    source_url: str,
    retrieved_at: str,
    source_name: str = "NSE Indices",
    expected_count: int | None = None,
) -> pd.DataFrame:
    """Return a validated NIFTY 500 membership snapshot with immutable provenance.

    snapshot_date is the date the membership list represents, not retrieval time.
    Historical membership must come from dated snapshots or official notices,
    never be inferred from today's constituent list.
    """
    if not source_url or not source_url.startswith(("https://", "http://")):
        raise ValueError("A valid source_url is required for provenance.")
    as_of = pd.Timestamp(snapshot_date).date()
    retrieved = pd.Timestamp(retrieved_at)
    if retrieved.tzinfo is None:
        raise ValueError("retrieved_at must include a timezone.")
    retrieved = retrieved.tz_convert("UTC")

    raw, payload = _read_source(source)
    normalised = {_column_key(c): c for c in raw.columns}
    selected: dict[str, str] = {}
    for target, aliases in COLUMN_ALIASES.items():
        match = next((normalised[a] for a in aliases if a in normalised), None)
        if match is not None:
            selected[target] = match
    missing = {"symbol", "company_name"}.difference(selected)
    if missing:
        raise ValueError(f"Constituent file is missing required fields: {', '.join(sorted(missing))}.")

    result = pd.DataFrame()
    for field in COLUMN_ALIASES:
        result[field] = raw[selected[field]] if field in selected else pd.NA
    for field in ("symbol", "company_name", "isin", "industry", "series"):
        result[field] = result[field].astype("string").str.strip().replace("", pd.NA)

    if result["symbol"].isna().any() or result["company_name"].isna().any():
        raise ValueError("Constituent rows contain blank symbols or company names.")
    result["symbol"] = result["symbol"].str.upper()
    if result["symbol"].duplicated().any():
        duplicates = sorted(result.loc[result["symbol"].duplicated(keep=False), "symbol"].unique().tolist())
        raise ValueError(f"Duplicate constituent symbols: {', '.join(duplicates)}.")
    if result["isin"].notna().any():
        invalid_isin = result["isin"].notna() & ~result["isin"].str.fullmatch(r"IN[A-Z0-9]{10}", na=False)
        if invalid_isin.any():
            raise ValueError("Constituent file contains malformed ISIN values.")
        if result["isin"].dropna().duplicated().any():
            raise ValueError("Constituent file contains duplicate ISIN values.")
    if expected_count is not None and len(result) != expected_count:
        raise ValueError(f"Expected {expected_count} constituents; received {len(result)}.")

    result.insert(0, "index_code", INDEX_CODE)
    result["effective_from"] = pd.Timestamp(as_of)
    result["effective_to"] = pd.NaT
    result["snapshot_id"] = sha256(payload).hexdigest()
    result["source_name"] = source_name.strip()
    result["source_url"] = source_url
    result["retrieved_at"] = retrieved
    return result[OUTPUT_COLUMNS].sort_values("symbol").reset_index(drop=True)


def compare_membership_snapshots(previous: pd.DataFrame, current: pd.DataFrame) -> pd.DataFrame:
    """Compare two validated snapshots and report membership additions/removals."""
    required = {"index_code", "symbol", "effective_from", "snapshot_id"}
    for label, frame in (("previous", previous), ("current", current)):
        if not isinstance(frame, pd.DataFrame) or not required.issubset(frame.columns):
            raise ValueError(f"{label} snapshot is missing required membership fields.")
        if frame["symbol"].duplicated().any():
            raise ValueError(f"{label} snapshot contains duplicate symbols.")
    prev_symbols, curr_symbols = set(previous["symbol"]), set(current["symbol"])
    prev_date = pd.to_datetime(previous["effective_from"]).min()
    curr_date = pd.to_datetime(current["effective_from"]).min()
    if pd.isna(prev_date) or pd.isna(curr_date) or curr_date <= prev_date:
        raise ValueError("Current snapshot date must be later than previous snapshot date.")
    rows = [
        {"symbol": symbol, "event": "ADDED", "effective_date": curr_date}
        for symbol in sorted(curr_symbols - prev_symbols)
    ] + [
        {"symbol": symbol, "event": "REMOVED", "effective_date": curr_date}
        for symbol in sorted(prev_symbols - curr_symbols)
    ]
    return pd.DataFrame(rows, columns=["symbol", "event", "effective_date"])
