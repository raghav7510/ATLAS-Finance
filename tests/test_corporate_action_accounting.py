import pandas as pd
import pytest

from atlas.corporate_action_accounting import (
    CorporateActionAccountingError,
    apply_verified_corporate_actions,
)


def lot_frame():
    return pd.DataFrame([
        {
            "lot_id": "lot-1", "isin": "INE002A01018", "symbol": "RELIANCE",
            "acquired_at": "2025-01-01", "quantity": 100.0, "cost_basis": 25000.0,
        },
        {
            "lot_id": "lot-2", "isin": "INE002A01018", "symbol": "RELIANCE",
            "acquired_at": "2026-06-01", "quantity": 50.0, "cost_basis": 15000.0,
        },
        {
            "lot_id": "lot-3", "isin": "INE467B01029", "symbol": "TCS",
            "acquired_at": "2025-01-01", "quantity": 10.0, "cost_basis": 30000.0,
        },
    ])


def event(event_id, event_type, value, unit, ex_date="2026-12-20", isin="INE002A01018", status="verified"):
    return {
        "event_id": event_id, "isin": isin, "ex_date": ex_date,
        "event_type": event_type, "value": value, "value_unit": unit,
        "verification_status": status, "source_authority": "NSE",
    }


def test_verified_split_bonus_and_dividend_adjust_exact_isin_lots():
    events = pd.DataFrame([
        event("div-1", "dividend", 5.0, "INR_PER_SHARE", ex_date="2026-12-20"),
        event("split-1", "stock_split", 2.0, "NEW_SHARES_PER_OLD_SHARE", ex_date="2026-12-21"),
        event("bonus-1", "bonus_issue", 0.5, "BONUS_SHARES_PER_EXISTING_SHARE", ex_date="2026-12-22"),
    ])
    result = apply_verified_corporate_actions(
        lot_frame(), events, as_of="2026-12-22"
    )
    lots = result["lots"].set_index("lot_id")
    # Both Reliance lots were held before ex-date: 150 * 5 dividend.
    assert result["dividend_entitlements"].iloc[0]["cash_entitlement"] == pytest.approx(750)
    # Split x2 then 1:2 bonus (1 + 0.5) => 3x original quantity.
    assert lots.loc["lot-1", "quantity"] == pytest.approx(300)
    assert lots.loc["lot-2", "quantity"] == pytest.approx(150)
    assert lots.loc["lot-1", "cost_basis"] == pytest.approx(25000)
    assert lots.loc["lot-1", "average_cost"] == pytest.approx(25000 / 300)
    assert lots.loc["lot-3", "quantity"] == pytest.approx(10)
    assert set(result["applied_event_ids"]) == {"div-1", "split-1", "bonus-1"}


def test_lot_bought_on_ex_date_is_not_eligible():
    lots = lot_frame().iloc[[0]].copy()
    lots.loc[:, "acquired_at"] = "2026-12-20"
    events = pd.DataFrame([event("split-1", "stock_split", 2.0, "NEW_SHARES_PER_OLD_SHARE")])
    result = apply_verified_corporate_actions(lots, events, as_of="2026-12-22")
    assert result["lots"].iloc[0]["quantity"] == pytest.approx(100)
    assert result["applied_event_ids"] == []


@pytest.mark.parametrize("status", ["pending", "manual_review", "unverified"])
def test_unverified_events_never_adjust_portfolio(status):
    events = pd.DataFrame([
        event("split-1", "stock_split", 2.0, "NEW_SHARES_PER_OLD_SHARE", status=status)
    ])
    with pytest.raises(CorporateActionAccountingError, match="verified"):
        apply_verified_corporate_actions(lot_frame(), events, as_of="2026-12-22")


def test_future_actions_are_rejected():
    events = pd.DataFrame([
        event("div-future", "dividend", 5.0, "INR_PER_SHARE", ex_date="2027-01-01")
    ])
    with pytest.raises(CorporateActionAccountingError, match="Future ex-date"):
        apply_verified_corporate_actions(lot_frame(), events, as_of="2026-12-22")


def test_duplicate_event_ids_are_rejected_to_prevent_double_application():
    action = event("split-1", "stock_split", 2.0, "NEW_SHARES_PER_OLD_SHARE")
    events = pd.DataFrame([action, action])
    with pytest.raises(CorporateActionAccountingError, match="Duplicate event_id"):
        apply_verified_corporate_actions(lot_frame(), events, as_of="2026-12-22")


def test_wrong_economic_units_are_rejected():
    events = pd.DataFrame([
        event("bonus-1", "bonus_issue", 1.0, "NEW_SHARES_PER_OLD_SHARE")
    ])
    with pytest.raises(CorporateActionAccountingError, match="Unexpected value unit"):
        apply_verified_corporate_actions(lot_frame(), events, as_of="2026-12-22")

def test_invalid_lot_isin_and_nonfinite_values_are_rejected():
    lots = lot_frame()
    lots.loc[0, "isin"] = "INFY"
    with pytest.raises(CorporateActionAccountingError, match="valid exact ISIN"):
        apply_verified_corporate_actions(
            lots, pd.DataFrame([event("split-1", "stock_split", 2, "NEW_SHARES_PER_OLD_SHARE")]),
            as_of="2026-12-22",
        )
    lots = lot_frame()
    lots.loc[0, "quantity"] = float("inf")
    with pytest.raises(CorporateActionAccountingError, match="finite"):
        apply_verified_corporate_actions(
            lots, pd.DataFrame([event("split-1", "stock_split", 2, "NEW_SHARES_PER_OLD_SHARE")]),
            as_of="2026-12-22",
        )


def test_event_requires_identifier_and_value_unit():
    item = event("split-1", "stock_split", 2, "NEW_SHARES_PER_OLD_SHARE")
    item["event_id"] = None
    with pytest.raises(CorporateActionAccountingError, match="missing identity"):
        apply_verified_corporate_actions(lot_frame(), pd.DataFrame([item]), as_of="2026-12-22")

def test_same_ex_date_dividend_and_share_action_require_source_specific_basis():
    events = pd.DataFrame([
        event("div-1", "dividend", 5.0, "INR_PER_SHARE", ex_date="2026-12-20"),
        event("split-1", "stock_split", 2.0, "NEW_SHARES_PER_OLD_SHARE", ex_date="2026-12-20"),
    ])
    with pytest.raises(CorporateActionAccountingError, match="entitlement share basis"):
        apply_verified_corporate_actions(lot_frame(), events, as_of="2026-12-22")
