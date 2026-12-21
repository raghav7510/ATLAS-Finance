import pytest

from scripts.audit_yahoo_nifty500 import audit_exit_code


def summary(**overrides):
    result = {
        "snapshot_freshness": "current",
        "resolved_coverage_pct": 98.0,
        "resolved_session_freshness_pct": 95.0,
    }
    result.update(overrides)
    return result


def test_provider_audit_passes_only_when_snapshot_and_coverage_gates_pass():
    assert audit_exit_code(summary()) == 0
    assert audit_exit_code(summary(snapshot_freshness="stale")) == 2
    assert audit_exit_code(summary(resolved_coverage_pct=89.9)) == 2
    assert audit_exit_code(summary(resolved_session_freshness_pct=84.9)) == 2


def test_provider_audit_thresholds_are_configurable_and_validated():
    assert audit_exit_code(
        summary(resolved_coverage_pct=91, resolved_session_freshness_pct=86),
        minimum_coverage_pct=90,
        minimum_session_freshness_pct=85,
    ) == 0
    with pytest.raises(ValueError, match="minimum_coverage_pct"):
        audit_exit_code(summary(), minimum_coverage_pct=101)
    with pytest.raises(ValueError, match="minimum_session_freshness_pct"):
        audit_exit_code(summary(), minimum_session_freshness_pct=-1)
