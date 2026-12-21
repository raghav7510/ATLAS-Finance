from pathlib import Path

from scripts.migrate_nse_corporate_actions import _statements, CORPORATE_ACTION_MIGRATIONS


def test_migration_statements_are_split_in_order():
    sql = "CREATE TABLE sample (id INTEGER); CREATE INDEX sample_id ON sample (id);"
    assert _statements(sql) == [
        "CREATE TABLE sample (id INTEGER)",
        "CREATE INDEX sample_id ON sample (id)",
    ]


def test_migration_files_are_ordered_and_cover_identity_schema():
    root = Path(__file__).resolve().parents[1] / "migrations"
    files = sorted(root.glob("[0-9][0-9][0-9]_*.sql"))
    assert [path.name for path in files] == [
        "001_nse_corporate_actions.sql",
        "002_nse_security_master_identity.sql",
        "003_nse_security_master_raw_payload.sql",
        "004_nse_security_master_last_seen.sql",
        "005_nse_corporate_action_reconciliation.sql",
        "006_private_portfolio_workspaces.sql",
    ]
    assert CORPORATE_ACTION_MIGRATIONS == tuple(path.name for path in files[:5])
    second = files[1].read_text(encoding="utf-8")
    assert "nse_security_master_snapshots" in second
    assert "identity_candidate_count" in second
    assert "fk_nse_ca_candidate_security_master" in second
    third = files[2].read_text(encoding="utf-8")
    assert "raw_payload BYTEA" in third
    fourth = files[3].read_text(encoding="utf-8")
    assert "last_seen_at" in fourth
    fifth = files[4].read_text(encoding="utf-8")
    assert "nse_corporate_action_reconciliation_runs" in fifth
    assert "provider_observations JSONB" in fifth
    assert "results JSONB" in fifth
