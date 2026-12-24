import os

import pytest


def _application_test_dsn(admin_dsn):
    import secrets
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    role_name = "atlas_app_test"
    role_password = secrets.token_urlsafe(32)
    with psycopg.connect(admin_dsn) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role_name,))
            if cursor.fetchone() is None:
                cursor.execute(
                    sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                        sql.Identifier(role_name), sql.Literal(role_password)
                    )
                )
            else:
                cursor.execute(
                    sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(
                        sql.Identifier(role_name), sql.Literal(role_password)
                    )
                )
            cursor.execute("GRANT USAGE ON SCHEMA public TO atlas_app_test")
            cursor.execute(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO atlas_app_test"
            )
            cursor.execute(
                "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO atlas_app_test"
            )
            cursor.execute(
                "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname=%s",
                (role_name,),
            )
            is_superuser, bypass_rls = cursor.fetchone()
            assert not is_superuser
            assert not bypass_rls
    return make_conninfo(admin_dsn, user=role_name, password=role_password)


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
    app_dsn = _application_test_dsn(dsn)

    with psycopg.connect(app_dsn) as connection:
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

    with psycopg.connect(app_dsn) as connection:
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

    with psycopg.connect(app_dsn) as connection:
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
    app_dsn = _application_test_dsn(dsn)
    source_bytes = b"broker-statement-a"
    digest = hashlib.sha256(source_bytes).hexdigest()
    frame = pd.DataFrame([
        ["2026-02-01", "BUY", "INFY", 2, 100, 1, 0, None],
        ["2026-01-01", "DEPOSIT", "", None, None, 0, 0, 1000],
    ], columns=["date", "action", "symbol", "quantity", "price", "fees", "taxes", "amount"])
    result = persist_ledger_import(
        frame, user_id="user-ledger", account_name="Primary",
        broker_name="Broker A", file_sha256=digest, database_url=app_dsn,
    )
    assert result["status"] == "imported"
    assert result["accepted_count"] == 2
    replay = persist_ledger_import(
        frame, user_id="user-ledger", account_name="Primary",
        broker_name="Broker A", file_sha256=digest, database_url=app_dsn,
    )
    assert replay["status"] == "already_imported"

    with psycopg.connect(app_dsn) as connection:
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
        broker_name="Broker A", file_sha256=duplicate_digest, database_url=app_dsn,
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
    app_dsn = _application_test_dsn(dsn)
    frame = pd.DataFrame([{
        "Symbol": "INFY", "Quantity": 10.0, "Average cost": 100.0,
        "Current price": 110.0, "Market value": 1100.0, "Cost value": 1000.0,
    }])
    digest = hashlib.sha256(b"holdings-file").hexdigest()
    first = persist_holdings_snapshot(
        frame, user_id="holdings-user", account_name="Primary",
        broker_name="Broker A", file_sha256=digest, database_url=app_dsn,
    )
    second = persist_holdings_snapshot(
        frame, user_id="holdings-user", account_name="Primary",
        broker_name="Broker A", file_sha256=digest, database_url=app_dsn,
    )
    assert first["status"] == "saved"
    assert second["status"] == "already_saved"
    snapshots = list_holdings_snapshots(user_id="holdings-user", database_url=app_dsn)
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
    app_dsn = _application_test_dsn(dsn)
    user_id = "delete-user"
    save_watchlist(user_id=user_id, name="Core", symbols=["INFY"], database_url=app_dsn)
    save_scan(user_id=user_id, name="Quality", scan_type="fundamental",
              configuration={"roe_min": 15}, database_url=app_dsn)
    save_alert(user_id=user_id, name="INFY level", alert_type="price_above",
               configuration={"symbol": "INFY", "threshold": 2000}, database_url=app_dsn)
    save_research_note(user_id=user_id, symbol="INFY", title="Thesis",
                       note_body="Test note", database_url=app_dsn)
    import hashlib
    import pandas as pd
    persist_holdings_snapshot(
        pd.DataFrame([{"Symbol":"INFY","Quantity":2.0,"Average cost":100.0}]),
        user_id=user_id, account_name="Primary", broker_name="Broker A",
        file_sha256=hashlib.sha256(b"delete-holdings").hexdigest(), database_url=app_dsn,
    )
    assert len(list_watchlists(user_id=user_id, database_url=app_dsn)) == 1
    assert len(list_saved_scans(user_id=user_id, database_url=app_dsn)) == 1
    assert len(list_alerts(user_id=user_id, database_url=app_dsn)) == 1
    assert len(list_research_notes(user_id=user_id, database_url=app_dsn)) == 1
    assert len(list_holdings_snapshots(user_id=user_id, database_url=app_dsn)) == 1

    deleted = delete_user_workspace(user_id=user_id, database_url=app_dsn)
    assert deleted["atlas_saved_watchlists"] == 1
    assert deleted["atlas_saved_scans"] == 1
    assert deleted["atlas_user_alerts"] == 1
    assert deleted["atlas_research_notes"] == 1
    assert list_watchlists(user_id=user_id, database_url=app_dsn).empty
    assert list_saved_scans(user_id=user_id, database_url=app_dsn).empty
    assert list_alerts(user_id=user_id, database_url=app_dsn).empty
    assert list_research_notes(user_id=user_id, database_url=app_dsn).empty
    assert list_holdings_snapshots(user_id=user_id, database_url=app_dsn).empty
    assert list_portfolio_accounts(user_id=user_id, database_url=app_dsn).empty


