import numpy as np
import pandas as pd
import pytest

from atlas.fundamentals import (
    FundamentalsError,
    calculate_fundamental_metrics,
    make_statements,
    normalise_statement,
)


def statements():
    dates = pd.to_datetime(["2024-03-31", "2025-03-31", "2026-03-31"])
    income = pd.DataFrame({
        "2024-03-31": [1000, 200, 100, 10, 5],
        "2025-03-31": [1200, 270, 130, 13, 6],
        "2026-03-31": [1500, 360, 180, 18, 8],
    }, index=["Total Revenue", "Gross Profit", "Operating Income", "Net Income", "Basic EPS"])
    balance = pd.DataFrame({
        "2024-03-31": [2000, 1000, 400, 100],
        "2025-03-31": [2200, 1100, 420, 120],
        "2026-03-31": [2500, 1250, 450, 150],
    }, index=["Total Assets", "Stockholders Equity", "Total Debt", "Cash And Cash Equivalents"])
    cashflow = pd.DataFrame({
        "2024-03-31": [120, -40],
        "2025-03-31": [160, -50],
        "2026-03-31": [220, -60],
    }, index=["Operating Cash Flow", "Capital Expenditure"])
    return income, balance, cashflow


def test_normalise_statement_periods_and_line_items():
    income, _, _ = statements()
    result = normalise_statement(income, "income")
    assert result.index.is_monotonic_increasing
    assert "total revenue" in result.columns
    assert result.iloc[-1]["total revenue"] == 1500


def test_calculates_only_supported_fundamental_metrics():
    income, balance, cashflow = statements()
    data = make_statements("TEST.NS", income, balance, cashflow, provider="fixture")
    result = calculate_fundamental_metrics(data)
    latest = result.iloc[-1]
    assert latest["revenue_growth_pct"] == pytest.approx(25.0)
    # Net Income is 18; Basic EPS is 8 in the fixture.
    assert latest["net_margin_pct"] == pytest.approx(18 / 1500 * 100)
    assert latest["debt_to_equity"] == pytest.approx(450 / 1250)
    assert latest["free_cashflow"] == pytest.approx(160)
    assert latest["roe_pct"] == pytest.approx(18 / 1250 * 100)
    assert result.attrs["provider"] == "fixture"
    assert result.attrs["symbol"] == "TEST.NS"


def test_missing_line_items_remain_unavailable():
    income, balance, cashflow = statements()
    income = income.loc[["Total Revenue", "Net Income"]]
    data = make_statements("TEST", income, balance, cashflow)
    result = calculate_fundamental_metrics(data)
    assert result["ebitda_margin_pct"].isna().all()
    assert result["gross_margin_pct"].isna().all()
    assert result["revenue_growth_pct"].iloc[-1] == pytest.approx(25.0)


def test_rejects_unrecognised_reporting_periods():
    frame = pd.DataFrame({"FY2025": [100]}, index=["Total Revenue"])
    with pytest.raises(FundamentalsError, match="reporting period"):
        normalise_statement(frame, "income")


def test_requires_income_statement():
    data = make_statements("TEST", pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
    with pytest.raises(FundamentalsError, match="Income statement"):
        calculate_fundamental_metrics(data)


def test_zero_denominators_do_not_create_infinite_ratios():
    income, balance, cashflow = statements()
    balance.loc["Stockholders Equity"] = 0
    data = make_statements("TEST", income, balance, cashflow)
    result = calculate_fundamental_metrics(data)
    assert result["debt_to_equity"].isna().all()
    assert result["roe_pct"].isna().all()



def test_growth_and_cash_conversion_are_unavailable_for_non_positive_bases():
    income, balance, cashflow = statements()
    income.loc["Net Income", "2025-03-31"] = -5
    income.loc["Net Income", "2026-03-31"] = -10
    income.loc["Total Revenue", "2025-03-31"] = -100
    data = make_statements("TEST", income, balance, cashflow)
    result = calculate_fundamental_metrics(data)
    latest = result.iloc[-1]
    assert pd.isna(latest["revenue_growth_pct"])
    assert pd.isna(latest["net_income_growth_pct"])
    assert pd.isna(latest["cash_conversion"])
    assert pd.isna(latest["fcf_to_net_income"])


def test_total_debt_is_not_inferred_from_long_term_debt_alone():
    income, balance, cashflow = statements()
    balance = balance.drop(index=["Total Debt"])
    balance.loc["Long Term Debt"] = [300, 320, 350]
    data = make_statements("TEST", income, balance, cashflow)
    result = calculate_fundamental_metrics(data)
    assert result["total_debt"].isna().all()
    assert result["debt_to_equity"].isna().all()


def test_total_debt_can_be_built_from_both_debt_components():
    income, balance, cashflow = statements()
    balance = balance.drop(index=["Total Debt"])
    balance.loc["Current Debt"] = [100, 110, 120]
    balance.loc["Long Term Debt"] = [300, 320, 350]
    data = make_statements("TEST", income, balance, cashflow)
    result = calculate_fundamental_metrics(data)
    assert result.iloc[-1]["total_debt"] == pytest.approx(470)
    assert result.iloc[-1]["debt_to_equity"] == pytest.approx(470 / 1250)



def test_yahoo_provider_uses_quarterly_statement_properties(monkeypatch):
    import yfinance

    income, balance, cashflow_frame = statements()
    calls = []

    class FakeTicker:
        pass

    FakeTicker.financials = pd.DataFrame()
    FakeTicker.balance_sheet = pd.DataFrame()
    FakeTicker.cashflow = pd.DataFrame()
    FakeTicker.quarterly_financials = income
    FakeTicker.quarterly_balance_sheet = balance
    FakeTicker.quarterly_cashflow = cashflow_frame

    def fake_ticker(symbol):
        calls.append(symbol)
        return FakeTicker()

    monkeypatch.setattr(yfinance, "Ticker", fake_ticker)
    from atlas.fundamentals import YahooFundamentalsProvider

    result = YahooFundamentalsProvider().get_statements("TEST.NS", frequency="quarterly")
    assert calls == ["TEST.NS"]
    assert result.provider == "yfinance"
    assert result.data_status == "third_party_unverified"
    assert not result.income.empty
    assert not result.balance.empty
    assert not result.cashflow.empty


def test_yahoo_provider_rejects_missing_income_statement(monkeypatch):
    import yfinance

    class FakeTicker:
        financials = pd.DataFrame()
        balance_sheet = pd.DataFrame()
        cashflow = pd.DataFrame()

    monkeypatch.setattr(yfinance, "Ticker", lambda symbol: FakeTicker())
    from atlas.fundamentals import YahooFundamentalsProvider

    with pytest.raises(FundamentalsError, match="No annual income statement"):
        YahooFundamentalsProvider().get_statements("TEST.NS", frequency="annual")
