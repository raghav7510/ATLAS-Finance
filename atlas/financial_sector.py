"""Dedicated bank and NBFC financial metrics and screening.

Inputs are standardised, filing-sourced period observations. This module does
not infer regulatory ratios from generic Yahoo statement line items.
Amounts must use one consistent currency and scale within a row.
"""
from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np
import pandas as pd


class FinancialSectorError(ValueError):
    """Raised when sector-specific financial inputs are not interpretable."""


COMMON_INPUTS = ("Symbol", "source_reference", "statement_scope", "currency", "unit_scale", "period_type")
BANK_INPUTS = (
    *COMMON_INPUTS, "period_end", "net_interest_income", "average_interest_earning_assets",
    "net_income", "average_total_assets", "average_equity",
    "gross_npa", "gross_advances", "net_npa", "net_advances",
    "npa_provisions", "capital_adequacy_pct",
)
NBFC_INPUTS = (
    *COMMON_INPUTS, "period_end", "net_interest_income", "average_interest_earning_assets",
    "net_income", "average_total_assets", "average_equity",
    "gross_npa", "gross_advances", "net_npa", "net_advances",
    "npa_provisions", "loan_impairment_charge", "average_gross_advances",
    "capital_adequacy_pct",
)
BANK_OUTPUTS = (
    *COMMON_INPUTS, "period_end", "nim_pct", "roa_pct", "roe_pct", "gnpa_pct",
    "nnpa_pct", "provision_coverage_pct", "capital_adequacy_pct",
)
NBFC_OUTPUTS = (
    *COMMON_INPUTS, "period_end", "nim_pct", "roa_pct", "roe_pct", "gnpa_pct",
    "nnpa_pct", "provision_coverage_pct", "credit_cost_pct",
    "capital_adequacy_pct",
)


def _numeric(frame: pd.DataFrame, columns: tuple[str, ...]) -> pd.DataFrame:
    data = frame.copy()
    for column in columns:
        if column not in data.columns:
            data[column] = np.nan
        data[column] = pd.to_numeric(data[column], errors="coerce")
        finite = data[column].dropna()
        if not np.isfinite(finite).all():
            raise FinancialSectorError(f"{column} contains a non-finite value.")
    return data


