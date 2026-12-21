"""Strict identity resolution for NSE RSS observations against an official security master.

This resolver intentionally uses exact normalized issuer name + series matching.
It does not use fuzzy matching, ticker guesses, or a company-name-only join.
The security-master snapshot must be independently retrieved and validated.
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

import pandas as pd


ISIN_RE = re.compile(r"^IN[A-Z0-9]{10}$")


def _text(value: Any) -> str:
    """Convert a scalar to text without treating pandas NA as a boolean."""
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def _normalise_name(value: Any) -> str:
    """Normalize superficial punctuation/spacing, not semantic name variants."""
    value = _text(value).casefold()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def resolve_nse_rss_identity(
    observations: list[dict[str, Any]],
    security_master: pd.DataFrame,
) -> list[dict[str, Any]]:
    """Resolve RSS issuer identity only where exact name+series is unique.

    Required master columns: company_name, symbol, series, isin.
    Each returned row retains the original observation and adds identity fields.
    """
    required = {"company_name", "symbol", "series", "isin"}
    missing = required.difference(security_master.columns)
    if missing:
        raise ValueError(
            "Security master is missing required fields: "
            + ", ".join(sorted(missing))
        )

    indexed: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in security_master.to_dict("records"):
        name = _normalise_name(row.get("company_name"))
        series = _text(row.get("series")).upper()
        isin = _text(row.get("isin")).upper()
        symbol = _text(row.get("symbol")).upper()
        if not name or not series or not symbol or not ISIN_RE.fullmatch(isin):
            continue
        indexed[(name, series)].append(
            {"symbol": symbol, "series": series, "isin": isin}
        )

    results: list[dict[str, Any]] = []
    for observation in observations:
        result = dict(observation)
        source_name = _normalise_name(observation.get("company_name"))
        fields = observation.get("source_fields") or {}
        source_series = _text(fields.get("series")).upper()
        result.update(
            symbol=None,
            isin=None,
            identity_status="unresolved_missing_name_or_series",
            identity_match_method=None,
            identity_candidate_count=0,
        )
        if not source_name or not source_series:
            results.append(result)
            continue

        candidates = indexed.get((source_name, source_series), [])
        result["identity_candidate_count"] = len(candidates)
        if len(candidates) == 1:
            candidate = candidates[0]
            result.update(
                symbol=candidate["symbol"],
                isin=candidate["isin"],
                identity_status="resolved_exact_name_series",
                identity_match_method="exact_normalized_company_name_and_series",
            )
        elif len(candidates) > 1:
            result["identity_status"] = "ambiguous_multiple_master_rows"
        else:
            result["identity_status"] = "unresolved_no_exact_master_match"
        results.append(result)

    return results
