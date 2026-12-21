"""Retrieve and validate the official NSE equity security-master snapshot."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from typing import Any

import pandas as pd
import requests

NSE_EQUITY_MASTER_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
MAX_MASTER_BYTES = 20 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 25
REQUIRED_COLUMNS = {"company_name", "symbol", "series", "isin"}


class NSESecurityMasterError(RuntimeError):
    """Raised when the NSE security master cannot be safely retrieved."""


def _column_map(columns: list[str]) -> dict[str, str]:
    return {str(column).strip().casefold(): str(column) for column in columns}


def parse_nse_equity_security_master(
    payload: bytes,
    *,
    retrieved_at: str | None = None,
    source_url: str = NSE_EQUITY_MASTER_URL,
    minimum_rows: int = 1,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Parse a complete CSV response and reject malformed or suspicious snapshots."""
    if not isinstance(payload, bytes) or not payload:
        raise NSESecurityMasterError("NSE security-master response is empty.")
    if len(payload) > MAX_MASTER_BYTES:
        raise NSESecurityMasterError("NSE security-master response exceeds 20 MiB.")
    try:
        raw = pd.read_csv(BytesIO(payload), dtype="string")
    except Exception as exc:
        raise NSESecurityMasterError(f"Could not parse NSE security-master CSV: {exc}") from exc
    columns = _column_map(list(raw.columns))
    aliases = {
        "company_name": ("company_name", "name of company"),
        "symbol": ("symbol",),
        "series": ("series",),
        "isin": ("isin number", "isin"),
    }
    selected = {}
    for target, candidates in aliases.items():
        match = next((columns[name] for name in candidates if name in columns), None)
        if match is not None:
            selected[target] = match
    missing = REQUIRED_COLUMNS.difference(selected)
    if missing:
        raise NSESecurityMasterError(
            "NSE security-master CSV is missing columns: " + ", ".join(sorted(missing))
        )
    master = pd.DataFrame({key: raw[column].astype("string").str.strip()
                           for key, column in selected.items()})
    for key in master.columns:
        master[key] = master[key].replace("", pd.NA)
    if len(master) < minimum_rows:
        raise NSESecurityMasterError(
            f"NSE security-master CSV has {len(master)} rows; minimum expected is {minimum_rows}."
        )
    if master[list(REQUIRED_COLUMNS)].isna().any().any():
        raise NSESecurityMasterError("NSE security master contains blank required identity fields.")
    master["symbol"] = master["symbol"].str.upper()
    master["series"] = master["series"].str.upper()
    master["isin"] = master["isin"].str.upper()
    if not master["isin"].str.fullmatch(r"IN[A-Z0-9]{10}", na=False).all():
        raise NSESecurityMasterError("NSE security master contains malformed ISIN values.")
    if master.duplicated(["symbol", "series"]).any():
        raise NSESecurityMasterError("NSE security master contains duplicate symbol/series keys.")
    if master["isin"].duplicated().any():
        # A security master can legitimately contain multiple series for one ISIN;
        # preserve these rows for resolver ambiguity checks instead of rejecting them.
        pass
    stamp = retrieved_at or datetime.now(timezone.utc).isoformat()
    parsed_stamp = pd.Timestamp(stamp)
    if parsed_stamp.tzinfo is None:
        raise NSESecurityMasterError("retrieved_at must include an explicit timezone.")
    metadata = {
        "source_url": source_url,
        "retrieved_at": parsed_stamp.tz_convert("UTC").isoformat(),
        "payload_sha256": sha256(payload).hexdigest(),
        "payload_bytes": len(payload),
        "row_count": int(len(master)),
        "schema_columns": list(raw.columns),
    }
    return master, metadata


def fetch_nse_equity_security_master(
    *,
    session: requests.Session | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    source_url: str = NSE_EQUITY_MASTER_URL,
) -> tuple[pd.DataFrame, dict[str, Any], bytes]:
    """Fetch the official NSE equity master over HTTPS and validate it."""
    if not source_url.startswith("https://"):
        raise NSESecurityMasterError("Security-master source must use HTTPS.")
    client = session or requests.Session()
    try:
        response = client.get(
            source_url,
            headers={
                "User-Agent": "ATLAS-Finance/1.0 (security-master validation)",
                "Accept": "text/csv,application/octet-stream;q=0.9,*/*;q=0.1",
            },
            timeout=timeout,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise NSESecurityMasterError(f"Could not fetch NSE security master: {exc}") from exc
    payload = response.content
    master, metadata = parse_nse_equity_security_master(
        payload, source_url=source_url, minimum_rows=1000
    )
    metadata["http_status"] = int(response.status_code)
    metadata["content_type"] = response.headers.get("Content-Type", "")
    metadata["etag"] = response.headers.get("ETag", "")
    metadata["last_modified"] = response.headers.get("Last-Modified", "")
    return master, metadata, payload