def _ratio(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    valid = denominator.where(denominator > 0)
    return numerator / valid * 100


def _validate_input(frame: pd.DataFrame, required: tuple[str, ...]) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise FinancialSectorError("A non-empty filing-sourced DataFrame is required.")
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise FinancialSectorError(f"Required filing fields are missing: {', '.join(missing)}.")
    data = frame.copy()
    for column in ("Symbol", "source_reference", "statement_scope", "currency", "period_type"):
        data[column] = data[column].astype("string").str.strip()
        if data[column].isna().any() or data[column].eq("").any():
            raise FinancialSectorError(f"{column} must be populated for every row.")
    if not data["statement_scope"].str.lower().isin({"consolidated", "standalone"}).all():
        raise FinancialSectorError("statement_scope must be consolidated or standalone.")
    if not data["period_type"].str.lower().isin({"annual", "quarterly"}).all():
        raise FinancialSectorError("period_type must be annual or quarterly.")
    data["period_end"] = pd.to_datetime(data["period_end"], errors="coerce")
    if data["period_end"].isna().any():
        raise FinancialSectorError("period_end contains an invalid date.")
    data = _numeric(data, ("unit_scale",) + tuple(c for c in required if c not in COMMON_INPUTS and c != "period_end"))
    if data["unit_scale"].isna().any() or (data["unit_scale"] <= 0).any():
        raise FinancialSectorError("unit_scale must be a positive number.")
    if data.duplicated(["Symbol", "period_end"]).any():
        raise FinancialSectorError("Duplicate reporting periods for a symbol are not allowed.")
    for symbol, rows in data.groupby("Symbol", dropna=False):
        for field in ("statement_scope", "currency", "unit_scale", "period_type"):
            if rows[field].nunique(dropna=False) != 1:
                raise FinancialSectorError(f"{symbol} mixes {field} values across periods.")
    return data.sort_values(["Symbol", "period_end"]).reset_index(drop=True)


def _validate_nonnegative(data: pd.DataFrame, columns: tuple[str, ...]) -> None:
    for column in columns:
        values = data[column].dropna()
        if (values < 0).any():
            raise FinancialSectorError(f"{column} cannot be negative.")


def _base_metrics(data: pd.DataFrame) -> pd.DataFrame:
    out = data[list(COMMON_INPUTS) + ["period_end"]].copy()
    out["nim_pct"] = _ratio(
        data["net_interest_income"], data["average_interest_earning_assets"]
    )
    out["roa_pct"] = _ratio(data["net_income"], data["average_total_assets"])
    out["roe_pct"] = _ratio(data["net_income"], data["average_equity"])
    out["gnpa_pct"] = _ratio(data["gross_npa"], data["gross_advances"])
    out["nnpa_pct"] = _ratio(data["net_npa"], data["net_advances"])
    out["provision_coverage_pct"] = _ratio(data["npa_provisions"], data["gross_npa"])
    return out


def calculate_bank_metrics(frame: pd.DataFrame) -> pd.DataFrame:
    """Calculate bank NIM, returns, asset quality and capital adequacy.

    ROA/ROE use explicitly supplied average balances. Capital adequacy is
    accepted as a reported percentage and is not recalculated.
    """
    data = _validate_input(frame, BANK_INPUTS)
    _validate_nonnegative(data, tuple(c for c in BANK_INPUTS if c not in COMMON_INPUTS and c not in {"period_end", "net_interest_income"}))
    out = _base_metrics(data)
    out["capital_adequacy_pct"] = data["capital_adequacy_pct"]
    return out[list(BANK_OUTPUTS)]


def calculate_nbfc_metrics(frame: pd.DataFrame) -> pd.DataFrame:
    """Calculate lending-NBFC metrics; capital adequacy remains optional.

    Credit cost is the reported-period impairment charge divided by average
    gross advances. It is not annualised; compare only like reporting periods.
    """
    data = _validate_input(frame, NBFC_INPUTS)
    _validate_nonnegative(
        data,
        tuple(c for c in NBFC_INPUTS if c not in COMMON_INPUTS and c not in {"period_end", "net_interest_income"}),
    )
    out = _base_metrics(data)
    out["credit_cost_pct"] = _ratio(
        data["loan_impairment_charge"], data["average_gross_advances"]
    )
    out["capital_adequacy_pct"] = data["capital_adequacy_pct"]
    return out[list(NBFC_OUTPUTS)]


BANK_FILTERS = {
    "min_nim_pct": ("nim_pct", "min"),
    "min_roa_pct": ("roa_pct", "min"),
    "min_roe_pct": ("roe_pct", "min"),
    "max_gnpa_pct": ("gnpa_pct", "max"),
    "max_nnpa_pct": ("nnpa_pct", "max"),
    "min_provision_coverage_pct": ("provision_coverage_pct", "min"),
    "min_capital_adequacy_pct": ("capital_adequacy_pct", "min"),
}
NBFC_FILTERS = {
    **BANK_FILTERS,
    "max_credit_cost_pct": ("credit_cost_pct", "max"),
}


def _filter_latest(
    metrics: pd.DataFrame,
    thresholds: Mapping[str, float | None],
    supported: Mapping[str, tuple[str, str]],
) -> pd.DataFrame:
    if not isinstance(metrics, pd.DataFrame):
        raise TypeError("metrics must be a DataFrame.")
    if metrics.empty:
        return metrics.copy()
    unknown = set(thresholds) - set(supported)
    if unknown:
        raise ValueError(f"Unsupported screening thresholds: {sorted(unknown)}.")
    latest = metrics.sort_values("period_end").groupby(
        metrics.get("Symbol", pd.Series(["__single__"] * len(metrics), index=metrics.index)),
        dropna=False,
    ).tail(1).copy()
    keep = pd.Series(True, index=latest.index)
    for threshold_name, threshold in thresholds.items():
        if threshold is None:
            continue
        if not math.isfinite(float(threshold)):
            raise ValueError(f"{threshold_name} must be finite.")
        field, direction = supported[threshold_name]
        if field not in latest:
            raise ValueError(f"Required metric {field} is absent.")
        values = pd.to_numeric(latest[field], errors="coerce")
        condition = values.ge(float(threshold)) if direction == "min" else values.le(float(threshold))
        keep &= condition.fillna(False)
    return latest.loc[keep].reset_index(drop=True)


def filter_banks(metrics: pd.DataFrame, **thresholds) -> pd.DataFrame:
    """Apply bank-specific thresholds to the latest row per Symbol."""
    return _filter_latest(metrics, thresholds, BANK_FILTERS)


def filter_nbfcs(metrics: pd.DataFrame, **thresholds) -> pd.DataFrame:
    """Apply lending-NBFC-specific thresholds to the latest row per Symbol."""
    return _filter_latest(metrics, thresholds, NBFC_FILTERS)
