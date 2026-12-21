"""Conservative normalisation of official NSE Corporate Actions CSV exports.

The adapter preserves the exchange's original purpose text and only extracts
unambiguous per-share dividends and face-value subdivisions. Other event types
are routed to manual review; no event economics are guessed.
"""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import IO

import pandas as pd


NSE_SOURCE_URL = "https://www.nseindia.com/companies-listing/corporate-filings-actions"
EVENT_COLUMNS = [
    "isin", "ex_date", "event_type", "value", "source_url",
    "source_record_id", "raw_description",
]
REVIEW_COLUMNS = [
    "symbol", "series", "company_name", "ex_date", "purpose",
    "review_reason", "source_url", "source_record_id", "raw_record",
]

COLUMN_ALIASES = {
    "symbol": {"symbol", "ticker"},
    "company_name": {"company_name", "company", "name"},
    "series": {"series"},
    "purpose": {"purpose", "subject", "details"},
    "face_value": {"face_value", "facevalue", "face_val"},
    "ex_date": {"ex_date", "exdate", "ex date"},
    "record_date": {"record_date", "recorddate", "record date"},
}


class NSECorporateActionImportError(ValueError):
    """Raised when the NSE export does not satisfy the expected source contract."""


def _column_key(value: object) -> str:
    return " ".join(str(value).strip().lower().replace("_", " ").replace("-", " ").split())


def _resolve_columns(frame: pd.DataFrame) -> dict[str, str]:
    lookup = {_column_key(column): str(column) for column in frame.columns}
    resolved = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        match = next((lookup[alias] for alias in aliases if alias in lookup), None)
        if match is not None:
            resolved[canonical] = match
    required = {"symbol", "purpose", "ex_date"}
    missing = required.difference(resolved)
    if missing:
        raise NSECorporateActionImportError(
            "NSE CSV is missing required columns: " + ", ".join(sorted(missing))
        )
    return resolved


