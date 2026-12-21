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
