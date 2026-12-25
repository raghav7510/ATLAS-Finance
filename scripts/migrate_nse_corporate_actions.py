"""Apply checked-in NSE corporate-actions SQL migrations transactionally."""
from __future__ import annotations

import argparse
import os
from pathlib import Path


MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"
CORPORATE_ACTION_MIGRATIONS = (
    "001_nse_corporate_actions.sql",
    "002_nse_security_master_identity.sql",
    "003_nse_security_master_raw_payload.sql",
    "004_nse_security_master_last_seen.sql",
    "005_nse_corporate_action_reconciliation.sql",
)


def _statements(sql: str) -> list[str]:
    return [statement.strip() for statement in sql.split(";") if statement.strip()]


def apply_migrations(database_url: str, migrations_dir: Path = MIGRATIONS_DIR) -> list[str]:
    """Apply unapplied migrations in filename order; each file is one transaction."""
    if not database_url:
        raise ValueError("DATABASE_URL is required.")
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError("Install psycopg[binary]>=3.2,<4 to run database migrations.") from exc
    applied: list[str] = []
    with psycopg.connect(database_url, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS atlas_schema_migrations (
                    migration_name TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
        for migration_name in CORPORATE_ACTION_MIGRATIONS:
            path = migrations_dir / migration_name
            if not path.is_file():
                raise FileNotFoundError(f"Required corporate-action migration is missing: {path}")
            with connection.transaction():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT 1 FROM atlas_schema_migrations WHERE migration_name = %s",
                        (path.name,),
                    )
                    if cursor.fetchone():
                        continue
                    for statement in _statements(path.read_text(encoding="utf-8")):
                        cursor.execute(statement)
                    cursor.execute(
                        "INSERT INTO atlas_schema_migrations (migration_name) VALUES (%s)",
                        (path.name,),
                    )
                    applied.append(path.name)
    return applied


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    args = parser.parse_args()
    if not args.database_url:
        parser.error("Set DATABASE_URL or pass --database-url.")
    applied = apply_migrations(args.database_url)
    print({"applied_migrations": applied, "status": "up_to_date"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
