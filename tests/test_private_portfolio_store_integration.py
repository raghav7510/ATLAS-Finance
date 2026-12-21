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

@pytest.mark.skipif(
    not os.getenv("ATLAS_TEST_DATABASE_URL"),
    reason="Set ATLAS_TEST_DATABASE_URL to run PostgreSQL private workspace tests.",
)
def test_holdings_snapshots_are_tenant_scoped_and_idempotent():
    import hashlib
    import pandas as pd

    from atlas.portfolio_store import list_holdings_snapshots, persist_holdings_snapshot

    dsn = os.environ["ATLAS_TEST_DATABASE_URL"]
    frame = pd.DataFrame([{
        "Symbol": "INFY", "Quantity": 10.0, "Average cost": 100.0,
        "Current price": 110.0, "Market value": 1100.0, "Cost value": 1000.0,
    }])
    digest = hashlib.sha256(b"holdings-file").hexdigest()
    first = persist_holdings_snapshot(
        frame, user_id="holdings-user", account_name="Primary",
        broker_name="Broker A", file_sha256=digest, database_url=dsn,
    )
    second = persist_holdings_snapshot(
        frame, user_id="holdings-user", account_name="Primary",
        broker_name="Broker A", file_sha256=digest, database_url=dsn,
    )
    assert first["status"] == "saved"
    assert second["status"] == "already_saved"
    snapshots = list_holdings_snapshots(user_id="holdings-user", database_url=dsn)
    assert len(snapshots) == 1
    assert snapshots.iloc[0]["file_sha256"] == digest

@pytest.mark.skipif(
    not os.getenv("ATLAS_TEST_DATABASE_URL"),
    reason="Set ATLAS_TEST_DATABASE_URL to run PostgreSQL private workspace tests.",
)
def test_user_workspace_deletion_removes_only_the_authenticated_tenant():
    from atlas.portfolio_store import (
        delete_user_workspace, list_alerts, list_holdings_snapshots, list_portfolio_accounts,
        list_research_notes, list_saved_scans, list_watchlists,
        persist_holdings_snapshot, save_alert, save_research_note, save_scan, save_watchlist,
    )

    dsn = os.environ["ATLAS_TEST_DATABASE_URL"]
    user_id = "delete-user"
    save_watchlist(user_id=user_id, name="Core", symbols=["INFY"], database_url=dsn)
    save_scan(user_id=user_id, name="Quality", scan_type="fundamental",
              configuration={"roe_min": 15}, database_url=dsn)
    save_alert(user_id=user_id, name="INFY level", alert_type="price_above",
               configuration={"symbol": "INFY", "threshold": 2000}, database_url=dsn)
    save_research_note(user_id=user_id, symbol="INFY", title="Thesis",
                       note_body="Test note", database_url=dsn)
    import hashlib
    import pandas as pd
    persist_holdings_snapshot(
        pd.DataFrame([{"Symbol":"INFY","Quantity":2.0,"Average cost":100.0}]),
        user_id=user_id, account_name="Primary", broker_name="Broker A",
        file_sha256=hashlib.sha256(b"delete-holdings").hexdigest(), database_url=dsn,
    )
    assert len(list_watchlists(user_id=user_id, database_url=dsn)) == 1
    assert len(list_saved_scans(user_id=user_id, database_url=dsn)) == 1
    assert len(list_alerts(user_id=user_id, database_url=dsn)) == 1
    assert len(list_research_notes(user_id=user_id, database_url=dsn)) == 1
    assert len(list_holdings_snapshots(user_id=user_id, database_url=dsn)) == 1

    deleted = delete_user_workspace(user_id=user_id, database_url=dsn)
    assert deleted["atlas_saved_watchlists"] == 1
    assert deleted["atlas_saved_scans"] == 1
    assert deleted["atlas_user_alerts"] == 1
    assert deleted["atlas_research_notes"] == 1
    assert list_watchlists(user_id=user_id, database_url=dsn).empty
    assert list_saved_scans(user_id=user_id, database_url=dsn).empty
    assert list_alerts(user_id=user_id, database_url=dsn).empty
    assert list_research_notes(user_id=user_id, database_url=dsn).empty
    assert list_holdings_snapshots(user_id=user_id, database_url=dsn).empty
    assert list_portfolio_accounts(user_id=user_id, database_url=dsn).empty
