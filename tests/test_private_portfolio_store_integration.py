import os

import pytest


@pytest.mark.skipif(
    not os.getenv("ATLAS_TEST_DATABASE_URL"),
    reason="Set ATLAS_TEST_DATABASE_URL to run PostgreSQL private workspace tests.",
)
def test_private_workspace_migration_and_rls_isolate_users():
    import psycopg

    from scripts.migrate_nse_corporate_actions import apply_migrations
    from scripts.migrate_private_workspaces import apply_private_workspace_migration

    dsn = os.environ["ATLAS_TEST_DATABASE_URL"]
    apply_migrations(dsn)
    assert apply_private_workspace_migration(dsn) == ["006_private_portfolio_workspaces.sql"]

    with psycopg.connect(dsn) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('atlas.user_id', %s, true)", ("user-a",))
            cursor.execute(
                """
                INSERT INTO atlas_portfolio_accounts (user_id, account_name, broker_name)
                VALUES (%s, %s, %s)
                """,
                ("user-a", "Primary", "Broker A"),
            )
        connection.commit()

    with psycopg.connect(dsn) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('atlas.user_id', %s, true)", ("user-b",))
            cursor.execute("SELECT COUNT(*) FROM atlas_portfolio_accounts")
            assert cursor.fetchone()[0] == 0
            cursor.execute(
                """
                INSERT INTO atlas_portfolio_accounts (user_id, account_name, broker_name)
                VALUES (%s, %s, %s)
                """,
                ("user-b", "Primary", "Broker B"),
            )
        connection.commit()

    with psycopg.connect(dsn) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('atlas.user_id', %s, true)", ("user-a",))
            cursor.execute("SELECT account_name FROM atlas_portfolio_accounts")
            assert cursor.fetchall() == [("Primary",)]

@pytest.mark.skipif(
    not os.getenv("ATLAS_TEST_DATABASE_URL"),
    reason="Set ATLAS_TEST_DATABASE_URL to run PostgreSQL private workspace tests.",
)
def test_broker_import_is_idempotent_and_preserves_source_row_numbers():
    import hashlib
    import pandas as pd
    import psycopg
    import uuid

    from atlas.portfolio_store import persist_ledger_import

    dsn = os.environ["ATLAS_TEST_DATABASE_URL"]
    source_bytes = b"broker-statement-a"
    digest = hashlib.sha256(source_bytes).hexdigest()
    frame = pd.DataFrame([
        ["2026-02-01", "BUY", "INFY", 2, 100, 1, 0, None],
        ["2026-01-01", "DEPOSIT", "", None, None, 0, 0, 1000],
    ], columns=["date", "action", "symbol", "quantity", "price", "fees", "taxes", "amount"])
    result = persist_ledger_import(
        frame, user_id="user-ledger", account_name="Primary",
        broker_name="Broker A", file_sha256=digest, database_url=dsn,
    )
    assert result["status"] == "imported"
    assert result["accepted_count"] == 2
    replay = persist_ledger_import(
        frame, user_id="user-ledger", account_name="Primary",
        broker_name="Broker A", file_sha256=digest, database_url=dsn,
    )
    assert replay["status"] == "already_imported"

    with psycopg.connect(dsn) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('atlas.user_id', %s, true)", ("user-ledger",))
            cursor.execute(
                """
                SELECT source_row_number, raw_row->>'date'
                FROM atlas_portfolio_statement_rows
                WHERE batch_id=%s ORDER BY source_row_number
                """,
                (uuid.UUID(result["batch_id"]),),
            )
            rows = cursor.fetchall()
    assert rows == [(1, "2026-02-01T00:00:00"), (2, "2026-01-01T00:00:00")]

    duplicate_digest = hashlib.sha256(b"broker-statement-b").hexdigest()
    duplicate = persist_ledger_import(
        frame.iloc[[0]], user_id="user-ledger", account_name="Primary",
        broker_name="Broker A", file_sha256=duplicate_digest, database_url=dsn,
    )
    assert duplicate["accepted_count"] == 0
    assert duplicate["review_count"] == 1
    assert duplicate["import_status"] == "review_required"
