"""Sector-aware metric applicability for fundamental screening.

Classification is driven by explicit sector/industry metadata. Unknown businesses
are kept unclassified; sector-sensitive filters are not silently applied to them.
"""
from __future__ import annotations

import re

import pandas as pd

GROUP_LABELS = {
    "non_financial": "Non-financial operating company",
    "bank": "Bank",
    "nbfc": "NBFC",
    "insurance": "Insurance",
    "other_financial": "Other financial institution",
    "unclassified": "Unclassified",
}

# Growth rates and ROE can be inspected within the same financial-business
# category. Generic EBITDA, debt/equity and free-cash-flow tests are not used
# for deposit/loan/premium-funded balance sheets.
BASE_APPLICABLE = {
    "non_financial": {
        "Revenue growth %", "Net income growth %", "EBITDA margin %",
        "Net margin %", "ROE %", "Debt / equity", "Positive free cash flow",
    },
    "bank": {"Revenue growth %", "Net income growth %", "ROE %"},
    "nbfc": {"Revenue growth %", "Net income growth %", "ROE %"},
    "insurance": {"Revenue growth %", "Net income growth %", "ROE %"},
    "other_financial": {"Revenue growth %", "Net income growth %", "ROE %"},
    "unclassified": {"Revenue growth %", "Net income growth %"},
}

BANK_TERMS = ("bank", "banking", "private sector bank", "public sector bank")
NBFC_TERMS = ("nbfc", "non banking financial", "non-banking financial", "housing finance", "vehicle finance")
INSURANCE_TERMS = ("insurance", "life insurance", "general insurance", "reinsurance")
FINANCIAL_TERMS = ("financial services", "finance", "capital markets", "investment services", "asset management")


def classify_company(sector: object = None, industry: object = None) -> str:
    """Classify a company using explicit source sector/industry labels."""
    text = " ".join(
        str(value).strip().lower()
        for value in (sector, industry)
        if value is not None and not pd.isna(value)
    )
    compact = re.sub(r"[^a-z0-9]+", " ", text)
    if any(term in compact for term in INSURANCE_TERMS):
        return "insurance"
    if any(term in compact for term in NBFC_TERMS):
        return "nbfc"
    if any(term in compact for term in BANK_TERMS):
        return "bank"
    if any(term in compact for term in FINANCIAL_TERMS):
        return "other_financial"
    if compact.strip():
        return "non_financial"
    return "unclassified"


def applicable_metrics(group: str) -> frozenset[str]:
    """Return the explicitly supported metric/filter set for a screening group."""
    return frozenset(BASE_APPLICABLE.get(group, BASE_APPLICABLE["unclassified"]))


def metric_applicability(group: str, metric: str) -> bool:
    return metric in applicable_metrics(group)


def apply_company_metadata(results: pd.DataFrame, metadata: dict[str, dict] | None) -> pd.DataFrame:
    """Attach source sector/industry and a conservative screening group."""
    frame = results.copy()
    metadata = metadata or {}
    sectors, industries, groups = [], [], []
    for symbol in frame.get("Symbol", pd.Series(dtype=str)):
        details = metadata.get(str(symbol), {})
        sector = details.get("Sector") or details.get("sector")
        industry = details.get("Industry") or details.get("industry")
        sectors.append(sector if sector else "Not supplied")
        industries.append(industry if industry else "Not supplied")
        groups.append(classify_company(sector, industry))
    frame["Sector"] = sectors
    frame["Industry"] = industries
    frame["Screening group"] = groups
    frame["Applicable filters"] = [
        ", ".join(sorted(applicable_metrics(group))) for group in groups
    ]
    return frame
