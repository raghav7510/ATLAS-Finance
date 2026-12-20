"""Normalisation and conservative fundamental metrics for company research.

Input statements retain provider provenance. Ratios are only calculated when
their required line items are present; missing values remain NaN.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd


class FundamentalsError(ValueError):
    """Raised when financial statement data cannot be safely interpreted."""


@dataclass(frozen=True)
class FinancialStatements:
    symbol: str
    income: pd.DataFrame
    balance: pd.DataFrame
    cashflow: pd.DataFrame
    provider: str
    retrieved_at: str
    data_status: str = "third_party_unverified"


ALIASES = {
    "revenue": ("total revenue", "operating revenue", "revenue"),
    "cost_of_revenue": ("cost of revenue", "cost of goods sold"),
    "gross_profit": ("gross profit",),
    "operating_income": ("operating income", "ebit"),
    "ebitda": ("ebitda", "normalized ebitda"),
    "depreciation": ("depreciation and amortization", "depreciation amortization"),
    "net_income": ("net income", "net income common stockholders", "net income from continuing operations"),
    "eps": ("basic eps", "diluted eps", "basic earnings per share"),
    "interest_expense": ("interest expense", "interest expense non operating"),
    "tax_expense": ("tax provision", "income tax expense"),
    "total_assets": ("total assets",),
    "total_equity": ("stockholders equity", "total equity gross minority interest", "common stock equity"),
    "total_debt": ("total debt",),
    "long_term_debt": ("long term debt and capital lease obligation", "long term debt"),
    "current_debt": ("current debt", "current debt and capital lease obligation"),
    "cash": ("cash cash equivalents and short term investments", "cash and cash equivalents", "cash"),
    "operating_cashflow": ("operating cash flow", "cash flow from continuing operating activities"),
    "capital_expenditure": ("capital expenditure", "capital expenditures"),
    "free_cashflow": ("free cash flow",),
}


def _key(value: object) -> str:
    return " ".join(str(value).strip().lower().replace("_", " ").split())


def normalise_statement(frame: pd.DataFrame | None, statement_name: str) -> pd.DataFrame:
    """Convert provider statement (line items x period columns) to period rows."""
    if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
        return pd.DataFrame()
    data = frame.copy()
    if isinstance(data.columns, pd.MultiIndex):
        raise FundamentalsError(f"{statement_name} statement has unexpected multi-level columns.")
    dates = pd.to_datetime(data.columns, errors="coerce")
    if dates.isna().any():
        raise FundamentalsError(f"{statement_name} statement contains an unrecognised reporting period.")
    if dates.has_duplicates:
        raise FundamentalsError(f"{statement_name} statement contains duplicate reporting periods.")
    data.columns = dates
    data.index = [_key(v) for v in data.index]
    data = data.apply(pd.to_numeric, errors="coerce").T.sort_index()
    data.index.name = "period_end"
    return data


def _find(statement: pd.DataFrame, metric: str) -> pd.Series:
    if statement.empty:
        return pd.Series(dtype=float)
    aliases = {_key(v) for v in ALIASES[metric]}
    matches = [column for column in statement.columns if _key(column) in aliases]
    if not matches:
        return pd.Series(np.nan, index=statement.index, dtype=float)
    # Prefer the first documented alias order rather than summing duplicates.
    selected = next((name for alias in ALIASES[metric] for name in statement.columns if _key(name) == _key(alias)), matches[0])
    return pd.to_numeric(statement[selected], errors="coerce")


def calculate_fundamental_metrics(statements: FinancialStatements) -> pd.DataFrame:
    """Build annual/quarterly metrics from reported values; no imputation."""
    income, balance, cashflow = statements.income, statements.balance, statements.cashflow
    if income.empty:
        raise FundamentalsError("Income statement is unavailable.")
    result = pd.DataFrame(index=income.index.sort_values())
    for metric in ("revenue", "gross_profit", "operating_income", "ebitda", "net_income", "eps"):
        result[metric] = _find(income, metric).reindex(result.index)
    depreciation = _find(income, "depreciation")
    if result["ebitda"].isna().all() and result["operating_income"].notna().any():
        result["ebitda"] = result["operating_income"] + depreciation.reindex(result.index)

    for metric in ("total_assets", "total_equity", "total_debt", "current_debt", "long_term_debt", "cash"):
        result[metric] = _find(balance, metric).reindex(result.index)
    result["operating_cashflow"] = _find(cashflow, "operating_cashflow").reindex(result.index)
    capex = _find(cashflow, "capital_expenditure").reindex(result.index)
    result["capital_expenditure"] = capex.abs()
    reported_fcf = _find(cashflow, "free_cashflow").reindex(result.index)
    result["free_cashflow"] = reported_fcf.where(reported_fcf.notna(), result["operating_cashflow"] - result["capital_expenditure"])

    def comparable_growth(series: pd.Series) -> pd.Series:
        prior = series.shift(1)
        growth = series.pct_change(fill_method=None) * 100
        # A percentage growth rate is not economically interpretable from a
        # zero or negative base (e.g. loss-to-profit turnaround).
        return growth.where(prior > 0)

    result["revenue_growth_pct"] = comparable_growth(result["revenue"])
    result["net_income_growth_pct"] = comparable_growth(result["net_income"])
    result["eps_growth_pct"] = comparable_growth(result["eps"])
    result["gross_margin_pct"] = result["gross_profit"] / result["revenue"].replace(0, np.nan) * 100
    result["ebitda_margin_pct"] = result["ebitda"] / result["revenue"].replace(0, np.nan) * 100
    result["net_margin_pct"] = result["net_income"] / result["revenue"].replace(0, np.nan) * 100
    # If total debt is not explicitly reported, combine current and long-term
    # debt only when both components are available; never substitute long-term
    # debt alone and label it total debt.
    component_debt = result["current_debt"] + result["long_term_debt"]
    result["total_debt"] = result["total_debt"].where(
        result["total_debt"].notna(), component_debt
    )
    result["debt_to_equity"] = result["total_debt"] / result["total_equity"].where(result["total_equity"] > 0)
    positive_earnings = result["net_income"].where(result["net_income"] > 0)
    result["cash_conversion"] = result["operating_cashflow"] / positive_earnings
    result["fcf_to_net_income"] = result["free_cashflow"] / positive_earnings
    result["roa_pct"] = result["net_income"] / result["total_assets"].replace(0, np.nan) * 100
    result["roe_pct"] = result["net_income"] / result["total_equity"].replace(0, np.nan) * 100
    result["net_debt"] = result["total_debt"] - result["cash"]
    result["interest_coverage"] = result["operating_income"] / _find(income, "interest_expense").reindex(result.index).abs().replace(0, np.nan)
    result.attrs.update({
        "symbol": statements.symbol,
        "provider": statements.provider,
        "retrieved_at": statements.retrieved_at,
        "data_status": statements.data_status,
        "methodology": "Ratios use reported statement line items; missing inputs remain unavailable. ROE/ROA use period-end balances, not average balances.",
    })
    return result


def make_statements(symbol: str, income: pd.DataFrame, balance: pd.DataFrame,
                    cashflow: pd.DataFrame, provider: str = "unknown") -> FinancialStatements:
    ticker = str(symbol).strip().upper()
    if not ticker:
        raise FundamentalsError("A company symbol is required.")
    return FinancialStatements(
        symbol=ticker,
        income=normalise_statement(income, "income"),
        balance=normalise_statement(balance, "balance"),
        cashflow=normalise_statement(cashflow, "cash flow"),
        provider=provider,
        retrieved_at=datetime.now(timezone.utc).isoformat(),
    )


class YahooFundamentalsProvider:
    """Third-party statement adapter. Not an exchange filing or audited feed."""

    name = "yfinance"
    status = "third_party_unverified"

    def get_statements(self, symbol: str, frequency: str = "annual") -> FinancialStatements:
        import yfinance as yf

        ticker_symbol = str(symbol).strip().upper()
        if not ticker_symbol:
            raise FundamentalsError("A company symbol is required.")
        if frequency not in {"annual", "quarterly"}:
            raise ValueError("frequency must be 'annual' or 'quarterly'.")
        try:
            ticker = yf.Ticker(ticker_symbol)
            prefix = "" if frequency == "annual" else "quarterly_"
            income = getattr(ticker, prefix + "financials")
            balance = getattr(ticker, prefix + "balance_sheet")
            cashflow = getattr(ticker, prefix + "cashflow")
        except Exception as exc:
            raise FundamentalsError(
                f"Third-party financial statements could not be retrieved for {ticker_symbol}: {exc}"
            ) from exc
        if not isinstance(income, pd.DataFrame) or income.empty:
            raise FundamentalsError(
                f"No {frequency} income statement was returned for {ticker_symbol}."
            )
        return make_statements(
            ticker_symbol, income, balance, cashflow, provider=self.name
        )
