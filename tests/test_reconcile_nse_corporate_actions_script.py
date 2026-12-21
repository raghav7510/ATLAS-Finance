from scripts.reconcile_nse_corporate_actions import reconciliation_exit_code


def test_reconciliation_succeeds_for_complete_matched_coverage():
    assert reconciliation_exit_code({
        "provider_coverage_status": "complete",
        "status_counts": {"matched": 4},
    }) == 0


def test_reconciliation_fails_when_provider_coverage_is_partial_or_unavailable():
    assert reconciliation_exit_code({
        "provider_coverage_status": "partial",
        "status_counts": {"matched": 2},
    }) == 2
    assert reconciliation_exit_code({
        "provider_coverage_status": "unavailable",
        "status_counts": {},
    }) == 2


def test_reconciliation_fails_for_critical_review_exceptions():
    assert reconciliation_exit_code({
        "provider_coverage_status": "complete",
        "status_counts": {"matched": 3, "value_mismatch": 1},
    }) == 3
    assert reconciliation_exit_code({
        "provider_coverage_status": "complete",
        "status_counts": {"ambiguous_exchange": 1},
    }) == 3


def test_noncritical_source_only_results_remain_diagnostic():
    assert reconciliation_exit_code({
        "provider_coverage_status": "complete",
        "status_counts": {"matched": 3, "exchange_only": 1, "provider_only": 1},
    }) == 0


def test_empty_candidate_window_is_not_a_provider_failure():
    assert reconciliation_exit_code({
        "provider_coverage_status": "no_candidates",
        "status_counts": {},
    }) == 0
