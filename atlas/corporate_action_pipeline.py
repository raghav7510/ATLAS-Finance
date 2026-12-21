"""Database-backed bridge from persisted NSE events to provider reconciliation."""
from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

import pandas as pd

from atlas.corporate_action_reconciliation import reconcile_corporate_action_events


EXCHANGE_EVENT_COLUMNS = [
    "isin", "ex_date", "event_type", "value", "source_url",
    "source_record_id", "raw_description",
]


def load_persisted_nse_corporate_action_events(
    database_url: str | None = None,
    *,
    start_date: str | None = None,
    end_date: str | None = None,
) -> pd.DataFrame:
    """Load only normalized, identity-resolved NSE candidates from PostgreSQL."""
    dsn = database_url or os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL is required.")
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError("Install psycopg[binary]>=3.2,<4 to load corporate actions.") from exc

    query = """
        SELECT
            candidate.isin,
            candidate.ex_date,
            candidate.event_type,
            candidate.value,
            COALESCE(NULLIF(observation.item_link, ''), observation.source_url) AS source_url,
            candidate.observation_id AS source_record_id,
            observation.description AS raw_description
        FROM nse_corporate_action_event_candidates AS candidate
        JOIN nse_corporate_action_observations AS observation
          ON observation.observation_id = candidate.observation_id
        WHERE candidate.identity_status IN (
            'resolved_exact_name_series',
            'resolved_exact_name_unique_master'
        )
          AND candidate.normalization_status = 'normalized'
          AND candidate.isin IS NOT NULL
          AND candidate.ex_date IS NOT NULL
          AND candidate.value IS NOT NULL
          AND (%s::date IS NULL OR candidate.ex_date >= %s::date)
          AND (%s::date IS NULL OR candidate.ex_date <= %s::date)
        ORDER BY candidate.ex_date, candidate.isin, candidate.event_type
    """
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, (start_date, start_date, end_date, end_date))
            rows = cursor.fetchall()
    return pd.DataFrame(rows, columns=EXCHANGE_EVENT_COLUMNS)


def load_latest_nse_symbol_isin_map(database_url: str | None = None) -> dict[str, str]:
    """Load unambiguous current symbol-to-ISIN mappings from the latest master snapshot."""
    dsn = database_url or os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL is required.")
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError("Install psycopg[binary]>=3.2,<4 to load the security master.") from exc

    query = """
        SELECT instrument.symbol, MIN(instrument.isin) AS isin
        FROM nse_security_master_instruments AS instrument
        JOIN (
            SELECT payload_sha256
            FROM nse_security_master_snapshots
            ORDER BY last_seen_at DESC
            LIMIT 1
        ) AS latest
          ON latest.payload_sha256 = instrument.payload_sha256
        GROUP BY instrument.symbol
        HAVING COUNT(DISTINCT instrument.isin) = 1
        ORDER BY instrument.symbol
    """
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            cursor.execute(query)
            return {str(symbol): str(isin) for symbol, isin in cursor.fetchall()}


def reconcile_persisted_nse_corporate_actions(
    provider_events: pd.DataFrame,
    symbol_to_isin: Mapping[str, str] | None = None,
    database_url: str | None = None,
    *,
    dividend_tolerance: float = 0.01,
    split_tolerance: float = 1e-8,
    start_date: str | None = None,
    end_date: str | None = None,
) -> pd.DataFrame:
    """Reconcile provider events against durable NSE observations by ISIN/date/type."""
    exchange_events = load_persisted_nse_corporate_action_events(
        database_url, start_date=start_date, end_date=end_date
    )
    mapping = symbol_to_isin if symbol_to_isin is not None else load_latest_nse_symbol_isin_map(database_url)
    return reconcile_corporate_action_events(
        exchange_events,
        provider_events,
        mapping,
        dividend_tolerance=dividend_tolerance,
        split_tolerance=split_tolerance,
    )
