import json

import pandas as pd
import pytest

from atlas.operating_metrics import (
    OperatingMetricError,
    filter_operating_metrics,
    latest_observations,
    normalise_operating_metrics,
)


def payload():
    return {
        "status": "success",
        "data": {
            "stale": False,
            "cached_at": "2026-12-20T10:00:00Z",
            "metrics": [
                {
                    "metric_id": "m1",
                    "metric_key": "gnpa_ratio",
                    "canonical": {"value": 1.1, "unit": "pct"},
                    "unit_status": "known",
                    "as_of_date": "2026-09-30",
                    "scope": "standalone",
                    "dimensions": {"frequency": "point_in_time", "basis": "npa", "book": "on_book", "loan_base": "advances"},
                    "source_news_id": "filing-1",
                    "source_quote": "Gross NPA ratio 1.10%",
                    "confidence": 1.0,
                },
                {
                    "metric_id": "m2",
                    "metric_key": "net_interest_margin",
                    "canonical": {"value": 3.4, "unit": "pct"},
                    "unit_status": "known",
                    "as_of_date": "2026-09-30",
                    "dimensions": {"frequency": "quarter", "asset_base": "total_assets"},
                    "source_attachment_url": "https://www.bseindia.com/filing.pdf",
                    "source_page": 12,
                    "source_quote": "Net interest margin 3.4%",
                    "confidence": 0.95,
                },
                {
                    "metric_id": "m3",
                    "metric_key": "pcr",
                    "canonical": {"value": 70, "unit": "pct"},
                    "unit_status": "known",
                    "as_of_date": "2026-09-30",
                    "source_quote": "PCR 70%",
                    "confidence": 0.99,
                },
                {
                    "metric_id": "m4",
                    "metric_key": "crar",
                    "canonical": {"value": 18, "unit": "pct"},
                    "unit_status": "unknown",
                    "as_of_date": "2026-09-30",
                    "source_news_id": "filing-2",
                    "source_quote": "CRAR 18%",
                    "confidence": 0.99,
                },
                {
                    "metric_id": "m5",
                    "metric_key": "net_interest_margin",
                    "canonical": {"value": 3.2, "unit": "pct"},
                    "unit_status": "known",
                    "as_of_date": "2025-09-30",
                    "dimensions": {"frequency": "quarter", "asset_base": "total_assets"},
                    "source_news_id": "filing-old",
                    "source_quote": "NIM 3.2%",
                    "confidence": 0.95,
                },
            ],
        },
    }


def test_normalise_preserves_source_and_comparability_dimensions():
    accepted, rejected = normalise_operating_metrics(payload(), "HDFCBANK", "bank")
    assert len(accepted) == 3
    assert len(rejected) == 2
    gnpa = accepted.loc[accepted["Metric"] == "gnpa_ratio"].iloc[0]
    assert gnpa["Scope"] == "standalone"
    assert gnpa["Book"] == "on_book"
    assert gnpa["Source news ID"] == "filing-1"
    assert gnpa["Value"] == 1.1


def test_json_string_payload_is_supported():
    accepted, rejected = normalise_operating_metrics(
        json.dumps(payload()), "HDFCBANK", "bank"
    )
    assert len(accepted) == 3
    assert len(rejected) == 2


def test_rejects_stale_or_failed_payloads():
    stale = payload()
    stale["data"]["stale"] = True
    with pytest.raises(OperatingMetricError, match="stale"):
        normalise_operating_metrics(stale, "HDFCBANK", "bank")
    failed = payload()
    failed["status"] = "error"
    with pytest.raises(OperatingMetricError, match="success"):
        normalise_operating_metrics(failed, "HDFCBANK", "bank")


def test_rejects_invalid_symbol_sector_and_confidence():
    with pytest.raises(OperatingMetricError, match="symbol"):
        normalise_operating_metrics(payload(), "", "bank")
    with pytest.raises(OperatingMetricError, match="sector_group"):
        normalise_operating_metrics(payload(), "HDFCBANK", "insurance")
    with pytest.raises(ValueError, match="min_confidence"):
        normalise_operating_metrics(payload(), "HDFCBANK", "bank", 1.5)


def test_latest_observation_preserves_different_frequencies_and_scope():
    accepted, _ = normalise_operating_metrics(payload(), "HDFCBANK", "bank")
    result = latest_observations(accepted)
    assert len(result.loc[result["Metric"] == "net_interest_margin"]) == 1
    assert result.loc[result["Metric"] == "gnpa_ratio", "Scope"].iloc[0] == "standalone"


