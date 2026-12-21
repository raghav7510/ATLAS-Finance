import numpy as np
import pandas as pd
import pytest

from atlas.corporate_action_accounting import CorporateActionAccountingError

from atlas.ledger import (
    LedgerError,
    normalise_ledger,
    portfolio_valuation,
    process_ledger,
    xirr,
)


def ledger(rows):
    return pd.DataFrame(rows, columns=[
        "date", "action", "symbol", "quantity", "price", "fees", "taxes", "amount"
    ])


def test_fifo_realised_pnl_and_open_position_cost_basis():
    frame = ledger([
        ["2026-01-01", "DEPOSIT", "", np.nan, np.nan, 0, 0, 10000],
        ["2026-01-02", "BUY", "INFY", 10, 100, 10, 0, np.nan],
        ["2026-01-03", "BUY", "INFY", 5, 120, 0, 0, np.nan],
        ["2026-01-04", "SELL", "INFY", 12, 130, 5, 0, np.nan],
    ])
    result = process_ledger(frame)
    # FIFO cost released: 10*101 + 2*120 = 1,250; net proceeds = 1,555.
    assert result.realised_pnl == pytest.approx(305)
    assert result.positions.iloc[0]["quantity"] == pytest.approx(3)
    assert result.positions.iloc[0]["cost_basis"] == pytest.approx(360)
    assert result.positions.iloc[0]["average_cost"] == pytest.approx(120)
    assert result.cash_balance == pytest.approx(10000 - 1010 - 600 + 1555)


def test_ledger_exposes_temporary_cash_shortfall_even_if_later_funded():
    frame = ledger([
        ["2026-01-01", "BUY", "INFY", 2, 100, 0, 0, np.nan],
        ["2026-01-02", "DEPOSIT", "", np.nan, np.nan, 0, 0, 500],
    ])
    result = process_ledger(frame)
    assert result.cash_balance == pytest.approx(300)
    assert result.minimum_cash_balance == pytest.approx(-200)
    assert result.minimum_cash_date == pd.Timestamp("2026-01-01")


def test_sell_cannot_exceed_available_quantity():
    frame = ledger([
        ["2026-01-01", "BUY", "TCS", 2, 100, 0, 0, np.nan],
        ["2026-01-02", "SELL", "TCS", 3, 110, 0, 0, np.nan],
    ])
    with pytest.raises(LedgerError, match="exceeds available"):
        process_ledger(frame)


def test_normalise_rejects_invalid_action_and_negative_fees():
    frame = ledger([["2026-01-01", "TRANSFER", "INFY", 1, 100, 0, 0, np.nan]])
    with pytest.raises(LedgerError, match="Action must"):
        normalise_ledger(frame)
    frame.loc[0, "action"] = "BUY"
    frame.loc[0, "fees"] = -1
    with pytest.raises(LedgerError, match="non-negative"):
        normalise_ledger(frame)


def test_dividend_and_external_flows_are_separated():
    frame = ledger([
        ["2026-01-01", "DEPOSIT", "", np.nan, np.nan, 0, 0, 1000],
        ["2026-01-02", "BUY", "INFY", 2, 100, 0, 0, np.nan],
        ["2026-02-01", "DIVIDEND", "INFY", np.nan, np.nan, 0, 0, 20],
        ["2026-03-01", "WITHDRAWAL", "", np.nan, np.nan, 0, 0, 100],
    ])
    result = process_ledger(frame)
    assert result.dividend_income == pytest.approx(20)
    assert result.cash_balance == pytest.approx(720)
    assert result.external_flows["investor_flow"].tolist() == pytest.approx([-1000, 100])


def test_valuation_does_not_fabricate_missing_prices():
    frame = ledger([
        ["2026-01-01", "DEPOSIT", "", np.nan, np.nan, 0, 0, 1000],
        ["2026-01-02", "BUY", "INFY", 2, 100, 0, 0, np.nan],
        ["2026-01-03", "BUY", "TCS", 1, 200, 0, 0, np.nan],
    ])
    result = process_ledger(frame)
    marked = portfolio_valuation(result, {"INFY": 120})
    assert marked["price_coverage_pct"] == pytest.approx(50)
    assert np.isnan(marked["market_value"])
    assert np.isnan(marked["unrealised_pnl"])


def test_cash_only_ledger_has_a_valid_terminal_valuation():
    frame = ledger([
        ["2026-01-01", "DEPOSIT", "", np.nan, np.nan, 0, 0, 1000],
        ["2026-02-01", "WITHDRAWAL", "", np.nan, np.nan, 0, 0, 200],
    ])
    result = process_ledger(frame)
    marked = portfolio_valuation(result, {})
    assert result.positions.empty
    assert marked["market_value"] == pytest.approx(800)
    assert marked["price_coverage_pct"] == pytest.approx(100)


