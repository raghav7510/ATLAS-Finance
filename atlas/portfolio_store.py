"""Tenant-scoped PostgreSQL persistence for portfolio ledgers and saved research.

Requires migration 006 and a non-BYPASSRLS application database role. The caller
must pass the authenticated OIDC subject, never a user id supplied by a form.
"""
from __future__ import annotations

from collections import defaultdict, deque
from hashlib import sha256
import json
import math
import os
from typing import Any

import pandas as pd

from atlas.ledger import LedgerError, normalise_ledger


class PortfolioStoreError(RuntimeError):
    """Raised when private portfolio persistence is unavailable or inconsistent."""


def _json_value(value: Any) -> Any:
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value


def transaction_fingerprint(row: dict[str, Any]) -> str:
    """Stable fingerprint used to flag possible duplicate broker statement rows."""
    fields = {
        "date": pd.Timestamp(row["date"]).date().isoformat(),
        "action": str(row["action"]).upper(),
        "symbol": str(row.get("symbol") or "").strip().upper(),
        "quantity": None if pd.isna(row.get("quantity")) else format(float(row["quantity"]), ".8f"),
        "price": None if pd.isna(row.get("price")) else format(float(row["price"]), ".8f"),
        "fees": format(float(row.get("fees") or 0), ".8f"),
        "taxes": format(float(row.get("taxes") or 0), ".8f"),
        "amount": None if pd.isna(row.get("amount")) else format(float(row["amount"]), ".8f"),
    }
    payload = json.dumps(fields, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()


def _validate_identity(user_id: str, database_url: str | None) -> tuple[str, str]:
    subject = str(user_id or "").strip()
    dsn = database_url or os.environ.get("ATLAS_APP_DATABASE_URL")
    if not subject:
        raise PortfolioStoreError("An authenticated OIDC subject is required.")
    if not dsn:
        raise PortfolioStoreError("ATLAS_APP_DATABASE_URL is not configured.")
    if len(subject) > 512:
        raise PortfolioStoreError("Authenticated subject exceeds the supported length.")
    return subject, dsn


def _set_tenant(cursor, user_id: str) -> None:
    cursor.execute("SELECT set_config('atlas.user_id', %s, true)", (user_id,))


def persist_ledger_import(
    frame: pd.DataFrame,
    *,
    user_id: str,
    account_name: str,
    broker_name: str,
    file_sha256: str,
    database_url: str | None = None,
) -> dict[str, Any]:
    """Validate and persist a transaction ledger; possible duplicates are quarantined.

    Re-importing the same file hash is idempotent. Similar transactions from a
    different file are retained as review rows, not silently double-counted.
    """
    subject, dsn = _validate_identity(user_id, database_url)
    account = str(account_name or "").strip()
    broker = str(broker_name or "").strip()
    digest = str(file_sha256 or "").strip().lower()
    if not account or not broker:
        raise PortfolioStoreError("Account name and broker name are required.")
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise PortfolioStoreError("file_sha256 must be a 64-character SHA-256 hex digest.")
    clean = normalise_ledger(frame)
    source_rows: dict[str, deque[int]] = defaultdict(deque)
    for source_number in range(len(frame)):
        source_normalised = normalise_ledger(frame.iloc[[source_number]])
        source_fingerprint = transaction_fingerprint(source_normalised.iloc[0].to_dict())
        source_rows[source_fingerprint].append(source_number + 1)
    try:
        import psycopg
        from psycopg.types.json import Jsonb
    except ImportError as exc:
        raise PortfolioStoreError("Install psycopg[binary]>=3.2,<4.") from exc

    accepted = 0
    review = 0
    rejected = 0
    batch_id = None
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            _set_tenant(cursor, subject)
            cursor.execute(
                """
                INSERT INTO atlas_portfolio_accounts (user_id, account_name, broker_name)
                VALUES (%s, %s, %s)
                ON CONFLICT (user_id, account_name)
                DO UPDATE SET broker_name = EXCLUDED.broker_name, updated_at = NOW()
                RETURNING account_id
                """,
                (subject, account, broker),
            )
            account_id = cursor.fetchone()[0]
            statement_date = clean["date"].max().date()
            cursor.execute(
                """
                INSERT INTO atlas_portfolio_import_batches (
                    user_id, account_id, broker_name, file_sha256, statement_date,
                    row_count, import_status
                ) VALUES (%s, %s, %s, %s, %s, %s, 'accepted')
                ON CONFLICT (user_id, file_sha256) DO NOTHING
                RETURNING batch_id
                """,
                (subject, account_id, broker, digest, statement_date, len(clean)),
            )
            inserted = cursor.fetchone()
            if inserted is None:
                # The unique constraint serializes concurrent imports of the same
                # statement. Under READ COMMITTED, this follow-up query sees the
                # committed winner after ON CONFLICT has waited for it.
                cursor.execute(
                    """
                    SELECT batch_id, import_status, row_count, accepted_count, review_count, rejected_count
                    FROM atlas_portfolio_import_batches
                    WHERE user_id = %s AND file_sha256 = %s
                    """,
                    (subject, digest),
                )
                existing = cursor.fetchone()
                if existing is None:
                    raise PortfolioStoreError("Concurrent statement import conflicted but no committed batch was found.")
                return {
                    "status": "already_imported", "batch_id": str(existing[0]),
                    "import_status": existing[1], "row_count": existing[2],
                    "accepted_count": existing[3], "review_count": existing[4],
                    "rejected_count": existing[5],
                }
            batch_id = inserted[0]
            seen_in_file: dict[str, str] = {}
            for row in clean.to_dict("records"):
                fingerprint = transaction_fingerprint(row)
                if not source_rows[fingerprint]:
                    raise PortfolioStoreError("Could not map a normalized transaction back to its source statement row.")
                row_number = source_rows[fingerprint].popleft()
                raw_row = {key: _json_value(value) for key, value in row.items()}
                cursor.execute(
                    """
                    SELECT transaction_id
                    FROM atlas_portfolio_transactions
                    WHERE user_id = %s AND transaction_fingerprint = %s
                    ORDER BY created_at
                    LIMIT 1
                    """,
                    (subject, fingerprint),
                )
                prior = cursor.fetchone()
                duplicate_id = prior[0] if prior else seen_in_file.get(fingerprint)
                if duplicate_id:
                    status = "potential_duplicate"
                    issue = "An identical transaction fingerprint already exists; confirm whether this is a duplicate or a legitimate repeated fill."
                    review += 1
                else:
                    cursor.execute(
                        """
                        INSERT INTO atlas_portfolio_transactions (
                            user_id, account_id, batch_id, source_row_number,
                            transaction_date, action, symbol, quantity, price, fees,
                            taxes, amount, transaction_fingerprint, raw_row
                        ) VALUES (
                            %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s
                        ) RETURNING transaction_id
                        """,
                        (
                            subject, account_id, batch_id, row_number,
                            row["date"].date(), row["action"],
                            row["symbol"] or None,
                            None if pd.isna(row["quantity"]) else float(row["quantity"]),
                            None if pd.isna(row["price"]) else float(row["price"]),
                            float(row["fees"]), float(row["taxes"]),
                            None if pd.isna(row["amount"]) else float(row["amount"]),
                            fingerprint, Jsonb(raw_row),
                        ),
                    )
                    duplicate_id = cursor.fetchone()[0]
                    seen_in_file[fingerprint] = duplicate_id
                    status = "accepted"
                    issue = None
                    accepted += 1
                cursor.execute(
                    """
                    INSERT INTO atlas_portfolio_statement_rows (
                        user_id, batch_id, source_row_number, row_fingerprint,
                        raw_row, reconciliation_status, matched_transaction_id, issue
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                    """,
                    (
                        subject, batch_id, row_number, fingerprint, Jsonb(raw_row),
                        status, duplicate_id, issue,
                    ),
                )
            import_status = "review_required" if review or rejected else "accepted"
            cursor.execute(
                """
                UPDATE atlas_portfolio_import_batches
                SET accepted_count=%s, review_count=%s, rejected_count=%s, import_status=%s
                WHERE batch_id=%s AND user_id=%s
                """,
                (accepted, review, rejected, import_status, batch_id, subject),
            )
    return {
        "status": "imported", "batch_id": str(batch_id),
        "import_status": import_status, "row_count": len(clean),
        "accepted_count": accepted, "review_count": review, "rejected_count": rejected,
    }


def list_portfolio_accounts(*, user_id: str, database_url: str | None = None) -> pd.DataFrame:
    subject, dsn = _validate_identity(user_id, database_url)
    try:
        import psycopg
    except ImportError as exc:
        raise PortfolioStoreError("Install psycopg[binary]>=3.2,<4.") from exc
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            _set_tenant(cursor, subject)
            cursor.execute(
                """
                SELECT account_id, account_name, broker_name, base_currency, created_at, updated_at
                FROM atlas_portfolio_accounts
                WHERE user_id = %s ORDER BY account_name
                """,
                (subject,),
            )
            rows = cursor.fetchall()
            columns = [item.name for item in cursor.description]
    return pd.DataFrame(rows, columns=columns)


def save_watchlist(
    *, user_id: str, name: str, symbols: list[str], database_url: str | None = None,
) -> str:
    subject, dsn = _validate_identity(user_id, database_url)
    clean = list(dict.fromkeys(str(symbol).strip().upper() for symbol in symbols if str(symbol).strip()))
    if not name.strip() or not clean or len(clean) > 500:
        raise PortfolioStoreError("Watchlist needs a name and between 1 and 500 symbols.")
    try:
        import psycopg
        from psycopg.types.json import Jsonb
    except ImportError as exc:
        raise PortfolioStoreError("Install psycopg[binary]>=3.2,<4.") from exc
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            _set_tenant(cursor, subject)
            cursor.execute(
                """
                INSERT INTO atlas_saved_watchlists (user_id, name, symbols)
                VALUES (%s,%s,%s)
                ON CONFLICT (user_id, name)
                DO UPDATE SET symbols=EXCLUDED.symbols, updated_at=NOW()
                RETURNING watchlist_id
                """,
                (subject, name.strip(), Jsonb(clean)),
            )
            return str(cursor.fetchone()[0])


def save_scan(
    *, user_id: str, name: str, scan_type: str, configuration: dict,
    database_url: str | None = None,
) -> str:
    subject, dsn = _validate_identity(user_id, database_url)
    if not name.strip() or not scan_type.strip() or not isinstance(configuration, dict):
        raise PortfolioStoreError("Saved scan requires a name, type and JSON configuration.")
    try:
        import psycopg
        from psycopg.types.json import Jsonb
    except ImportError as exc:
        raise PortfolioStoreError("Install psycopg[binary]>=3.2,<4.") from exc
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            _set_tenant(cursor, subject)
            cursor.execute(
                """
                INSERT INTO atlas_saved_scans (user_id, name, scan_type, configuration)
                VALUES (%s,%s,%s,%s)
                ON CONFLICT (user_id, name)
                DO UPDATE SET scan_type=EXCLUDED.scan_type,
                              configuration=EXCLUDED.configuration, updated_at=NOW()
                RETURNING scan_id
                """,
                (subject, name.strip(), scan_type.strip(), Jsonb(configuration)),
            )
            return str(cursor.fetchone()[0])

def save_alert(
    *, user_id: str, name: str, alert_type: str, configuration: dict,
    database_url: str | None = None,
) -> str:
    subject, dsn = _validate_identity(user_id, database_url)
    if not name.strip() or not alert_type.strip() or not isinstance(configuration, dict):
        raise PortfolioStoreError("Alert requires a name, type and JSON configuration.")
    try:
        import psycopg
        from psycopg.types.json import Jsonb
    except ImportError as exc:
        raise PortfolioStoreError("Install psycopg[binary]>=3.2,<4.") from exc
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            _set_tenant(cursor, subject)
            cursor.execute(
                """
                INSERT INTO atlas_user_alerts (user_id, name, alert_type, configuration)
                VALUES (%s,%s,%s,%s)
                ON CONFLICT (user_id, name)
                DO UPDATE SET alert_type=EXCLUDED.alert_type,
                              configuration=EXCLUDED.configuration,
                              is_enabled=TRUE, updated_at=NOW()
                RETURNING alert_id
                """,
                (subject, name.strip(), alert_type.strip(), Jsonb(configuration)),
            )
            return str(cursor.fetchone()[0])


def save_research_note(
    *, user_id: str, symbol: str, title: str, note_body: str,
    tags: list[str] | None = None, database_url: str | None = None,
) -> str:
    subject, dsn = _validate_identity(user_id, database_url)
    ticker = str(symbol or "").strip().upper()
    if not ticker or not title.strip() or not note_body.strip():
        raise PortfolioStoreError("Research note requires a symbol, title and body.")
    clean_tags = list(dict.fromkeys(str(tag).strip() for tag in (tags or []) if str(tag).strip()))
    try:
        import psycopg
        from psycopg.types.json import Jsonb
    except ImportError as exc:
        raise PortfolioStoreError("Install psycopg[binary]>=3.2,<4.") from exc
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            _set_tenant(cursor, subject)
            cursor.execute(
                """
                INSERT INTO atlas_research_notes (user_id, symbol, title, note_body, tags)
                VALUES (%s,%s,%s,%s,%s)
                ON CONFLICT (user_id, symbol, title)
                DO UPDATE SET note_body=EXCLUDED.note_body,
                              tags=EXCLUDED.tags, updated_at=NOW()
                RETURNING note_id
                """,
                (subject, ticker, title.strip(), note_body, Jsonb(clean_tags)),
            )
            return str(cursor.fetchone()[0])

def _list_user_rows(
    *, user_id: str, table: str, columns: str, database_url: str | None = None,
) -> pd.DataFrame:
    allowed = {
        "atlas_portfolio_accounts",
        "atlas_saved_watchlists",
        "atlas_saved_scans",
        "atlas_user_alerts",
        "atlas_research_notes",
        "atlas_portfolio_import_batches",
        "atlas_portfolio_holdings_snapshots",
    }
    if table not in allowed:
        raise PortfolioStoreError("Unsupported private workspace table.")
    subject, dsn = _validate_identity(user_id, database_url)
    try:
        import psycopg
    except ImportError as exc:
        raise PortfolioStoreError("Install psycopg[binary]>=3.2,<4.") from exc
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            _set_tenant(cursor, subject)
            order_column = "created_at" if table == "atlas_portfolio_holdings_snapshots" else "updated_at"
            cursor.execute(
                f"SELECT {columns} FROM {table} WHERE user_id = %s ORDER BY {order_column} DESC NULLS LAST",
                (subject,),
            )
            rows = cursor.fetchall()
            names = [column.name for column in cursor.description]
    return pd.DataFrame(rows, columns=names)


def list_watchlists(*, user_id: str, database_url: str | None = None) -> pd.DataFrame:
    return _list_user_rows(
        user_id=user_id, table="atlas_saved_watchlists",
        columns="watchlist_id, name, symbols, created_at, updated_at",
        database_url=database_url,
    )


def list_saved_scans(*, user_id: str, database_url: str | None = None) -> pd.DataFrame:
    return _list_user_rows(
        user_id=user_id, table="atlas_saved_scans",
        columns="scan_id, name, scan_type, configuration, created_at, updated_at",
        database_url=database_url,
    )


def list_alerts(*, user_id: str, database_url: str | None = None) -> pd.DataFrame:
    return _list_user_rows(
        user_id=user_id, table="atlas_user_alerts",
        columns="alert_id, name, alert_type, configuration, is_enabled, last_evaluated_at, last_triggered_at, created_at, updated_at",
        database_url=database_url,
    )


def list_research_notes(*, user_id: str, database_url: str | None = None) -> pd.DataFrame:
    return _list_user_rows(
        user_id=user_id, table="atlas_research_notes",
        columns="note_id, symbol, title, note_body, tags, created_at, updated_at",
        database_url=database_url,
    )

def record_alert_evaluation(
    *, user_id: str, alert_id: str, triggered: bool,
    database_url: str | None = None,
) -> None:
    subject, dsn = _validate_identity(user_id, database_url)
    from uuid import UUID
    try:
        alert_uuid = UUID(str(alert_id))
        import psycopg
    except (ValueError, TypeError) as exc:
        raise PortfolioStoreError("alert_id must be a valid UUID.") from exc
    except ImportError as exc:
        raise PortfolioStoreError("Install psycopg[binary]>=3.2,<4.") from exc
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            _set_tenant(cursor, subject)
            cursor.execute(
                """
                UPDATE atlas_user_alerts
                SET last_evaluated_at=NOW(),
                    last_triggered_at=CASE WHEN %s THEN NOW() ELSE last_triggered_at END,
                    updated_at=NOW()
                WHERE user_id=%s AND alert_id=%s AND is_enabled=TRUE
                """,
                (bool(triggered), subject, alert_uuid),
            )
            if cursor.rowcount != 1:
                raise PortfolioStoreError("Alert was not found, is disabled, or is not owned by this user.")

def load_verified_nse_corporate_actions(
    *, isins: list[str], database_url: str | None = None,
) -> pd.DataFrame:
    """Load only explicit, identity-resolved events from the official NSE RSS store.

    This is a conservative development integration, not a completeness claim:
    the NSE RSS is a rolling discovery feed and BSE/issuer sources may disclose
    additional events. The database role needs SELECT on the corporate-action
    observation and candidate tables.
    """
    clean_isins = list(dict.fromkeys(
        str(isin).strip().upper() for isin in isins if str(isin).strip()
    ))
    columns = [
        "event_id", "isin", "ex_date", "event_type", "value", "value_unit",
        "verification_status", "source_authority", "source_url", "raw_purpose",
    ]
    if not clean_isins:
        return pd.DataFrame(columns=columns)
    dsn = (
        database_url
        or os.environ.get("ATLAS_CORPORATE_ACTIONS_DATABASE_URL")
        or os.environ.get("ATLAS_APP_DATABASE_URL")
    )
    if not dsn:
        raise PortfolioStoreError("ATLAS_CORPORATE_ACTIONS_DATABASE_URL is not configured.")
    try:
        import psycopg
    except ImportError as exc:
        raise PortfolioStoreError("Install psycopg[binary]>=3.2,<4.") from exc
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    c.observation_id AS event_id,
                    c.isin,
                    c.ex_date,
                    c.event_type,
                    c.value,
                    c.value_unit,
                    'verified'::TEXT AS verification_status,
                    'NSE'::TEXT AS source_authority,
                    o.source_url,
                    c.raw_purpose
                FROM nse_corporate_action_event_candidates c
                JOIN nse_corporate_action_observations o
                  ON o.observation_id = c.observation_id
                WHERE c.isin = ANY(%s)
                  AND c.ex_date IS NOT NULL
                  AND c.ex_date <= CURRENT_DATE
                  AND c.normalization_status = 'normalized'
                  AND c.identity_status IN (
                      'resolved_exact_name_series',
                      'resolved_exact_name_unique_master'
                  )
                  AND c.event_type IN (
                      'dividend','stock_split','bonus_issue','share_consolidation'
                  )
                  AND o.source_url = 'https://nsearchives.nseindia.com/content/RSS/Corporate_action.xml'
                ORDER BY c.ex_date, c.observation_id
                """,
                (clean_isins,),
            )
            rows = cursor.fetchall()
    return pd.DataFrame(rows, columns=columns)

def persist_holdings_snapshot(
    holdings: pd.DataFrame,
    *,
    user_id: str,
    account_name: str,
    broker_name: str,
    file_sha256: str,
    as_of_date: str | None = None,
    validation_issues: list[str] | None = None,
    database_url: str | None = None,
) -> dict[str, str]:
    """Persist a validated broker holdings snapshot once per uploaded file."""
    subject, dsn = _validate_identity(user_id, database_url)
    if not isinstance(holdings, pd.DataFrame) or not {"Symbol", "Quantity"}.issubset(holdings.columns):
        raise PortfolioStoreError("Holdings snapshot requires Symbol and Quantity columns.")
    account = str(account_name or "").strip()
    broker = str(broker_name or "").strip()
    digest = str(file_sha256 or "").strip().lower()
    if not account or not broker:
        raise PortfolioStoreError("Account name and broker name are required.")
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise PortfolioStoreError("file_sha256 must be a 64-character SHA-256 hex digest.")
    clean = holdings.copy()
    clean["Symbol"] = clean["Symbol"].astype("string").str.strip().str.upper()
    clean["Quantity"] = pd.to_numeric(clean["Quantity"], errors="coerce")
    if clean[["Symbol", "Quantity"]].isna().any().any() or clean["Symbol"].eq("").any():
        raise PortfolioStoreError("Holdings snapshot contains missing symbols or quantities.")
    if (~clean["Quantity"].map(lambda value: pd.notna(value) and math.isfinite(float(value)) and float(value) > 0)).any():
        raise PortfolioStoreError("Holdings quantities must be positive and finite.")
    for column in clean.columns:
        if pd.api.types.is_numeric_dtype(clean[column]):
            values = pd.to_numeric(clean[column], errors="coerce").dropna()
            if not values.map(lambda value: math.isfinite(float(value))).all():
                raise PortfolioStoreError(f"Holdings column {column} contains non-finite values.")
    if not clean["Symbol"].is_unique:
        raise PortfolioStoreError("Holdings snapshot must be consolidated to one row per symbol.")
    records = [
        {str(key): _json_value(value) for key, value in row.items()}
        for row in clean.to_dict("records")
    ]
    snapshot_date = pd.Timestamp(as_of_date).date() if as_of_date else pd.Timestamp.now(tz="Asia/Kolkata").date()
    try:
        import psycopg
        from psycopg.types.json import Jsonb
    except ImportError as exc:
        raise PortfolioStoreError("Install psycopg[binary]>=3.2,<4.") from exc
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            _set_tenant(cursor, subject)
            cursor.execute(
                """
                INSERT INTO atlas_portfolio_accounts (user_id, account_name, broker_name)
                VALUES (%s,%s,%s)
                ON CONFLICT (user_id, account_name)
                DO UPDATE SET broker_name=EXCLUDED.broker_name, updated_at=NOW()
                RETURNING account_id
                """,
                (subject, account, broker),
            )
            account_id = cursor.fetchone()[0]
            cursor.execute(
                """
                INSERT INTO atlas_portfolio_holdings_snapshots (
                    user_id, account_id, broker_name, file_sha256, as_of_date,
                    holdings, validation_issues
                ) VALUES (%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (user_id, file_sha256) DO NOTHING
                RETURNING snapshot_id
                """,
                (
                    subject, account_id, broker, digest, snapshot_date,
                    Jsonb(records), Jsonb(validation_issues or []),
                ),
            )
            inserted = cursor.fetchone()
            if inserted:
                return {"status": "saved", "snapshot_id": str(inserted[0])}
            cursor.execute(
                """
                SELECT snapshot_id FROM atlas_portfolio_holdings_snapshots
                WHERE user_id=%s AND file_sha256=%s
                """,
                (subject, digest),
            )
            return {"status": "already_saved", "snapshot_id": str(cursor.fetchone()[0])}


def list_holdings_snapshots(*, user_id: str, database_url: str | None = None) -> pd.DataFrame:
    return _list_user_rows(
        user_id=user_id, table="atlas_portfolio_holdings_snapshots",
        columns="snapshot_id, account_id, broker_name, file_sha256, as_of_date, holdings, validation_issues, created_at",
        database_url=database_url,
    )

def list_statement_rows(
    *, user_id: str, batch_id: str, database_url: str | None = None,
) -> pd.DataFrame:
    subject, dsn = _validate_identity(user_id, database_url)
    from uuid import UUID
    try:
        batch_uuid = UUID(str(batch_id))
        import psycopg
    except (ValueError, TypeError) as exc:
        raise PortfolioStoreError("batch_id must be a valid UUID.") from exc
    except ImportError as exc:
        raise PortfolioStoreError("Install psycopg[binary]>=3.2,<4.") from exc
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            _set_tenant(cursor, subject)
            cursor.execute(
                """
                SELECT source_row_number, reconciliation_status,
                       matched_transaction_id, issue, raw_row
                FROM atlas_portfolio_statement_rows
                WHERE user_id=%s AND batch_id=%s
                ORDER BY source_row_number
                """,
                (subject, batch_uuid),
            )
            rows = cursor.fetchall()
            names = [column.name for column in cursor.description]
    return pd.DataFrame(rows, columns=names)

def delete_user_workspace(
    *, user_id: str, database_url: str | None = None,
) -> dict[str, int]:
    """Delete the authenticated user's private workspace under tenant RLS."""
    subject, dsn = _validate_identity(user_id, database_url)
    try:
        import psycopg
    except ImportError as exc:
        raise PortfolioStoreError("Install psycopg[binary]>=3.2,<4.") from exc
    deleted: dict[str, int] = {}
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            _set_tenant(cursor, subject)
            for table in (
                "atlas_saved_watchlists",
                "atlas_saved_scans",
                "atlas_user_alerts",
                "atlas_research_notes",
            ):
                cursor.execute(f"DELETE FROM {table} WHERE user_id=%s", (subject,))
                deleted[table] = cursor.rowcount
            cursor.execute(
                "DELETE FROM atlas_portfolio_accounts WHERE user_id=%s",
                (subject,),
            )
            deleted["atlas_portfolio_accounts"] = cursor.rowcount
    return deleted
