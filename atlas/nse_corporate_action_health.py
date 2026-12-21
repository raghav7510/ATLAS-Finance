"""Read-only operational health summary for the NSE corporate-actions pipeline."""
from __future__ import annotations

from datetime import datetime, timezone
import os
from typing import Any


HEALTH_SQL = """
WITH latest_run AS (
    SELECT retrieved_at, payload_sha256, item_count, http_status
    FROM nse_corporate_action_ingestion_runs
    ORDER BY retrieved_at DESC
    LIMIT 1
),
latest_master AS (
    SELECT last_seen_at AS retrieved_at, payload_sha256, row_count
    FROM nse_security_master_snapshots
    ORDER BY last_seen_at DESC
    LIMIT 1
),
latest_reconciliation AS (
    SELECT completed_at, provider_name, status_counts, provider_event_count, result_count
    FROM nse_corporate_action_reconciliation_runs
    ORDER BY completed_at DESC
    LIMIT 1
),
candidate_health AS (
    SELECT
        COUNT(*)::INTEGER AS candidates,
        COUNT(*) FILTER (
            WHERE identity_status IN (
                'resolved_exact_name_series',
                'resolved_exact_name_unique_master'
            )
        )::INTEGER AS resolved,
        COUNT(*) FILTER (
            WHERE identity_status = 'ambiguous_multiple_master_rows'
        )::INTEGER AS ambiguous,
        COUNT(*) FILTER (
            WHERE identity_status NOT IN (
                'resolved_exact_name_series',
                'resolved_exact_name_unique_master'
            )
            AND identity_status <> 'ambiguous_multiple_master_rows'
        )::INTEGER AS unresolved,
        COUNT(*) FILTER (
            WHERE normalization_status = 'manual_review'
        )::INTEGER AS manual_review
    FROM nse_corporate_action_event_candidates
)
SELECT
    latest_run.retrieved_at AS latest_ingestion_at,
    latest_run.payload_sha256 AS latest_rss_sha256,
    latest_run.item_count AS latest_feed_item_count,
    latest_run.http_status AS latest_http_status,
    latest_master.retrieved_at AS latest_master_at,
    latest_master.payload_sha256 AS latest_master_sha256,
    latest_master.row_count AS latest_master_row_count,
    latest_reconciliation.completed_at AS latest_reconciliation_at,
    latest_reconciliation.provider_name AS latest_reconciliation_provider,
    latest_reconciliation.status_counts AS latest_reconciliation_status_counts,
    latest_reconciliation.provider_event_count AS latest_reconciliation_provider_event_count,
    latest_reconciliation.result_count AS latest_reconciliation_result_count,
    candidate_health.candidates,
    candidate_health.resolved,
    candidate_health.ambiguous,
    candidate_health.unresolved,
    candidate_health.manual_review,
    (SELECT COUNT(*)::INTEGER FROM nse_corporate_action_ingestion_runs) AS ingestion_runs,
    (SELECT COUNT(*)::INTEGER FROM nse_corporate_action_observations) AS observations,
    (SELECT COUNT(*)::INTEGER FROM nse_security_master_snapshots) AS master_snapshots,
    (SELECT COUNT(*)::INTEGER FROM nse_corporate_action_reconciliation_runs) AS reconciliation_runs
FROM candidate_health
LEFT JOIN latest_run ON TRUE
LEFT JOIN latest_master ON TRUE
LEFT JOIN latest_reconciliation ON TRUE
"""


def get_nse_corporate_action_health(
    database_url: str | None = None,
    *,
    max_ingestion_age_minutes: int = 60,
    max_master_age_minutes: int = 60,
    max_reconciliation_age_hours: int = 36,
) -> dict[str, Any]:
    """Return freshness and identity-quality metrics without changing the database."""
    _validate_thresholds(
        max_ingestion_age_minutes,
        max_master_age_minutes,
        max_reconciliation_age_hours,
    )
    dsn = database_url or os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL is required.")
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError("Install psycopg[binary]>=3.2,<4 to inspect database health.") from exc

    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            cursor.execute(HEALTH_SQL)
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError("Health query returned no row.")
            columns = [column.name for column in cursor.description]
    data = dict(zip(columns, row, strict=True))
    return derive_nse_corporate_action_health(
        data,
        max_ingestion_age_minutes=max_ingestion_age_minutes,
        max_master_age_minutes=max_master_age_minutes,
        max_reconciliation_age_hours=max_reconciliation_age_hours,
    )


def _validate_thresholds(
    max_ingestion_age_minutes: int,
    max_master_age_minutes: int,
    max_reconciliation_age_hours: int,
) -> None:
    if not isinstance(max_ingestion_age_minutes, int) or isinstance(max_ingestion_age_minutes, bool) or max_ingestion_age_minutes <= 0:
        raise ValueError("max_ingestion_age_minutes must be a positive integer.")
    if not isinstance(max_master_age_minutes, int) or isinstance(max_master_age_minutes, bool) or max_master_age_minutes <= 0:
        raise ValueError("max_master_age_minutes must be a positive integer.")
    if not isinstance(max_reconciliation_age_hours, int) or isinstance(max_reconciliation_age_hours, bool) or max_reconciliation_age_hours <= 0:
        raise ValueError("max_reconciliation_age_hours must be a positive integer.")


def derive_nse_corporate_action_health(
    data: dict[str, Any],
    *,
    max_ingestion_age_minutes: int = 60,
    max_master_age_minutes: int = 60,
    max_reconciliation_age_hours: int = 36,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Derive health labels from one database snapshot; exposed for unit testing."""
    _validate_thresholds(
        max_ingestion_age_minutes,
        max_master_age_minutes,
        max_reconciliation_age_hours,
    )
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware.")

    latest_ingestion = data.get("latest_ingestion_at")
    latest_master = data.get("latest_master_at")
    latest_reconciliation = data.get("latest_reconciliation_at")
    ingestion_age = (
        max(0.0, (now - latest_ingestion.astimezone(timezone.utc)).total_seconds() / 60)
        if latest_ingestion else None
    )
    master_age = (
        max(0.0, (now - latest_master.astimezone(timezone.utc)).total_seconds() / 60)
        if latest_master else None
    )
    reconciliation_age = (
        max(0.0, (now - latest_reconciliation.astimezone(timezone.utc)).total_seconds() / 3600)
        if latest_reconciliation else None
    )
    candidate_count = int(data.get("candidates") or 0)
    resolved_count = int(data.get("resolved") or 0)
    result = dict(data)
    result.update(
        evaluated_at=now.isoformat(),
        ingestion_age_minutes=round(ingestion_age, 2) if ingestion_age is not None else None,
        master_age_minutes=round(master_age, 2) if master_age is not None else None,
        reconciliation_age_hours=(
            round(reconciliation_age, 2) if reconciliation_age is not None else None
        ),
        identity_resolution_pct=(
            round(resolved_count / candidate_count * 100, 2) if candidate_count else None
        ),
        ingestion_status=(
            "never_run" if ingestion_age is None
            else "fresh" if ingestion_age <= max_ingestion_age_minutes
            else "stale"
        ),
        master_status=(
            "never_seen" if master_age is None
            else "fresh" if master_age <= max_master_age_minutes
            else "stale"
        ),
        reconciliation_status=(
            "never_run" if reconciliation_age is None
            else "fresh" if reconciliation_age <= max_reconciliation_age_hours
            else "stale"
        ),
        identity_status=(
            "no_candidates" if candidate_count == 0
            else "all_resolved" if resolved_count == candidate_count
            else "review_required"
        ),
    )
    return result
