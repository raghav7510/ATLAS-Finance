"""Apply the private portfolio workspace migration separately from ingestion schema."""
from __future__ import annotations

import argparse
import os
from pathlib import Path


MIGRATION_NAME = "006_private_portfolio_workspaces.sql"
MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"
REQUIRED_CORPORATE_MIGRATIONS = {
    "001_nse_corporate_actions.sql",
    "002_nse_security_master_identity.sql",
    "003_nse_security_master_raw_payload.sql",
    "004_nse_security_master_last_seen.sql",
    "005_nse_corporate_action_reconciliation.sql",
}


def apply_private_workspace_migration(
    database_url: str,
    migrations_dir: Path = MIGRATIONS_DIR,
) -> list[str]:
    if not database_url:
        raise ValueError("DATABASE_URL is required.")
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError("Install psycopg[binary]>=3.2,<4.") from exc
    path = migrations_dir / MIGRATION_NAME
    if not path.is_file():
        raise FileNotFoundError(f"Private workspace migration is missing: {path}")
    applied = []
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
            cursor.execute("SELECT migration_name FROM atlas_schema_migrations")
            installed = {row[0] for row in cursor.fetchall()}
            missing = REQUIRED_CORPORATE_MIGRATIONS.difference(installed)
            if missing:
                raise RuntimeError(
                    "Apply corporate-action migrations 001–005 before private workspaces: "
                    + ", ".join(sorted(missing))
                )
            if MIGRATION_NAME in installed:
                return []
        with connection.transaction():
            with connection.cursor() as cursor:
                for statement in (
                    item.strip()
                    for item in path.read_text(encoding="utf-8").split(";")
                    if item.strip()
                ):
                    cursor.execute(statement)
                cursor.execute(
                    "INSERT INTO atlas_schema_migrations (migration_name) VALUES (%s)",
                    (MIGRATION_NAME,),
                )
                applied.append(MIGRATION_NAME)
    return applied


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=os.environ.get("ATLAS_APP_DATABASE_URL"))
    args = parser.parse_args()
    if not args.database_url:
        parser.error("Set ATLAS_APP_DATABASE_URL or pass --database-url.")
    applied = apply_private_workspace_migration(args.database_url)
    print({"applied_migrations": applied, "status": "up_to_date"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
