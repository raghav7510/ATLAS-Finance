import pandas as pd
import pytest

from atlas.sector_screening import (
    applicable_metrics,
    apply_company_metadata,
    classify_company,
    metric_applicability,
)


@pytest.mark.parametrize(
    ("sector", "industry", "expected"),
    [
        ("Financial Services", "Private Sector Bank", "bank"),
        ("Financial Services", "Non Banking Financial Company (NBFC)", "nbfc"),
        ("Financial Services", "Life Insurance", "insurance"),
        ("Financial Services", "Asset Management", "other_financial"),
        ("Information Technology", "Software & Consulting", "non_financial"),
        ("", "", "unclassified"),
    ],
)
def test_classifies_from_explicit_sector_and_industry(sector, industry, expected):
    assert classify_company(sector, industry) == expected


def test_financial_groups_do_not_receive_generic_ebitda_debt_or_fcf_filters():
    for group in ("bank", "nbfc", "insurance", "other_financial"):
        assert metric_applicability(group, "Revenue growth %")
        assert metric_applicability(group, "Net income growth %")
        assert metric_applicability(group, "ROE %")
        assert not metric_applicability(group, "EBITDA margin %")
        assert not metric_applicability(group, "Debt / equity")
        assert not metric_applicability(group, "Positive free cash flow")


def test_unclassified_companies_receive_only_conservative_growth_filters():
    allowed = applicable_metrics("unclassified")
    assert allowed == {"Revenue growth %", "Net income growth %"}


def test_metadata_is_attached_without_guessing_missing_sector():
    frame = pd.DataFrame({"Symbol": ["BANK", "UNKNOWN"]})
    result = apply_company_metadata(
        frame,
        {
            "BANK": {"Sector": "Financial Services", "Industry": "Private Sector Bank"},
            "UNKNOWN": {},
        },
    )
    assert result["Screening group"].tolist() == ["bank", "unclassified"]
    assert result.iloc[1]["Sector"] == "Not supplied"