@pytest.mark.skipif(
    not os.getenv("ATLAS_TEST_DATABASE_URL"),
    reason="Set ATLAS_TEST_DATABASE_URL to run PostgreSQL private workspace tests.",
)
def test_concurrent_replay_of_same_broker_statement_creates_one_batch():
    from concurrent.futures import ThreadPoolExecutor
    import hashlib
    import pandas as pd
    import psycopg

    from atlas.portfolio_store import persist_ledger_import

    dsn = os.environ["ATLAS_TEST_DATABASE_URL"]
    app_dsn = _application_test_dsn(dsn)
    digest = hashlib.sha256(b"concurrent-broker-statement").hexdigest()
    frame = pd.DataFrame([{
        "date": "2026-12-24", "action": "BUY", "symbol": "INFY",
        "quantity": 3, "price": 1500, "fees": 1, "taxes": 0, "amount": None,
    }])

    def import_statement():
        return persist_ledger_import(
            frame, user_id="concurrent-import-user", account_name="Primary",
            broker_name="Broker A", file_sha256=digest, database_url=app_dsn,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: import_statement(), range(2)))

    assert sorted(result["status"] for result in results) == [
        "already_imported", "imported",
    ]
    assert results[0]["batch_id"] == results[1]["batch_id"]

    with psycopg.connect(app_dsn) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('atlas.user_id', %s, true)",
                ("concurrent-import-user",),
            )
            cursor.execute(
                "SELECT COUNT(*) FROM atlas_portfolio_import_batches WHERE file_sha256=%s",
                (digest,),
            )
            assert cursor.fetchone()[0] == 1
            cursor.execute(
                """
                SELECT COUNT(*)
                FROM atlas_portfolio_transactions
                WHERE transaction_fingerprint = %s
                """,
                (results[0]["batch_id"],),
            )
            # The batch must contain exactly one statement row and one accepted
            # transaction; verify by joining on its returned batch identifier.
            cursor.execute(
                "SELECT COUNT(*) FROM atlas_portfolio_transactions WHERE batch_id=%s",
                (results[0]["batch_id"],),
            )
            assert cursor.fetchone()[0] == 1
            cursor.execute(
                "SELECT COUNT(*) FROM atlas_portfolio_statement_rows WHERE batch_id=%s",
                (results[0]["batch_id"],),
            )
            assert cursor.fetchone()[0] == 1
