"""Transaction-ledger accounting primitives for ATLAS Portfolio Review.

Accounting convention:
- FIFO cost basis; buy fees/taxes capitalised into lot cost.
- Sell fees/taxes reduce net proceeds and realised P&L.
- Dividends increase ledger cash; deposits/withdrawals are external flows.
- XIRR uses investor-perspective external flows and terminal portfolio value.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Mapping

import numpy as np
import pandas as pd

from atlas.corporate_action_accounting import apply_verified_corporate_actions


LEDGER_COLUMNS = {
    "date", "action", "symbol", "quantity", "price", "fees", "taxes", "amount"
}
ACTIONS = {"BUY", "SELL", "DIVIDEND", "DEPOSIT", "WITHDRAWAL"}


class LedgerError(ValueError):
    """Raised when a transaction ledger is incomplete or inconsistent."""


@dataclass(frozen=True)
class LedgerResult:
    positions: pd.DataFrame
    transactions: pd.DataFrame
    realised_pnl: float
    dividend_income: float
    cash_balance: float
    minimum_cash_balance: float
    minimum_cash_date: pd.Timestamp | None
    external_flows: pd.DataFrame
    open_lots: pd.DataFrame
    dividend_entitlements: pd.DataFrame
    applied_corporate_action_ids: list[str]


def normalise_ledger(frame: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise LedgerError("Transaction ledger is empty.")
    missing = LEDGER_COLUMNS.difference(frame.columns)
    if missing:
        raise LedgerError("Ledger is missing columns: " + ", ".join(sorted(missing)) + ".")
    x = frame[list(sorted(LEDGER_COLUMNS))].copy()
    x["date"] = pd.to_datetime(x["date"], errors="coerce", utc=True).dt.tz_localize(None)
    if x["date"].isna().any():
        raise LedgerError("Ledger contains invalid transaction dates.")
    x["action"] = x["action"].astype("string").str.strip().str.upper()
    if x["action"].isna().any() or not x["action"].isin(ACTIONS).all():
        raise LedgerError("Action must be BUY, SELL, DIVIDEND, DEPOSIT or WITHDRAWAL.")
    x["symbol"] = x["symbol"].fillna("").astype("string").str.strip().str.upper()
    for col in ("quantity", "price", "fees", "taxes", "amount"):
        x[col] = pd.to_numeric(x[col], errors="coerce")
    for col in ("fees", "taxes"):
        x[col] = x[col].fillna(0.0)
        if not np.isfinite(x[col]).all() or x[col].lt(0).any():
            raise LedgerError(f"{col} must contain finite, non-negative values.")
    for col in ("quantity", "price", "amount"):
        values = x[col].dropna().to_numpy(dtype=float)
        if not np.isfinite(values).all():
            raise LedgerError(f"{col} must contain finite values.")
    traded = x["action"].isin(["BUY", "SELL"])
    if (x.loc[traded, "symbol"].eq("") | x.loc[traded, "quantity"].isna() |
            x.loc[traded, "price"].isna()).any():
        raise LedgerError("BUY/SELL rows require symbol, quantity and price.")
    if x.loc[traded, "quantity"].le(0).any() or x.loc[traded, "price"].le(0).any():
        raise LedgerError("BUY/SELL quantity and price must be positive.")
    if x.loc[traded, "amount"].notna().any():
        raise LedgerError("BUY/SELL amount is calculated from quantity and price; leave amount blank.")
    dividend = x["action"].eq("DIVIDEND")
    if (x.loc[dividend, "symbol"].eq("") | x.loc[dividend, "amount"].isna()).any():
        raise LedgerError("DIVIDEND rows require symbol and positive amount.")
    if x.loc[dividend, "amount"].le(0).any() or x.loc[dividend, "quantity"].notna().any() or x.loc[dividend, "price"].notna().any():
        raise LedgerError("DIVIDEND requires a positive amount and no quantity/price.")
    external = x["action"].isin(["DEPOSIT", "WITHDRAWAL"])
    if x.loc[external, "amount"].isna().any() or x.loc[external, "amount"].le(0).any():
        raise LedgerError("DEPOSIT/WITHDRAWAL rows require a positive amount.")
    if x.loc[external, ["quantity", "price"]].notna().any().any() or x.loc[external, "symbol"].ne("").any():
        raise LedgerError("DEPOSIT/WITHDRAWAL rows must not contain symbol, quantity or price.")
    if x.loc[~traded, ["fees", "taxes"]].ne(0).any().any():
        raise LedgerError("Fees and taxes are supported only on BUY/SELL transactions.")
    x = x.sort_values(["date"], kind="stable").reset_index(drop=True)
    return x


def process_ledger(
    frame: pd.DataFrame,
    *,
    symbol_to_isin: Mapping[str, str] | None = None,
    corporate_actions: pd.DataFrame | None = None,
    as_of: str | date | pd.Timestamp | None = None,
) -> LedgerResult:
    """Process chronologically using FIFO lots and return reconciled positions."""
    x = normalise_ledger(frame)
    lots: dict[str, list[list[float]]] = {}
    realised = 0.0
    dividends = 0.0
    cash = 0.0
    minimum_cash = 0.0
    minimum_cash_date = None
    external_rows = []
    details = []
    lot_sequence = 0
    identity_map = {
        str(symbol).strip().upper(): str(isin).strip().upper()
        for symbol, isin in (symbol_to_isin or {}).items()
        if str(symbol).strip() and str(isin).strip()
    }
    cutoff = pd.Timestamp(as_of).date() if as_of is not None else pd.Timestamp.now(tz="Asia/Kolkata").date()
    action_frame = (
        corporate_actions.copy()
        if isinstance(corporate_actions, pd.DataFrame)
        else pd.DataFrame()
    )
    dividend_entitlements = []
    applied_action_ids: list[str] = []
    if not action_frame.empty:
        empty_lots = pd.DataFrame(columns=[
            "lot_id", "isin", "symbol", "acquired_at", "quantity", "cost_basis"
        ])
        # Validate every event once before touching the transaction stream.
        apply_verified_corporate_actions(empty_lots, action_frame, as_of=cutoff)
        action_frame["ex_date"] = pd.to_datetime(action_frame["ex_date"], errors="coerce").dt.date
        priorities = {"dividend": 0, "stock_split": 1, "bonus_issue": 2, "share_consolidation": 3}
        action_frame["_priority"] = action_frame["event_type"].astype(str).str.lower().map(priorities)
        action_frame = action_frame.sort_values(["ex_date", "_priority", "event_id"], kind="stable")
    action_index = 0

    def apply_due_actions(through_date):
        nonlocal action_index
        while action_index < len(action_frame):
            event = action_frame.iloc[action_index]
            if event["ex_date"] > through_date:
                break
            lot_rows = []
            for lot_symbol, symbol_lots in lots.items():
                lot_isin = identity_map.get(lot_symbol)
                if not lot_isin:
                    continue
                for lot in symbol_lots:
                    if lot[0] > 1e-9:
                        lot_rows.append({
                            "lot_id": lot[3], "isin": lot_isin, "symbol": lot_symbol,
                            "acquired_at": lot[2], "quantity": lot[0], "cost_basis": lot[1],
                        })
            if lot_rows:
                adjusted = apply_verified_corporate_actions(
                    pd.DataFrame(lot_rows),
                    pd.DataFrame([event.drop(labels=["_priority"]).to_dict()]),
                    as_of=event["ex_date"],
                )
                adjusted_lots = adjusted["lots"].set_index("lot_id")
                for lot_symbol, symbol_lots in lots.items():
                    for lot in symbol_lots:
                        if lot[3] in adjusted_lots.index:
                            lot[0] = float(adjusted_lots.loc[lot[3], "quantity"])
                dividend_entitlements.extend(
                    adjusted["dividend_entitlements"].to_dict("records")
                )
                applied_action_ids.extend(adjusted["applied_event_ids"])
            action_index += 1

    for row in x.itertuples(index=False):
        apply_due_actions(pd.Timestamp(row.date).date())
        action = row.action
        symbol = row.symbol
        if action == "DEPOSIT":
            cash += float(row.amount)
            external_rows.append({"date": row.date, "investor_flow": -float(row.amount)})
        elif action == "WITHDRAWAL":
            cash -= float(row.amount)
            external_rows.append({"date": row.date, "investor_flow": float(row.amount)})
        elif action == "DIVIDEND":
            cash += float(row.amount)
            dividends += float(row.amount)
        elif action == "BUY":
            gross = float(row.quantity) * float(row.price)
            total_cost = gross + float(row.fees) + float(row.taxes)
            cash -= total_cost
            lot_sequence += 1
            lots.setdefault(symbol, []).append([
                float(row.quantity), total_cost, pd.Timestamp(row.date),
                f"{symbol}:{pd.Timestamp(row.date).date().isoformat()}:{lot_sequence}",
            ])
        elif action == "SELL":
            qty = float(row.quantity)
            net_proceeds = qty * float(row.price) - float(row.fees) - float(row.taxes)
            available = sum(lot[0] for lot in lots.get(symbol, []))
            if qty > available + 1e-9:
                raise LedgerError(
                    f"Sell quantity for {symbol} on {pd.Timestamp(row.date).date()} "
                    f"({qty:g}) exceeds available FIFO quantity ({available:g})."
                )
            remaining = qty
            cost_released = 0.0
            while remaining > 1e-9:
                lot = lots[symbol][0]
                take = min(remaining, lot[0])
                unit_cost = lot[1] / lot[0]
                released = take * unit_cost
                lot[0] -= take
                lot[1] -= released
                remaining -= take
                cost_released += released
                if lot[0] <= 1e-9:
                    lots[symbol].pop(0)
            realised += net_proceeds - cost_released
            cash += net_proceeds
            details.append({
                "date": row.date, "symbol": symbol, "quantity": qty,
                "net_proceeds": net_proceeds, "cost_released": cost_released,
                "realised_pnl": net_proceeds - cost_released,
            })

        if cash < minimum_cash:
            minimum_cash = cash
            minimum_cash_date = pd.Timestamp(row.date)

    apply_due_actions(cutoff)
    positions = []
    open_lots = []
    for symbol, symbol_lots in sorted(lots.items()):
        qty = sum(lot[0] for lot in symbol_lots)
        cost = sum(lot[1] for lot in symbol_lots)
        if qty > 1e-9:
            positions.append({"symbol": symbol, "quantity": qty, "cost_basis": cost,
                              "average_cost": cost / qty})
        for lot in symbol_lots:
            if lot[0] > 1e-9:
                open_lots.append({
                    "lot_id": lot[3],
                    "isin": identity_map.get(symbol),
                    "symbol": symbol,
                    "acquired_at": lot[2],
                    "quantity": lot[0],
                    "cost_basis": lot[1],
                })
    external_flows = pd.DataFrame(external_rows, columns=["date", "investor_flow"])
    if not external_flows.empty:
        external_flows = external_flows.groupby("date", as_index=False)["investor_flow"].sum()
    return LedgerResult(
        positions=pd.DataFrame(positions, columns=["symbol", "quantity", "cost_basis", "average_cost"]),
        transactions=pd.DataFrame(details, columns=["date", "symbol", "quantity", "net_proceeds", "cost_released", "realised_pnl"]),
        realised_pnl=float(realised),
        dividend_income=float(dividends),
        cash_balance=float(cash),
        minimum_cash_balance=float(minimum_cash),
        minimum_cash_date=minimum_cash_date,
        external_flows=external_flows,
        open_lots=pd.DataFrame(open_lots, columns=[
            "lot_id", "isin", "symbol", "acquired_at", "quantity", "cost_basis"
        ]),
        dividend_entitlements=pd.DataFrame(dividend_entitlements),
        applied_corporate_action_ids=list(dict.fromkeys(applied_action_ids)),
    )


def portfolio_valuation(result: LedgerResult, prices: Mapping[str, float]) -> dict:
    """Mark open FIFO positions to supplied prices; missing prices stay unavailable."""
    rows = result.positions.copy()
    if rows.empty:
        rows["market_value"] = pd.Series(dtype=float)
        rows["unrealised_pnl"] = pd.Series(dtype=float)
        return {
            "positions": rows,
            "market_value": result.cash_balance,
            "securities_market_value": 0.0,
            "cash_balance": result.cash_balance,
            "cost_basis": 0.0,
            "unrealised_pnl": 0.0,
            "price_coverage_pct": 100.0,
        }
    rows["last_price"] = rows["symbol"].map(prices)
    rows["market_value"] = rows["quantity"] * rows["last_price"]
    rows["unrealised_pnl"] = rows["market_value"] - rows["cost_basis"]
    total_cost = float(rows["cost_basis"].sum())
    covered_cost = float(rows.loc[rows["last_price"].notna(), "cost_basis"].sum())
    coverage = covered_cost / total_cost * 100 if total_cost > 0 else 100.0
    complete = rows["last_price"].notna().all()
    equity = float(rows["market_value"].sum() + result.cash_balance) if complete else np.nan
    return {
        "positions": rows,
        "market_value": equity,
        "securities_market_value": float(rows["market_value"].sum(min_count=len(rows))),
        "cash_balance": result.cash_balance,
        "cost_basis": total_cost,
        "unrealised_pnl": float(rows["unrealised_pnl"].sum()) if complete else np.nan,
        "price_coverage_pct": coverage,
    }


def xirr(cash_flows: pd.DataFrame, terminal_value: float, valuation_date: str | date | pd.Timestamp) -> float:
    """Annualised money-weighted return from dated external flows and terminal value."""
    if not isinstance(cash_flows, pd.DataFrame) or not {"date", "investor_flow"}.issubset(cash_flows.columns):
        raise LedgerError("Cash flows require date and investor_flow columns.")
    if not np.isfinite(float(terminal_value)) or terminal_value < 0:
        raise LedgerError("Terminal value must be finite and non-negative.")
    flows = cash_flows[["date", "investor_flow"]].copy()
    flows["date"] = pd.to_datetime(flows["date"], errors="coerce", utc=True).dt.tz_localize(None)
    flows["investor_flow"] = pd.to_numeric(flows["investor_flow"], errors="coerce")
    valuation = pd.to_datetime(valuation_date, utc=True).tz_localize(None)
    if flows["date"].isna().any() or flows["investor_flow"].isna().any() or not np.isfinite(flows["investor_flow"]).all():
        raise LedgerError("Cash flows contain invalid dates or amounts.")
    flows = flows.groupby("date", as_index=False)["investor_flow"].sum()
    flows = pd.concat([flows, pd.DataFrame([{"date": valuation, "investor_flow": float(terminal_value)}])], ignore_index=True)
    flows = flows.groupby("date", as_index=False)["investor_flow"].sum().sort_values("date")
    if flows["date"].max() > valuation:
        raise LedgerError("Valuation date cannot precede an external cash flow.")
    if not (flows["investor_flow"] < 0).any() or not (flows["investor_flow"] > 0).any():
        raise LedgerError("XIRR requires at least one investment outflow and one positive inflow/value.")
    origin = flows["date"].min()
    years = (flows["date"] - origin).dt.total_seconds().to_numpy() / (365.0 * 86400)
    amounts = flows["investor_flow"].to_numpy(dtype=float)

    def npv(rate: float) -> float:
        if rate <= -1:
            return np.inf
        return float(np.sum(amounts / np.power(1.0 + rate, years)))

    low, high = -0.9999, 1.0
    f_low, f_high = npv(low), npv(high)
    for _ in range(30):
        if np.isfinite(f_low) and np.isfinite(f_high) and f_low * f_high <= 0:
            break
        high = high * 2 + 1
        f_high = npv(high)
    else:
        raise LedgerError("XIRR could not be bracketed for these cash flows.")
    for _ in range(200):
        mid = (low + high) / 2
        f_mid = npv(mid)
        if abs(f_mid) < 1e-8 or (high - low) < 1e-10:
            return float(mid * 100)
        if f_low * f_mid <= 0:
            high, f_high = mid, f_mid
        else:
            low, f_low = mid, f_mid
    return float(((low + high) / 2) * 100)
