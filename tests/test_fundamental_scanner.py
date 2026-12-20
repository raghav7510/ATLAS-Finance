import numpy as np
import pandas as pd
import pytest

from atlas.fundamental_scanner import (
    MAX_COMPANIES_PER_RUN,
    filter_fundamental_results,
    run_fundamental_scan,
)
from atlas.fundamentals import make_statements


def sample_statements():
    income = pd.DataFrame({
        "2024-03-31": [1000, 100, 10],
        "2025-03-31": [1200, 150, 15],
    }, index=["Total Revenue", "Operating Income", "Net Income"])
    balance = pd.DataFrame({
        "2024-03-31": [1000, 500, 100],
        "2025-03-31": [1200, 600, 120],
    }, index=["Total Assets", "Stockholders Equity", "Total Debt"])
    cashflow = pd.DataFrame({
        "2024-03-31": [80, -20],
        "2025-03-31": [120, -25],
    }, index=["Operating Cash Flow", "Capital Expenditure"])
    return make_statements("TEST.NS", income, balance, cashflow, provider="fixture")


class FakeProvider:
    def __init__(self, failures=None):
        self.calls = []
        self.failures = failures or {}

    def get_statements(self, ticker, frequency="annual"):
        self.calls.append((ticker, frequency))
        if ticker in self.failures:
            raise RuntimeError(self.failures[ticker])
        return sample_statements()


def test_scan_evaluates_each_company_and_records_provider_provenance():
    provider = FakeProvider()
    results, diagnostics = run_fundamental_scan(
        {"AAA": "AAA.NS", "BBB": "BBB.NS"}, provider=provider
    )
    assert provider.calls == [("AAA.NS", "annual"), ("BBB.NS", "annual")]
    assert results["Symbol"].tolist() == ["AAA", "BBB"]
    assert results.iloc[0]["Revenue growth %"] == pytest.approx(20)
    assert results.iloc[0]["Net income growth %"] == pytest.approx(50)
    assert results.iloc[0]["Free cash flow"] == pytest.approx(95)
    assert results.iloc[0]["Provider"] == "fixture"
    assert diagnostics["Status"].tolist() == ["Evaluated", "Evaluated"]


def test_scan_isolates_company_level_provider_failure():
    provider = FakeProvider({"BAD.NS": "provider timeout"})
    results, diagnostics = run_fundamental_scan(
        {"GOOD": "GOOD.NS", "BAD": "BAD.NS"}, provider=provider
    )
    assert results["Symbol"].tolist() == ["GOOD"]
    failed = diagnostics.set_index("Symbol").loc["BAD"]
    assert failed["Status"] == "Unavailable"
    assert "provider timeout" in failed["Message"]


def test_missing_metrics_stay_missing_and_are_counted():
    provider = FakeProvider()
    results, diagnostics = run_fundamental_scan({"AAA": "AAA.NS"}, provider=provider)
    assert pd.isna(results.iloc[0]["EBITDA margin %"])
    assert diagnostics.iloc[0]["Available metrics"] < diagnostics.iloc[0]["Total metrics"]


def test_quarterly_frequency_is_passed_to_provider():
    provider = FakeProvider()
    run_fundamental_scan({"AAA": "AAA.NS"}, frequency="quarterly", provider=provider)
    assert provider.calls == [("AAA.NS", "quarterly")]


def test_rejects_invalid_frequency_and_company_limit():
    provider = FakeProvider()
    with pytest.raises(ValueError, match="frequency"):
        run_fundamental_scan({"AAA": "AAA.NS"}, frequency="monthly", provider=provider)
    with pytest.raises(ValueError, match="limit"):
        run_fundamental_scan(
            {f"S{i}": f"S{i}.NS" for i in range(MAX_COMPANIES_PER_RUN + 1)},
            provider=provider,
        )
    assert provider.calls == []


def test_max_companies_cannot_be_raised_above_safety_cap():
    with pytest.raises(ValueError, match="max_companies"):
        run_fundamental_scan({"AAA": "AAA.NS"}, provider=FakeProvider(), max_companies=100)


def test_rejects_empty_symbol_or_ticker():
    with pytest.raises(ValueError, match="non-empty"):
        run_fundamental_scan({"AAA": " "}, provider=FakeProvider())


def test_filters_require_present_metrics_and_apply_multiple_rules():
    frame = pd.DataFrame({
        "Revenue growth %": [20, 5, np.nan],
        "Net income growth %": [30, 40, 50],
        "EBITDA margin %": [15, 20, 30],
        "ROE %": [18, 25, 30],
        "Debt / equity": [0.5, 0.2, 0.1],
        "Free cash flow": [100, 20, 30],
        "Screening group": ["non_financial", "non_financial", "non_financial"],
    })
    filtered = filter_fundamental_results(
        frame, min_revenue_growth=10, min_roe=15,
        max_debt_to_equity=0.6, require_positive_fcf=True,
    )
    assert len(filtered) == 1
    assert filtered.iloc[0]["Revenue growth %"] == 20


def test_filter_rejects_non_finite_threshold():
    frame = pd.DataFrame({"Revenue growth %": [10]})
    with pytest.raises(ValueError, match="finite"):
        filter_fundamental_results(frame, min_revenue_growth=float("inf"))


def test_empty_scan_returns_stable_schemas():
    results, diagnostics = run_fundamental_scan({}, provider=FakeProvider())
    assert results.empty
    assert "Symbol" in results.columns
    assert diagnostics.empty



def test_scan_attaches_sector_metadata_and_screening_group():
    provider = FakeProvider()
    results, _ = run_fundamental_scan(
        {"BANK": "BANK.NS", "INDUSTRIAL": "IND.NS"},
        provider=provider,
        company_metadata={
            "BANK": {"Sector": "Financial Services", "Industry": "Private Sector Bank"},
            "INDUSTRIAL": {"Sector": "Industrials", "Industry": "Industrial Machinery"},
        },
    )
    grouped = results.set_index("Symbol")["Screening group"].to_dict()
    assert grouped == {"BANK": "bank", "INDUSTRIAL": "non_financial"}


def test_generic_ebitda_filter_excludes_financial_companies():
    frame = pd.DataFrame({
        "EBITDA margin %": [25.0, np.nan],
        "Screening group": ["non_financial", "bank"],
    })
    filtered = filter_fundamental_results(frame, min_ebitda_margin=10)
    assert filtered["Screening group"].tolist() == ["non_financial"]


def test_positive_fcf_filter_excludes_financial_companies_even_if_value_present():
    frame = pd.DataFrame({
        "Free cash flow": [100.0, 500.0],
        "Screening group": ["non_financial", "nbfc"],
    })
    filtered = filter_fundamental_results(frame, require_positive_fcf=True)
    assert filtered["Screening group"].tolist() == ["non_financial"]


def test_growth_filter_can_be_applied_to_financial_companies():
    frame = pd.DataFrame({
        "Revenue growth %": [12.0, 18.0],
        "Screening group": ["bank", "nbfc"],
    })
    filtered = filter_fundamental_results(frame, min_revenue_growth=10)
    assert len(filtered) == 2