def _clean_text(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    return "" if text in {"-", "nan", "None"} else text


def _parse_date(value: object) -> str | None:
    text = _clean_text(value)
    if not text:
        return None
    stamp = pd.to_datetime(text, errors="coerce", dayfirst=True)
    if pd.isna(stamp):
        return None
    return stamp.strftime("%Y-%m-%d")


def _record_id(raw_record: dict) -> str:
    payload = "|".join(f"{key}={raw_record[key]}" for key in sorted(raw_record))
    return "NSE-CA-" + sha256(payload.encode("utf-8")).hexdigest()[:20]


def _resolve_isin(symbol: str, series: str, universe: pd.DataFrame) -> tuple[str | None, str]:
    required = {"symbol", "isin"}
    if not required.issubset(universe.columns):
        raise NSECorporateActionImportError(
            "Instrument snapshot must contain symbol and isin columns."
        )
    members = universe.copy()
    members["symbol"] = members["symbol"].astype("string").str.strip().str.upper()
    members["isin"] = members["isin"].astype("string").str.strip().str.upper()
    candidates = members.loc[
        members["symbol"].eq(symbol) & members["isin"].notna() & members["isin"].ne("")
    ]
    if "match_status" in candidates.columns:
        candidates = candidates.loc[candidates["match_status"].eq("matched")]
    if series and "series" in candidates.columns:
        snapshot_series = candidates["series"].astype("string").str.strip().str.upper()
        exact = candidates.loc[snapshot_series.eq(series)]
        if not exact.empty:
            candidates = exact
        else:
            # Membership snapshots may omit series. Only then permit a unique
            # symbol-to-ISIN resolution; never override a populated mismatch.
            blank_series = candidates.loc[snapshot_series.isna() | snapshot_series.eq("")]
            candidates = blank_series
    isins = sorted(set(candidates["isin"].dropna().tolist()))
    if len(isins) == 1:
        return isins[0], "matched"
    if not isins:
        return None, "unresolved_identity"
    return None, "ambiguous_identity"


def _classify_purpose(purpose: str) -> tuple[str | None, float | None, str]:
    text = " ".join(purpose.strip().lower().replace(",", "").split())

    # Dividend extraction requires an explicit INR/share amount. Percentages,
    # dividend yields, interest rates and generic "dividend" labels are not enough.
    import re
    dividend = re.search(
        r"\bdividend\b.*?\brs\.?\s*([0-9]+(?:\.[0-9]+)?)\s*(?:/-)?\s*per\s+(?:equity\s+)?share\b",
        text,
    )
    if dividend:
        return "dividend", float(dividend.group(1)), "parsed_explicit_rupees_per_share"

    # Only an explicit face-value sub-division old -> new is converted into
    # a share multiplier. Bonus ratios are deliberately excluded.
    split = re.search(
        r"(?:face\s*value\s*)?(?:split|sub[- ]?division).*?from\s*rs\.?\s*([0-9]+(?:\.[0-9]+)?)\s*(?:/-)?\s*(?:per\s+share\s*)?to\s*rs\.?\s*([0-9]+(?:\.[0-9]+)?)",
        text,
    )
    if split:
        old_value, new_value = float(split.group(1)), float(split.group(2))
        if old_value > 0 and new_value > 0 and old_value != new_value:
            return "stock_split", old_value / new_value, "parsed_explicit_face_value_subdivision"

    return None, None, "unsupported_or_ambiguous_purpose"


def normalise_nse_corporate_actions(
    source: pd.DataFrame | str | Path | IO[str],
    universe: pd.DataFrame,
    *,
    source_url: str = NSE_SOURCE_URL,
    retrieved_at: str | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (normalised_events, manual_review_rows) from an NSE CSV export.

    The instrument snapshot must be selected for the corporate-action period.
    Identity resolution uses exact symbol/series where possible and only falls
    back to symbol when that symbol maps to exactly one ISIN in the snapshot.
    Company name is retained as evidence but never used as an identity join.
    """
    try:
        frame = source.copy() if isinstance(source, pd.DataFrame) else pd.read_csv(source, dtype="string")
    except Exception as exc:
        raise NSECorporateActionImportError(f"Could not read NSE corporate-action CSV: {exc}") from exc
    if frame.empty:
        return pd.DataFrame(columns=EVENT_COLUMNS), pd.DataFrame(columns=REVIEW_COLUMNS)

    columns = _resolve_columns(frame)
    events: list[dict] = []
    review: list[dict] = []
    retrieved = retrieved_at or pd.Timestamp.now(tz="Asia/Kolkata").isoformat()

    for _, row in frame.iterrows():
        raw = {str(column): _clean_text(row[column]) for column in frame.columns}
        symbol = _clean_text(row[columns["symbol"]]).upper()
        series = _clean_text(row[columns["series"]]).upper() if "series" in columns else ""
        company = _clean_text(row[columns["company_name"]]) if "company_name" in columns else ""
        purpose = _clean_text(row[columns["purpose"]])
        ex_date = _parse_date(row[columns["ex_date"]])
        record_id = _record_id(raw)

        reason = None
        if not symbol:
            reason = "missing_symbol"
        elif not purpose:
            reason = "missing_purpose"
        elif not ex_date:
            reason = "invalid_or_missing_ex_date"

        isin = None
        if reason is None:
            isin, identity_status = _resolve_isin(symbol, series, universe)
            if identity_status != "matched":
                reason = identity_status

        event_type = value = None
        parse_status = "not_parsed"
        if reason is None:
            event_type, value, parse_status = _classify_purpose(purpose)
            if event_type is None:
                reason = parse_status

        if reason is not None:
            review.append({
                "symbol": symbol, "series": series, "company_name": company,
                "ex_date": ex_date, "purpose": purpose, "review_reason": reason,
                "source_url": source_url, "source_record_id": record_id,
                "raw_record": raw,
            })
            continue

        events.append({
            "isin": isin,
            "ex_date": ex_date,
            "event_type": event_type,
            "value": value,
            "source_url": source_url,
            "source_record_id": record_id,
            "raw_description": purpose,
        })

    return pd.DataFrame(events, columns=EVENT_COLUMNS), pd.DataFrame(review, columns=REVIEW_COLUMNS)
