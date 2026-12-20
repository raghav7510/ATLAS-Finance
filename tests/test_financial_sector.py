import numpy as np
import pandas as pd
import pytest

from atlas.financial_sector import (
    FinancialSectorError,
    calculate_bank_metrics,
    calculate_nbfc_metrics,
    filter_banks,
    filter_nbfcs,
)


def bank_input():
    return pd.DataFrame({
        "period_end": ["2025-03-31", "2026-03-31"],
        "net_interest_income": [100, 120],
        "average_interest_earning_assets": [5000, 6000],
        "net_income": [50, 66],
        "average_total_assets": [10000, 12000],
        "average_equity": [800, 1000],
        "gross_npa": [100, 90],
        "gross_advances": [4000, 5000],
        "net_npa": [30, 25],
        "net_advances": [3900, 4900],
        "npa_provisions": [70, 65],
        "capital_adequacy_pct": [17.5, 18.2],
    })


def test_bank_metrics_calculate_only_sector_specific_ratios():
    result = calculate_bank_metrics(bank_input())
    latest = result.iloc[-1]
    assert latest["nim_pct"] == pytest.approx(2.0)
    assert latest["roa_pct"] == pytest.approx(0.55)
    assert latest["roe_pct"] == pytest.approx(6.6)
    assert latest["gnpa_pct"] == pytest.approx(1.8)
    assert latest["nnpa_pct"] == pytest.approx(25 / 4900 * 100)
    assert latest["provision_coverage_pct"] == pytest.approx(65 / 90 * 100)
    assert latest["capital_adequacy_pct"] == pytest.approx(18.2)
    assert "ebitda_margin_pct" not in result.columns
    assert "debt_to_equity" not in result.columns


def test_bank_missing_inputs_remain_unavailable():
    frame = bank_input()
    frame.loc[1, "gross_npa"] = np.nan
    result = calculate_bank_metrics(frame)
    assert pd.isna(result.iloc[-1]["gnpa_pct"])
    assert pd.notna(result.iloc[-1]["nim_pct"])


def test_bank_rejects_duplicate_periods_and_negative_balances():
    frame = bank_input()
    frame.loc[1, "period_end"] = frame.loc[0, "period_end"]
    with pytest.raises(FinancialSectorError, match="Duplicate"):
        calculate_bank_metrics(frame)
    frame = bank_input()
    frame.loc[0, "gross_advances"] = -1
    with pytest.raises(FinancialSectorError, match="negative"):
        calculate_bank_metrics(frame)


def test_bank_rejects_invalid_dates_and_nonfinite_values():
    frame = bank_input()
    frame.loc[0, "period_end"] = "not-a-date"
    with pytest.raises(FinancialSectorError, match="invalid date"):
        calculate_bank_metrics(frame)
    frame = bank_input()
    frame.loc[0, "net_income"] = np.inf
    with pytest.raises(FinancialSectorError, match="non-finite"):
        calculate_bank_metrics(frame)


def test_bank_filter_uses_latest_period_and_excludes_missing_values():
    metrics = calculate_bank_metrics(bank_input())
    metrics["Symbol"] = ["BANK", "BANK"]
    passed = filter_banks(metrics, min_nim_pct=1.9, max_gnpa_pct=2.0)
    assert len(passed) == 1
    assert passed.iloc[0]["period_end"] == pd.Timestamp("2026-03-31")
    metrics.loc[1, "gnpa_pct"] = np.nan
    assert filter_banks(metrics, max_gnpa_pct=2.0).empty


def nbfc_input():
    frame = bank_input().drop(columns=["capital_adequacy_pct"]).copy()
    frame["loan_impairment_charge"] = [12, 15]
    frame["average_gross_advances"] = [4000, 5000]
    frame["capital_adequacy_pct"] = [20, 21]
    return frame


def test_nbfc_metrics_include_credit_cost_without_annualising():
    result = calculate_nbfc_metrics(nbfc_input())
    latest = result.iloc[-1]
    assert latest["credit_cost_pct"] == pytest.approx(0.3)
    assert latest["capital_adequacy_pct"] == 21.0


def test_nbfc_filter_supports_credit_cost_and_asset_quality():
    metrics = calculate_nbfc_metrics(nbfc_input())
    metrics["Symbol"] = ["NBFC", "NBFC"]
    passed = filter_nbfcs(metrics, max_credit_cost_pct=0.35, max_gnpa_pct=2.0)
    assert len(passed) == 1


def test_nbfc_filter_rejects_bank_only_or_unknown_thresholds():
    metrics = calculate_nbfc_metrics(nbfc_input())
    with pytest.raises(ValueError, match="Unsupported"):
        filter_nbfcs(metrics, min_nim=1.0)


def test_sector_filters_reject_nonfinite_threshold():
    metrics = calculate_bank_metrics(bank_input())
    with pytest.raises(ValueError, match="finite"):
        filter_banks(metrics, min_nim_pct=float("nan"))


def test_sector_metrics_require_nonempty_frame():
    with pytest.raises(FinancialSectorError, match="non-empty"):
        calculate_bank_metrics(pd.DataFrame())
    with pytest.raises(FinancialSectorError, match="non-empty"):
        calculate_nbfc_metrics(pd.DataFrame())
