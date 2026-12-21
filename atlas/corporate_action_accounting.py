"""Deterministic, lot-level accounting adjustments for verified corporate actions.

Only verified exchange/issuer events with exact ISIN identity and explicit
economic units are accepted. Source transactions are never mutated.
"""
from __future__ import annotations

import math
import pandas as pd

LOT_COLUMNS = {"lot_id", "isin", "symbol", "acquired_at", "quantity", "cost_basis"}
EVENT_COLUMNS = {
    "event_id", "isin", "ex_date", "event_type", "value", "value_unit",
    "verification_status", "source_authority",
}
AUTHORITIES = {"NSE", "BSE", "ISSUER"}
SUPPORTED = {"dividend", "stock_split", "bonus_issue", "share_consolidation"}


class CorporateActionAccountingError(ValueError):
    """Raised when a corporate action cannot be safely applied to portfolio lots."""


def apply_verified_corporate_actions(
    lots: pd.DataFrame,
    events: pd.DataFrame,
    *,
    as_of: str | pd.Timestamp | None = None,
) -> dict[str, pd.DataFrame | list[str]]:
    """Adjust open lots and calculate dividend entitlements for verified events.

    Split/consolidation value is new shares per old share. Bonus value is bonus
    shares per existing share, so the quantity multiplier is 1 + value.
    Total cost basis is conserved. Dividend entitlement is calculated on the
    shares held immediately before ex-date share-count adjustments.
    """
    if not isinstance(lots, pd.DataFrame) or not LOT_COLUMNS.issubset(lots.columns):
        raise CorporateActionAccountingError("Lots require: " + ", ".join(sorted(LOT_COLUMNS)) + ".")
    if not isinstance(events, pd.DataFrame) or not EVENT_COLUMNS.issubset(events.columns):
        raise CorporateActionAccountingError("Events require: " + ", ".join(sorted(EVENT_COLUMNS)) + ".")
    result = lots.copy()
    result["isin"] = result["isin"].astype("string").str.strip().str.upper()
    result["symbol"] = result["symbol"].astype("string").str.strip().str.upper()
    result["acquired_at"] = pd.to_datetime(result["acquired_at"], errors="coerce").dt.date
    result["quantity"] = pd.to_numeric(result["quantity"], errors="coerce")
    result["cost_basis"] = pd.to_numeric(result["cost_basis"], errors="coerce")
    if result[["isin", "symbol", "acquired_at", "quantity", "cost_basis"]].isna().any().any():
        raise CorporateActionAccountingError("Lots contain missing identity, date, quantity or cost basis.")
    if not result["isin"].str.fullmatch(r"IN[A-Z0-9]{10}", na=False).all():
        raise CorporateActionAccountingError("Lots require a valid exact ISIN.")
    if (~result["quantity"].map(math.isfinite)).any() or (~result["cost_basis"].map(math.isfinite)).any():
        raise CorporateActionAccountingError("Lot quantities and cost basis must be finite.")
    if (result["quantity"] <= 0).any() or (result["cost_basis"] < 0).any():
        raise CorporateActionAccountingError("Lot quantity must be positive and cost basis non-negative.")
    if result["lot_id"].astype(str).duplicated().any():
        raise CorporateActionAccountingError("lot_id values must be unique.")

    cutoff = pd.Timestamp(as_of).date() if as_of is not None else pd.Timestamp.now(tz="Asia/Kolkata").date()
    source = events.copy()
    source["isin"] = source["isin"].astype("string").str.strip().str.upper()
    source["ex_date"] = pd.to_datetime(source["ex_date"], errors="coerce").dt.date
    source["event_type"] = source["event_type"].astype("string").str.strip().str.lower()
    source["value"] = pd.to_numeric(source["value"], errors="coerce")
    source["value_unit"] = source["value_unit"].astype("string").str.strip().str.upper()
    source["verification_status"] = source["verification_status"].astype("string").str.strip().str.lower()
    source["source_authority"] = source["source_authority"].astype("string").str.strip().str.upper()
    if source["event_id"].astype(str).duplicated().any():
        raise CorporateActionAccountingError("Duplicate event_id values would double-apply an action.")
    required = ["event_id", "isin", "ex_date", "event_type", "value", "value_unit", "verification_status", "source_authority"]
    if source[required].isna().any().any():
        raise CorporateActionAccountingError("Corporate-action event contains missing identity or economic terms.")
    if not source["verification_status"].eq("verified").all():
        raise CorporateActionAccountingError("Only independently verified corporate actions may adjust lots.")
    if not source["source_authority"].isin(AUTHORITIES).all():
        raise CorporateActionAccountingError("Corporate-action source authority must be NSE, BSE or ISSUER.")
    if not source["event_type"].isin(SUPPORTED).all():
        raise CorporateActionAccountingError("Unsupported corporate-action type.")
    if (~source["value"].map(math.isfinite)).any() or (source["value"] <= 0).any():
        raise CorporateActionAccountingError("Corporate-action values must be finite and positive.")
    if (source["ex_date"] > cutoff).any():
        raise CorporateActionAccountingError("Future ex-date actions cannot be applied.")

    expected_units = {
        "dividend": "INR_PER_SHARE",
        "stock_split": "NEW_SHARES_PER_OLD_SHARE",
        "share_consolidation": "NEW_SHARES_PER_OLD_SHARE",
        "bonus_issue": "BONUS_SHARES_PER_EXISTING_SHARE",
    }
    for row in source.itertuples(index=False):
        if str(row.value_unit) != expected_units[str(row.event_type)]:
            raise CorporateActionAccountingError(
                f"Unexpected value unit for {row.event_type}: {row.value_unit!r}."
            )

    for (isin, ex_date), same_day in source.groupby(["isin", "ex_date"]):
        kinds = set(same_day["event_type"].astype(str))
        if "dividend" in kinds and kinds.intersection({"stock_split", "bonus_issue", "share_consolidation"}):
            raise CorporateActionAccountingError(
                f"Dividend and share-count actions share an ex-date for {isin}; "
                "the entitlement share basis requires source-specific confirmation."
            )

    priority = {"dividend": 0, "stock_split": 1, "bonus_issue": 2, "share_consolidation": 3}
    source["_priority"] = source["event_type"].map(priority)
    source = source.sort_values(["ex_date", "_priority", "event_id"], kind="stable")
    dividend_rows = []
    applied = []
    for event in source.itertuples(index=False):
        eligible = result["isin"].eq(event.isin) & result["acquired_at"].lt(event.ex_date)
        if not eligible.any():
            continue
        if event.event_type == "dividend":
            entitled = float(result.loc[eligible, "quantity"].sum())
            dividend_rows.append({
                "event_id": str(event.event_id), "isin": str(event.isin),
                "symbol": str(result.loc[eligible, "symbol"].iloc[0]),
                "ex_date": event.ex_date, "quantity_entitled": entitled,
                "dividend_per_share": float(event.value),
                "cash_entitlement": entitled * float(event.value),
                "source_authority": str(event.source_authority),
            })
        else:
            multiplier = 1.0 + float(event.value) if event.event_type == "bonus_issue" else float(event.value)
            result.loc[eligible, "quantity"] = result.loc[eligible, "quantity"] * multiplier
        applied.append(str(event.event_id))

    result["average_cost"] = result["cost_basis"] / result["quantity"]
    dividends = pd.DataFrame(dividend_rows, columns=[
        "event_id", "isin", "symbol", "ex_date", "quantity_entitled",
        "dividend_per_share", "cash_entitlement", "source_authority",
    ])
    return {"lots": result, "dividend_entitlements": dividends, "applied_event_ids": applied}
