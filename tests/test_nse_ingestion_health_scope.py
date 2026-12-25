from scripts.check_nse_corporate_action_health import health_exit_code


def healthy_ingestion(**overrides):
    report = {
        "ingestion_status": "fresh",
        "master_status": "fresh",
        "reconciliation_status": "fresh",
        "reconciliation_quality_status": "clear",
    }
    report.update(overrides)
    return report


def test_ingestion_scope_does_not_fail_on_independent_reconciliation_issue():
    report = healthy_ingestion(reconciliation_quality_status="review_required")
    assert health_exit_code(report, scope="ingestion") == 0
    assert health_exit_code(report, scope="pipeline") == 2


def test_ingestion_scope_still_fails_when_ingestion_or_master_is_stale():
    assert health_exit_code(healthy_ingestion(ingestion_status="stale"), scope="ingestion") == 2
    assert health_exit_code(healthy_ingestion(master_status="stale"), scope="ingestion") == 2


def test_pipeline_scope_preserves_reconciliation_quality_gate():
    assert health_exit_code(healthy_ingestion(), scope="pipeline") == 0
    assert health_exit_code(
        healthy_ingestion(reconciliation_coverage_status="review_required",
                          reconciliation_quality_status="review_required"),
        scope="pipeline",
    ) == 2