def test_xirr_known_one_year_return():
    flows = pd.DataFrame({
        "date": pd.to_datetime(["2025-01-01"]),
        "investor_flow": [-1000.0],
    })
    # 2025-01-01 to 2026-01-01 is exactly 365 days: 1,000 to 1,100 = 10%.
    assert xirr(flows, 1100, "2026-01-01") == pytest.approx(10.0, abs=0.01)


def test_xirr_rejects_flows_without_both_signs():
    flows = pd.DataFrame({
        "date": pd.to_datetime(["2025-01-01"]),
        "investor_flow": [-1000.0],
    })
    with pytest.raises(LedgerError, match="at least one investment outflow"):
        xirr(flows, 0, "2026-01-01")


def test_xirr_accepts_timezone_aware_valuation_dates():
    flows = pd.DataFrame({
        "date": pd.to_datetime(["2025-01-01"], utc=True),
        "investor_flow": [-1000.0],
    })
    result = xirr(flows, 1100, pd.Timestamp("2026-01-01", tz="Asia/Kolkata"))
    assert result == pytest.approx(10.0, abs=0.01)

def test_ledger_preserves_open_lot_dates_and_isin_identity_for_corporate_actions():
    frame = ledger([
        ["2026-01-01", "DEPOSIT", "", np.nan, np.nan, 0, 0, 10000],
        ["2026-01-02", "BUY", "INFY", 10, 100, 10, 0, np.nan],
        ["2026-01-03", "BUY", "INFY", 5, 120, 0, 0, np.nan],
        ["2026-01-04", "SELL", "INFY", 12, 130, 5, 0, np.nan],
    ])
    result = process_ledger(frame, symbol_to_isin={"INFY": "INE009A01021"})
    assert len(result.open_lots) == 1
    lot = result.open_lots.iloc[0]
    assert lot["isin"] == "INE009A01021"
    assert lot["symbol"] == "INFY"
    assert lot["acquired_at"] == pd.Timestamp("2026-01-03")
    assert lot["quantity"] == pytest.approx(3)
    assert lot["cost_basis"] == pytest.approx(360)

def test_verified_split_is_applied_before_post_ex_date_fifo_sale():
    frame = ledger([
        ["2026-01-01", "DEPOSIT", "", np.nan, np.nan, 0, 0, 20000],
        ["2026-01-02", "BUY", "INFY", 100, 100, 0, 0, np.nan],
        ["2026-01-04", "SELL", "INFY", 150, 60, 0, 0, np.nan],
    ])
    actions = pd.DataFrame([
        {
            "event_id": "dividend-1", "isin": "INE009A01021",
            "ex_date": "2026-01-03", "event_type": "dividend",
            "value": 5.0, "value_unit": "INR_PER_SHARE",
            "verification_status": "verified", "source_authority": "NSE",
        },
        {
            "event_id": "split-1", "isin": "INE009A01021",
            "ex_date": "2026-01-03", "event_type": "stock_split",
            "value": 2.0, "value_unit": "NEW_SHARES_PER_OLD_SHARE",
            "verification_status": "verified", "source_authority": "NSE",
        },
    ])
    result = process_ledger(
        frame,
        symbol_to_isin={"INFY": "INE009A01021"},
        corporate_actions=actions,
        as_of="2026-01-10",
    )
    # 100 shares become 200 before the sale; FIFO releases half the cost basis.
    assert result.realised_pnl == pytest.approx(1500)
    assert result.positions.iloc[0]["quantity"] == pytest.approx(50)
    assert result.positions.iloc[0]["cost_basis"] == pytest.approx(2500)
    assert result.positions.iloc[0]["average_cost"] == pytest.approx(50)
    assert result.open_lots.iloc[0]["quantity"] == pytest.approx(50)
    assert result.dividend_entitlements.iloc[0]["cash_entitlement"] == pytest.approx(500)
    # Dividend estimates are not posted to cash; broker reconciliation prevents double counting.
    assert result.dividend_income == pytest.approx(0)
    assert result.cash_balance == pytest.approx(19000)
    assert result.applied_corporate_action_ids == ["dividend-1", "split-1"]


def test_unverified_corporate_action_cannot_change_fifo_sell_capacity():
    frame = ledger([
        ["2026-01-01", "BUY", "INFY", 100, 100, 0, 0, np.nan],
        ["2026-01-04", "SELL", "INFY", 150, 60, 0, 0, np.nan],
    ])
    actions = pd.DataFrame([{
        "event_id": "split-1", "isin": "INE009A01021",
        "ex_date": "2026-01-03", "event_type": "stock_split",
        "value": 2.0, "value_unit": "NEW_SHARES_PER_OLD_SHARE",
        "verification_status": "pending", "source_authority": "NSE",
    }])
    with pytest.raises(CorporateActionAccountingError, match="verified"):
        process_ledger(
            frame,
            symbol_to_isin={"INFY": "INE009A01021"},
            corporate_actions=actions,
            as_of="2026-01-10",
        )
