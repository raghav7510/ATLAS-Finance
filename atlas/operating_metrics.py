"""Strict normalisation of filing-linked operating-metric observations.

Accepts exported structured responses from a source connector. It preserves
provider evidence and comparability dimensions; it never merges observations
with different scope, basis, book, loan base or frequency.
"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from typing import Any

import pandas as pd


class OperatingMetricError(ValueError):
    """Raised when a source payload cannot be safely normalised."""


SUPPORTED_METRICS = {
    "net_interest_margin", "gnpa_ratio", "nnpa_ratio", "pcr",
    "credit_cost", "crar", "tier1_ratio", "tier2_ratio", "cet1_ratio",
    "aum", "average_interest_earning_assets",
}
OUTPUT_COLUMNS = [
    "Symbol", "Sector group", "Metric", "Value", "Unit", "Period end",
    "Frequency", "Scope", "Basis", "Book", "Loan base", "Asset base",
    "Source reference", "Source news ID", "Source page", "Source quote",
    "Confidence", "Unit status", "Disclosed at", "Cached at", "Stale",
    "Comparability note", "Date check", "Metric ID",
]


def _payload_object(payload: Any) -> dict:
    if isinstance(payload, bytes):
        payload = payload.decode("utf-8-sig")
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise OperatingMetricError(f"Invalid JSON payload: {exc}") from exc
    if not isinstance(payload, Mapping):
        raise OperatingMetricError("Payload must be a JSON object.")
    if payload.get("status") != "success":
        raise OperatingMetricError("Source payload status must be success.")
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise OperatingMetricError("Payload is missing its data object.")
    # DalalOS returns freshness/cache metadata at the response envelope,
    # while some exports place it inside data. Preserve both forms.
    result = dict(data)
    result["_envelope_stale"] = payload.get("stale")
    result["_envelope_cached_at"] = payload.get("cached_at")
    return result


_MONTHS = {
    name.lower(): number
    for number, names in enumerate(
        [
            ("January", "Jan"), ("February", "Feb"), ("March", "Mar"),
            ("April", "Apr"), ("May",), ("June", "Jun"),
            ("July", "Jul"), ("August", "Aug"), ("September", "Sep", "Sept"),
            ("October", "Oct"), ("November", "Nov"), ("December", "Dec"),
        ],
        start=1,
    )
    for name in names
}


def _dates_in_quote(quote: str) -> set[pd.Timestamp]:
    """Extract unambiguous full dates; ignore month/day references without a year."""
    found: set[pd.Timestamp] = set()
    iso_pattern = r"(?<!\d)(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])(?!\d)"
    for match in re.finditer(iso_pattern, quote):
        try:
            found.add(pd.Timestamp(match.group(0)))
        except ValueError:
            continue
    # Capture alphabetic month tokens first, then validate against the
    # explicit month dictionary. This avoids regex alternation edge cases.
    named_patterns = (
        (r"(?<!\w)(\d{1,2})\s+([A-Za-z]+)[,]?\s+(20\d{2})(?!\d)", "day_first"),
        (r"(?<!\w)([A-Za-z]+)\s+(\d{1,2})[,]?\s+(20\d{2})(?!\d)", "month_first"),
    )
    for pattern, order in named_patterns:
        for match in re.finditer(pattern, quote):
            first, second, year_text = match.groups()
            if order == "day_first":
                day, month_name = int(first), second.lower()
            else:
                month_name, day = first.lower(), int(second)
            month = _MONTHS.get(month_name)
            if month is None:
                continue
            try:
                found.add(pd.Timestamp(year=int(year_text), month=month, day=day))
            except ValueError:
                continue
    return found

def comparable_observations(observations: pd.DataFrame) -> pd.DataFrame:
    """Return only cross-company rows with fully specified, matching dimensions and period.

    A group must contain at least two symbols and agree exactly on metric,
    unit, period end, frequency, scope, basis, book, loan base and asset base.
    Unspecified dimensions are excluded rather than treated as equivalent.
    """
    if not isinstance(observations, pd.DataFrame):
        raise TypeError("observations must be a DataFrame.")
    if observations.empty:
        return observations.copy()
    # Compare only dimensions meaningful for each metric. Irrelevant blank
    # dimensions must not suppress a valid peer comparison.
    metric_dimensions = {
        "gnpa_ratio": ["Frequency", "Scope", "Basis", "Book", "Loan base"],
        "nnpa_ratio": ["Frequency", "Scope", "Basis", "Book", "Loan base"],
        "pcr": ["Frequency", "Scope", "Basis", "Book", "Loan base"],
        "net_interest_margin": ["Frequency", "Scope", "Basis", "Asset base"],
        "credit_cost": ["Frequency", "Scope", "Basis", "Loan base"],
        "crar": ["Frequency", "Scope", "Basis"],
        "tier1_ratio": ["Frequency", "Scope", "Basis"],
        "tier2_ratio": ["Frequency", "Scope", "Basis"],
        "cet1_ratio": ["Frequency", "Scope", "Basis"],
        "aum": ["Frequency", "Scope", "Basis"],
        "average_interest_earning_assets": ["Frequency", "Scope", "Basis"],
    }
    data = observations.copy()
    comparable_parts = []
    unknown = {"", "unspecified", "unknown", "unstated", "none", "nan"}
    for metric, relevant in metric_dimensions.items():
        subset = data.loc[data["Metric"] == metric].copy()
        required = ["Unit", "Period end", *relevant]
        for column in required:
            subset = subset.loc[subset[column].notna()]
            subset = subset.loc[~subset[column].astype(str).str.strip().str.lower().isin(unknown)]
        if subset.empty:
            continue
        group_columns = ["Metric", *required]
        counts = subset.groupby(group_columns, dropna=False)["Symbol"].transform("nunique")
        comparable_parts.append(subset.loc[counts >= 2])
    if not comparable_parts:
        return data.iloc[0:0].copy()
    return pd.concat(comparable_parts, ignore_index=True).sort_values(
        ["Metric", "Period end", "Symbol"]
    ).reset_index(drop=True)


def normalise_operating_metrics(
    payload: Any,
    symbol: str,
    sector_group: str,
    min_confidence: float = 0.80,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (accepted observations, rejected observations) with evidence."""
    ticker = str(symbol).strip().upper()
    group = str(sector_group).strip().lower()
    if not ticker:
        raise OperatingMetricError("An NSE symbol is required.")
    if group not in {"bank", "nbfc"}:
        raise OperatingMetricError("sector_group must be 'bank' or 'nbfc'.")
    if not math.isfinite(float(min_confidence)) or not 0 <= float(min_confidence) <= 1:
        raise ValueError("min_confidence must be between 0 and 1.")
    data = _payload_object(payload)
    if data.get("_envelope_stale") is True or (data.get("_envelope_stale") is None and data.get("stale") is True):
        raise OperatingMetricError("The source marks this payload stale; refresh it before ingestion.")
    metrics = data.get("metrics")
    if not isinstance(metrics, list):
        raise OperatingMetricError("Payload data.metrics must be a list.")
    accepted, rejected = [], []
    cached_at = data.get("_envelope_cached_at") or data.get("cached_at")
    for item in metrics:
        reason = None
        if not isinstance(item, Mapping):
            rejected.append({"Symbol": ticker, "Reason": "Metric row is not an object", "Raw": str(item)})
            continue
        key = str(item.get("metric_key", "")).strip().lower()
        if key not in SUPPORTED_METRICS:
            reason = "Unsupported metric key"
        canonical = item.get("canonical")
        value = canonical.get("value") if isinstance(canonical, Mapping) else item.get("value")
        unit = canonical.get("unit") if isinstance(canonical, Mapping) else item.get("unit")
        unit_status = str(item.get("unit_status", "unknown"))
        try:
            value = float(value)
        except (TypeError, ValueError):
            value = math.nan
        if reason is None and (not math.isfinite(value)):
            reason = "Metric value is missing or non-finite"
        if reason is None and unit not in {"pct", "INR", "INR crore", "INR lakh", "INR million", "INR billion", "number"}:
            reason = f"Unsupported or ambiguous canonical unit: {unit}"
        if reason is None and unit_status != "known":
            reason = "Canonical unit is not confirmed"
        period = pd.to_datetime(item.get("as_of_date"), errors="coerce")
        if reason is None and pd.isna(period):
            reason = "Reporting/as-of date is missing"
        source_url = item.get("source_attachment_url") or item.get("source_url")
        news_id = item.get("source_news_id")
        source_ref = source_url or (f"DalalOS filing record: {news_id}" if news_id else None)
        if reason is None and not source_ref:
            reason = "No filing URL or source filing identifier"
        quote = str(item.get("source_quote") or "").strip()
        if reason is None and not quote:
            reason = "No source quote/evidence text"
        quote_dates = _dates_in_quote(quote)
        date_check = "not_checkable_no_full_date_in_quote"
        if quote_dates:
            date_check = "matched" if period.strftime("%Y-%m-%d") in {d.strftime("%Y-%m-%d") for d in quote_dates} else "mismatch"
            if reason is None and date_check == "mismatch":
                rendered = ", ".join(sorted(d.strftime("%Y-%m-%d") for d in quote_dates))
                reason = f"Observation date {period:%Y-%m-%d} conflicts with full date(s) in source quote: {rendered}"
        confidence = item.get("confidence")
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 0.0
        if reason is None and (not math.isfinite(confidence) or confidence < min_confidence):
            reason = f"Evidence confidence below threshold ({min_confidence:.2f})"
        dimensions = item.get("dimensions") if isinstance(item.get("dimensions"), Mapping) else {}
        row = {
            "Symbol": ticker,
            "Sector group": group,
            "Metric": key,
            "Value": value,
            "Unit": unit,
            "Period end": period,
            "Frequency": dimensions.get("frequency", "unspecified"),
            "Scope": item.get("scope") or dimensions.get("scope") or "unspecified",
            "Basis": dimensions.get("basis", "unspecified"),
            "Book": dimensions.get("book", "unspecified"),
            "Loan base": dimensions.get("loan_base", "unspecified"),
            "Asset base": dimensions.get("asset_base", "unspecified"),
            "Source reference": source_ref,
            "Source news ID": news_id,
            "Source page": item.get("source_page"),
            "Source quote": quote,
            "Confidence": confidence,
            "Unit status": unit_status,
            "Disclosed at": item.get("disclosed_at"),
            "Cached at": cached_at,
            "Stale": bool(data.get("_envelope_stale") if data.get("_envelope_stale") is not None else data.get("stale", False)),
            "Comparability note": item.get("comparability_note", ""),
            "Date check": date_check,
            "Metric ID": item.get("metric_id", ""),
        }
        if reason:
            rejected.append({"Symbol": ticker, "Metric": key, "Reason": reason, "Raw": json.dumps(dict(item), default=str)})
        else:
            accepted.append(row)
    return (
        pd.DataFrame(accepted, columns=OUTPUT_COLUMNS),
        pd.DataFrame(rejected, columns=["Symbol", "Metric", "Reason", "Raw"]),
    )


