from datetime import datetime, timedelta, timezone

import pytest

from atlas.nse_corporate_action_health import derive_nse_corporate_action_health


def test_health_reports_fresh_ingestion_master_and_reconciliation():
    now = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    result = derive_nse_corporate_action_health(
        {
            "latest_ingestion_at": now - timedelta(minutes=5),
            "latest_master_at": now - timedelta(minutes=6),
            "latest_reconciliation_at": now - timedelta(hours=2),
            "candidates": 3,
            "resolved": 3,
            "ambiguous": 0,
            "unresolved": 0,
        },
        now=now,
    )
    assert result["ingestion_status"] == "fresh"
    assert result["identity_status"] == "all_resolved"
    assert result["identity_resolution_pct"] == 100.0
    assert result["ingestion_age_minutes"] == 5.0
    assert result["master_status"] == "fresh"
    assert result["reconciliation_status"] == "fresh"
    assert result["reconciliation_age_hours"] == 2.0


def test_health_flags_stale_sources_and_review_required_identity():
    now = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    result = derive_nse_corporate_action_health(
        {
            "latest_ingestion_at": now - timedelta(hours=2),
            "latest_master_at": now - timedelta(days=1),
            "latest_reconciliation_at": now - timedelta(days=2),
            "candidates": 4,
            "resolved": 2,
            "ambiguous": 1,
            "unresolved": 1,
        },
        now=now,
    )
    assert result["ingestion_status"] == "stale"
    assert result["master_status"] == "stale"
    assert result["reconciliation_status"] == "stale"
    assert result["identity_status"] == "review_required"
    assert result["identity_resolution_pct"] == 50.0


def test_health_handles_empty_database_state():
    now = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    result = derive_nse_corporate_action_health(
        {
            "latest_ingestion_at": None,
            "latest_master_at": None,
            "latest_reconciliation_at": None,
            "candidates": 0,
            "resolved": 0,
        },
        now=now,
    )
    assert result["ingestion_status"] == "never_run"
    assert result["master_status"] == "never_seen"
    assert result["reconciliation_status"] == "never_run"
    assert result["identity_status"] == "no_candidates"
    assert result["identity_resolution_pct"] is None


def test_health_rejects_naive_evaluation_timestamp():
    with pytest.raises(ValueError, match="timezone-aware"):
        derive_nse_corporate_action_health(
            {"candidates": 0},
            now=datetime(2026, 12, 22, 10, 0),
        )


def test_health_rejects_invalid_master_freshness_threshold():
    with pytest.raises(ValueError, match="max_master_age_minutes"):
        derive_nse_corporate_action_health({}, max_master_age_minutes=0)


def test_health_rejects_invalid_reconciliation_freshness_threshold():
    with pytest.raises(ValueError, match="max_reconciliation_age_hours"):
        derive_nse_corporate_action_health({}, max_reconciliation_age_hours=0)

def test_health_requires_review_for_critical_reconciliation_mismatch():
    now = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    result = derive_nse_corporate_action_health(
        {
            "latest_ingestion_at": now - timedelta(minutes=5),
            "latest_master_at": now - timedelta(minutes=6),
            "latest_reconciliation_at": now - timedelta(hours=1),
            "latest_reconciliation_status_counts": {"matched": 2, "value_mismatch": 1},
            "latest_reconciliation_coverage": [{"symbol": "ABC", "status": "available"}],
            "candidates": 3,
            "resolved": 3,
        },
        now=now,
    )
    assert result["reconciliation_status"] == "fresh"
    assert result["reconciliation_quality_status"] == "review_required"
    assert result["reconciliation_critical_status_counts"] == {"value_mismatch": 1}


def test_health_requires_review_for_unavailable_provider_coverage():
    now = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    result = derive_nse_corporate_action_health(
        {
            "latest_reconciliation_at": now - timedelta(hours=1),
            "latest_reconciliation_status_counts": {"matched": 1},
            "latest_reconciliation_coverage": [
                {"symbol": "ABC", "status": "available"},
                {"symbol": "XYZ", "status": "unavailable"},
            ],
            "candidates": 1,
            "resolved": 1,
        },
        now=now,
    )
    assert result["reconciliation_coverage_status"] == "review_required"
    assert result["reconciliation_quality_status"] == "review_required"
    assert result["reconciliation_unavailable_coverage_count"] == 1


def test_health_treats_no_candidate_reconciliation_as_clear():
    now = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    result = derive_nse_corporate_action_health(
        {
            "latest_reconciliation_at": now - timedelta(hours=1),
            "latest_reconciliation_status_counts": {},
            "latest_reconciliation_coverage": [],
            "candidates": 0,
            "resolved": 0,
        },
        now=now,
    )
    assert result["reconciliation_coverage_status"] == "no_candidates"
    assert result["reconciliation_quality_status"] == "clear"
