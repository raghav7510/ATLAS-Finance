"""Deterministic reconciliation of provider actions against exchange records.

Inputs must already be normalized from source documents. This module does not
scrape undocumented endpoints or infer amounts/ratios from free-text subjects.
Dividend, split, bonus and consolidation events are compared when both sides
provide normalized values and exact identity/date keys.
"""
from __future__ import annotations

import math
import re
from collections.abc import Mapping

import pandas as pd


ISIN_PATTERN = re.compile(r"^[A-Z]{2}[A-Z0-9]{10}$")
SUPPORTED_EVENT_TYPES = {"dividend", "stock_split", "bonus_issue", "share_consolidation"}
EVENT_TYPE_ALIASES = {
    "split": "stock_split",
    "bonus": "bonus_issue",
    "consolidation": "share_consolidation",
}
RESULT_COLUMNS = [
    "isin", "ex_date", "event_type", "status", "exchange_value",
    "provider_value", "difference", "exchange_source_url",
    "exchange_source_record_id", "exchange_raw_description",
    "provider_symbol", "provider_name", "provider_retrieved_at",
    "identity_match_method",
]


class CorporateActionReconciliationError(ValueError):
    """Raised when reconciliation inputs violate the normalized data contract."""


def _required_columns(frame: pd.DataFrame, required: set[str], label: str) -> None:
    if not isinstance(frame, pd.DataFrame):
        raise CorporateActionReconciliationError(f"{label} input must be a DataFrame.")
    missing = required.difference(frame.columns)
    if missing:
        raise CorporateActionReconciliationError(
            f"{label} input is missing columns: {', '.join(sorted(missing))}."
        )


def _normalise_date(value: object, label: str) -> str:
    stamp = pd.to_datetime(value, errors="coerce")
    if pd.isna(stamp):
        raise CorporateActionReconciliationError(f"{label} contains an invalid event date.")
    if getattr(stamp, "tzinfo", None) is not None:
        stamp = stamp.tz_convert("Asia/Kolkata")
    return stamp.strftime("%Y-%m-%d")