def latest_observations(
    observations: pd.DataFrame,
    metric_keys: list[str] | None = None,
) -> pd.DataFrame:
    """Latest observation per symbol/metric/comparability dimensions."""
    if not isinstance(observations, pd.DataFrame):
        raise TypeError("observations must be a DataFrame.")
    if observations.empty:
        return observations.copy()
    data = observations.copy()
    if metric_keys:
        data = data.loc[data["Metric"].isin(metric_keys)].copy()
    keys = ["Symbol", "Metric", "Scope", "Frequency", "Basis", "Book", "Loan base", "Asset base"]
    return (
        data.sort_values("Period end")
        .groupby(keys, dropna=False, as_index=False)
        .tail(1)
        .sort_values(["Sector group", "Symbol", "Metric"])
        .reset_index(drop=True)
    )


def filter_operating_metrics(
    observations: pd.DataFrame,
    thresholds: Mapping[str, tuple[str, float]],
) -> pd.DataFrame:
    """Keep companies passing all specified latest-observation thresholds.

    Threshold operators are 'min' or 'max'. Each metric is evaluated only
    against observations with matching scope/frequency/basis dimensions; the
    output retains those dimensions rather than pretending they are identical.
    """
    if not isinstance(observations, pd.DataFrame):
        raise TypeError("observations must be a DataFrame.")
    if observations.empty:
        return observations.copy()
    latest = latest_observations(observations)
    keep_symbols = set(latest["Symbol"].unique())
    for metric, (operator, threshold) in thresholds.items():
        if metric not in SUPPORTED_METRICS:
            raise ValueError(f"Unsupported metric: {metric}")
        if operator not in {"min", "max"} or not math.isfinite(float(threshold)):
            raise ValueError(f"Invalid threshold for {metric}")
        subset = latest.loc[latest["Metric"] == metric]
        values = pd.to_numeric(subset["Value"], errors="coerce")
        mask = values.ge(float(threshold)) if operator == "min" else values.le(float(threshold))
        keep_symbols &= set(subset.loc[mask.fillna(False), "Symbol"])
    return latest.loc[latest["Symbol"].isin(keep_symbols)].reset_index(drop=True)
