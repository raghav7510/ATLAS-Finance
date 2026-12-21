from pathlib import Path


MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "006_private_portfolio_workspaces.sql"


def test_private_workspace_migration_creates_all_required_persistence_surfaces():
    sql = MIGRATION.read_text(encoding="utf-8")
    for table in (
        "atlas_portfolio_accounts",
        "atlas_portfolio_holdings_snapshots",
        "atlas_portfolio_import_batches",
        "atlas_portfolio_transactions",
        "atlas_portfolio_statement_rows",
        "atlas_saved_watchlists",
        "atlas_saved_scans",
        "atlas_user_alerts",
        "atlas_research_notes",
    ):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in sql
        assert f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY" in sql
        assert f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY" in sql
        assert f"CREATE POLICY {table}_tenant_isolation" in sql
    assert "current_setting('atlas.user_id', true)" in sql
    assert "FORCE ROW LEVEL SECURITY" in sql


def test_private_workspace_schema_has_idempotent_import_and_review_states():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "UNIQUE (user_id, file_sha256)" in sql
    assert "'potential_duplicate'" in sql
    assert "'manual_review'" in sql
    assert "transaction_fingerprint" in sql