def test_filter_requires_each_metric_to_be_present_and_pass():
    accepted, _ = normalise_operating_metrics(payload(), "HDFCBANK", "bank")
    passed = filter_operating_metrics(
        accepted, {"gnpa_ratio": ("max", 1.2), "net_interest_margin": ("min", 3.0)}
    )
    assert set(passed["Metric"]) == {"gnpa_ratio", "net_interest_margin"}
    assert filter_operating_metrics(
        accepted, {"pcr": ("min", 50)}
    ).empty


def test_filter_rejects_invalid_thresholds():
    accepted, _ = normalise_operating_metrics(payload(), "HDFCBANK", "bank")
    with pytest.raises(ValueError, match="Unsupported"):
        filter_operating_metrics(accepted, {"ebitda_margin": ("min", 10)})
    with pytest.raises(ValueError, match="Invalid"):
        filter_operating_metrics(accepted, {"gnpa_ratio": ("lower", 2)})


def test_unrecognised_or_unsupported_rows_are_quarantined_not_silently_used():
    p = payload()
    p["data"]["metrics"].append({
        "metric_key": "unknown_metric",
        "canonical": {"value": 5, "unit": "pct"},
        "unit_status": "known",
        "as_of_date": "2026-09-30",
        "source_news_id": "filing-3",
        "source_quote": "Unknown 5%",
        "confidence": 1.0,
    })
    accepted, rejected = normalise_operating_metrics(p, "HDFCBANK", "bank")
    assert len(rejected.loc[rejected["Reason"] == "Unsupported metric key"]) == 1


def test_reads_freshness_metadata_from_provider_response_envelope():
    p = payload()
    p["stale"] = False
    p["cached_at"] = "2026-12-21T08:30:00Z"
    accepted, _ = normalise_operating_metrics(p, "HDFCBANK", "bank")
    assert accepted["Cached at"].eq("2026-12-21T08:30:00Z").all()
    assert not accepted["Stale"].any()

    p["stale"] = True
    with pytest.raises(OperatingMetricError, match="stale"):
        normalise_operating_metrics(p, "HDFCBANK", "bank")


def test_quarantines_observation_when_full_source_quote_date_conflicts():
    p = payload()
    p["data"]["metrics"][1]["source_quote"] = (
        "For the quarter ended September 30, 2025, net interest margin was 3.16%."
    )
    accepted, rejected = normalise_operating_metrics(p, "HDFCBANK", "bank")
    accepted_metric_ids = set(accepted["Metric ID"])
    assert "m2" not in accepted_metric_ids  # conflicting observation must be quarantined
    assert "m5" in accepted_metric_ids  # valid observation for the same metric must remain
    mismatch = rejected.loc[rejected["Reason"].str.contains("conflicts with full date")]
    assert len(mismatch) == 1
    assert "2025-09-30" in mismatch.iloc[0]["Reason"]


def test_date_parser_accepts_matching_iso_and_named_dates():
    p = payload()
    p["data"]["metrics"][1]["source_quote"] = (
        "NIM for quarter ended 2026-09-30 was 3.4%; compared with 30 September 2025."
    )
    accepted, rejected = normalise_operating_metrics(p, "HDFCBANK", "bank")
    assert "net_interest_margin" in set(accepted["Metric"])
    assert not rejected["Reason"].str.contains("date", case=False).any()


def test_comparable_observations_requires_exact_period_and_known_dimensions():
    from atlas.operating_metrics import comparable_observations

    p1 = payload()
    p1["data"]["metrics"] = [p1["data"]["metrics"][0]]
    a, _ = normalise_operating_metrics(p1, "HDFCBANK", "bank")
    p2 = payload()
    p2["data"]["metrics"] = [dict(p2["data"]["metrics"][0], metric_id="m6")]
    b, _ = normalise_operating_metrics(p2, "ICICIBANK", "bank")
    combined = pd.concat([a, b], ignore_index=True)
    result = comparable_observations(combined)
    assert set(result["Symbol"]) == {"HDFCBANK", "ICICIBANK"}

    combined.loc[combined["Symbol"] == "ICICIBANK", "Scope"] = "consolidated"
    assert comparable_observations(combined).empty

    combined.loc[combined["Symbol"] == "ICICIBANK", "Scope"] = "standalone"
    combined.loc[combined["Symbol"] == "ICICIBANK", "Period end"] = pd.Timestamp("2025-09-30")
    assert comparable_observations(combined).empty