def _normalise_value(value: object, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise CorporateActionReconciliationError(f"{label} contains a non-numeric value.") from exc
    if not math.isfinite(number) or number <= 0:
        raise CorporateActionReconciliationError(f"{label} must be finite and greater than zero.")
    return number


def _normalise_event_type(value: object) -> str:
    event_type = str(value).strip().lower()
    return EVENT_TYPE_ALIASES.get(event_type, event_type)


def _normalise_isin(value: object) -> str:
    isin = str(value).strip().upper()
    if not ISIN_PATTERN.fullmatch(isin):
        raise CorporateActionReconciliationError(f"Invalid or missing ISIN: {isin!r}.")
    return isin


def reconcile_corporate_action_events(
    exchange_events: pd.DataFrame,
    provider_events: pd.DataFrame,
    symbol_to_isin: Mapping[str, str],
    *,
    dividend_tolerance: float = 0.01,
    split_tolerance: float = 1e-8,
) -> pd.DataFrame:
    """Compare normalized exchange and Yahoo-style provider event observations.

    Exchange schema:
      isin, ex_date, event_type, value, source_url, source_record_id,
      raw_description
    Provider schema:
      symbol, date, event_type, value, provider, retrieved_at

    Values are INR per share for dividends and new shares per old share for
    splits, bonuses and consolidations. Event aliases (split, bonus and
    consolidation) are normalised explicitly. Matching requires ISIN + ex-date
    + event type. Symbols and
    company names are never used as a fuzzy identity join.
    """
    _required_columns(
        exchange_events,
        {"isin", "ex_date", "event_type", "value", "source_url",
         "source_record_id", "raw_description"},
        "Exchange",
    )
    _required_columns(
        provider_events,
        {"symbol", "date", "event_type", "value", "provider", "retrieved_at"},
        "Provider",
    )
    if not math.isfinite(dividend_tolerance) or dividend_tolerance < 0:
        raise CorporateActionReconciliationError("dividend_tolerance must be finite and non-negative.")
    if not math.isfinite(split_tolerance) or split_tolerance < 0:
        raise CorporateActionReconciliationError("split_tolerance must be finite and non-negative.")

    mapping = {
        str(symbol).strip().upper(): _normalise_isin(isin)
        for symbol, isin in symbol_to_isin.items()
        if str(symbol).strip()
    }

    exchange_rows: dict[tuple[str, str, str], list[dict]] = {}
    exchange_symbol_keys: dict[tuple[str, str, str], set[tuple[str, str, str]]] = {}
    for _, row in exchange_events.iterrows():
        isin = _normalise_isin(row["isin"])
        event_type = _normalise_event_type(row["event_type"])
        if event_type not in SUPPORTED_EVENT_TYPES:
            continue
        date = _normalise_date(row["ex_date"], "Exchange")
        value = _normalise_value(row["value"], "Exchange")
        key = (isin, date, event_type)
        raw_symbol = row.get("symbol", "")
        exchange_symbol = "" if pd.isna(raw_symbol) else str(raw_symbol).strip().upper()
        exchange_rows.setdefault(key, []).append({
            "value": value,
            "source_url": str(row["source_url"]).strip(),
            "source_record_id": str(row["source_record_id"]).strip(),
            "raw_description": str(row["raw_description"]).strip(),
            "symbol": exchange_symbol,
        })
        if exchange_symbol:
            exchange_symbol_keys.setdefault(
                (exchange_symbol, date, event_type), set()
            ).add(key)

    provider_rows: dict[tuple[str, str, str], list[dict]] = {}
    unverified_provider_rows: list[dict] = []
    for _, row in provider_events.iterrows():
        symbol = str(row["symbol"]).strip().upper()
        event_type = _normalise_event_type(row["event_type"])
        if event_type not in SUPPORTED_EVENT_TYPES:
            continue
        date = _normalise_date(row["date"], "Provider")
        value = _normalise_value(row["value"], "Provider")
        mapped_key = (mapping[symbol], date, event_type) if symbol in mapping else None
        symbol_date_keys = exchange_symbol_keys.get((symbol, date, event_type), set())
        if mapped_key in exchange_rows:
            key = mapped_key
            identity_match_method = "exact_isin_date_event_type"
        elif len(symbol_date_keys) == 1:
            # A current security-master ISIN can differ from the ISIN recorded
            # for a historical event after a corporate-action-driven ISIN change.
            # Bridge only when the exchange itself supplies one exact symbol/date/type
            # candidate; never use fuzzy company-name matching.
            key = next(iter(symbol_date_keys))
            identity_match_method = "exact_exchange_symbol_date_event_type_bridge"
        elif mapped_key is not None:
            key = mapped_key
            identity_match_method = "current_security_master_symbol_mapping"
        else:
            unverified_provider_rows.append({
                "isin": None, "ex_date": date, "event_type": event_type,
                "status": "unverified_identity", "exchange_value": None,
                "provider_value": value, "difference": None,
                "exchange_source_url": None, "exchange_source_record_id": None,
                "exchange_raw_description": None, "provider_symbol": symbol,
                "provider_name": str(row["provider"]).strip(),
                "provider_retrieved_at": str(row["retrieved_at"]).strip(),
                "identity_match_method": "unverified_no_symbol_mapping",
            })
            continue
        provider_rows.setdefault(key, []).append({
            "value": value,
            "symbol": symbol,
            "provider": str(row["provider"]).strip(),
            "retrieved_at": str(row["retrieved_at"]).strip(),
            "identity_match_method": identity_match_method,
        })

    results: list[dict] = []
    for key in sorted(set(exchange_rows) | set(provider_rows)):
        exchange_matches = exchange_rows.get(key, [])
        provider_matches = provider_rows.get(key, [])
        exchange = exchange_matches[0] if len(exchange_matches) == 1 else None
        provider = provider_matches[0] if len(provider_matches) == 1 else None

        if len(exchange_matches) > 1:
            status = "ambiguous_exchange"
        elif len(provider_matches) > 1:
            status = "ambiguous_provider"
        elif not exchange_matches:
            status = "provider_only"
        elif not provider_matches:
            status = "exchange_only"
        else:
            tolerance = dividend_tolerance if key[2] == "dividend" else split_tolerance
            difference = provider["value"] - exchange["value"]
            status = "matched" if abs(difference) <= tolerance else "value_mismatch"

        results.append({
            "isin": key[0],
            "ex_date": key[1],
            "event_type": key[2],
            "status": status,
            "exchange_value": exchange["value"] if exchange else None,
            "provider_value": provider["value"] if provider else None,
            "difference": (
                provider["value"] - exchange["value"]
                if exchange is not None and provider is not None else None
            ),
            "exchange_source_url": exchange["source_url"] if exchange else None,
            "exchange_source_record_id": exchange["source_record_id"] if exchange else None,
            "exchange_raw_description": exchange["raw_description"] if exchange else None,
            "provider_symbol": provider["symbol"] if provider else None,
            "provider_name": provider["provider"] if provider else None,
            "provider_retrieved_at": provider["retrieved_at"] if provider else None,
            "identity_match_method": (
                provider["identity_match_method"] if provider else None
            ),
        })

    results.extend(unverified_provider_rows)
    if not results:
        return pd.DataFrame(columns=RESULT_COLUMNS)
    return pd.DataFrame(results, columns=RESULT_COLUMNS).sort_values(
        ["ex_date", "isin", "event_type", "status"],
        na_position="last",
    ).reset_index(drop=True)
