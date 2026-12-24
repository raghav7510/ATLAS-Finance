"""Database-backed NSE event loading, Yahoo cross-checking and reconciliation."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from typing import Any

import pandas as pd

from atlas.corporate_action_reconciliation import reconcile_corporate_action_events


EXCHANGE_EVENT_COLUMNS = [
    "isin", "symbol", "ex_date", "event_type", "value", "source_url",
    "source_record_id", "raw_description",
]
PROVIDER_EVENT_COLUMNS = [
    "symbol", "date", "event_type", "value", "provider", "retrieved_at",
    "actual_ticker", "value_unit", "provider_as_of", "data_status",
    "is_exchange_authorised", "provenance_notes",
]


def _dsn(database_url: str | None) -> str:
    value = database_url or os.environ.get("DATABASE_URL")
    if not value:
        raise RuntimeError("DATABASE_URL is required.")
    return value


def load_persisted_nse_corporate_action_events(
    database_url: str | None = None,
    *,
    start_date: str | None = None,
    end_date: str | None = None,
) -> pd.DataFrame:
    """Load only normalized, identity-resolved NSE candidates from PostgreSQL."""
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError("Install psycopg[binary]>=3.2,<4 to load corporate actions.") from exc

    query = """
        SELECT DISTINCT ON (
            candidate.isin,
            candidate.ex_date,
            candidate.event_type,
            candidate.value_unit,
            candidate.value,
            candidate.raw_purpose
        )
            candidate.isin,
            candidate.symbol,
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
        ORDER BY
            candidate.isin,
            candidate.ex_date,
            candidate.event_type,
            candidate.value_unit,
            candidate.value,
            candidate.raw_purpose,
            observation.last_seen_at DESC,
            candidate.observation_id DESC
    """
    with psycopg.connect(_dsn(database_url), connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, (start_date, start_date, end_date, end_date))
            rows = cursor.fetchall()
    return pd.DataFrame(rows, columns=EXCHANGE_EVENT_COLUMNS)


def load_latest_nse_symbol_isin_map(database_url: str | None = None) -> dict[str, str]:
    """Load unambiguous current symbol-to-ISIN mappings from the latest master snapshot."""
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
    with psycopg.connect(_dsn(database_url), connect_timeout=15) as connection:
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
    mapping = (
        symbol_to_isin
        if symbol_to_isin is not None
        else load_latest_nse_symbol_isin_map(database_url)
    )
    return reconcile_corporate_action_events(
        exchange_events,
        provider_events,
        mapping,
        dividend_tolerance=dividend_tolerance,
        split_tolerance=split_tolerance,
    )


def fetch_yahoo_provider_events(
    symbols: list[str],
    *,
    period: str = "5y",
    start_date: str | None = None,
    end_date: str | None = None,
    provider=None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fetch Yahoo-reported dividends/splits for selected NSE symbols.

    Missing corporate-action columns are classified as unknown coverage, not
    as an empty event history. Symbols with request failures are returned in
    the coverage frame and are excluded from exchange-only comparisons.
    """
    from atlas.instrument_mapping import fetch_mapped_history
    from atlas.market_data import YahooFinanceProvider, corporate_action_events

    client = provider or YahooFinanceProvider()
    requested = list(dict.fromkeys(str(symbol).strip().upper() for symbol in symbols if str(symbol).strip()))
    event_rows: list[dict[str, Any]] = []
    coverage_rows: list[dict[str, Any]] = []
    lower = pd.Timestamp(start_date).date() if start_date else None
    upper = pd.Timestamp(end_date).date() if end_date else None

    for symbol in requested:
        try:
            history = fetch_mapped_history(client, symbol, period=period, interval="1d")
            actions = corporate_action_events(history.frame)
            retrieved_at = history.provenance.retrieved_at
            for event in actions.to_dict("records"):
                stamp = pd.Timestamp(event["date"])
                if stamp.tzinfo is not None:
                    stamp = stamp.tz_convert("Asia/Kolkata")
                event_date = stamp.date()
                if lower and event_date < lower:
                    continue
                if upper and event_date > upper:
                    continue
                event_type = str(event["event_type"])
                event_rows.append({
                    "symbol": symbol,
                    "date": event_date.isoformat(),
                    "event_type": event_type,
                    "value": float(event["value"]),
                    "provider": "yfinance",
                    "retrieved_at": retrieved_at,
                    "actual_ticker": history.symbol,
                    "provider_as_of": history.provenance.as_of,
                    "data_status": history.provenance.data_status,
                    "is_exchange_authorised": history.provenance.is_exchange_authorised,
                    "provenance_notes": history.provenance.notes,
                    "value_unit": (
                        "INR_PER_SHARE" if event_type == "dividend"
                        else "NEW_SHARES_PER_OLD_SHARE"
                    ),
                })
            coverage_rows.append({
                "symbol": symbol,
                "status": "available",
                "actual_ticker": history.symbol,
                "retrieved_at": retrieved_at,
                "event_count": sum(row["symbol"] == symbol for row in event_rows),
                "error": None,
            })
        except Exception as exc:
            coverage_rows.append({
                "symbol": symbol,
                "status": "unavailable",
                "actual_ticker": None,
                "retrieved_at": None,
                "event_count": 0,
                "error": f"{type(exc).__name__}: {exc}",
            })

    return (
        pd.DataFrame(event_rows, columns=PROVIDER_EVENT_COLUMNS),
        pd.DataFrame(coverage_rows, columns=[
            "symbol", "status", "actual_ticker", "retrieved_at", "event_count", "error"
        ]),
    )


def persist_corporate_action_reconciliation_run(
    *,
    started_at: datetime,
    completed_at: datetime,
    exchange_events: pd.DataFrame,
    provider_events: pd.DataFrame,
    provider_coverage: pd.DataFrame,
    results: pd.DataFrame,
    database_url: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> str:
    """Persist provider observations, coverage and reconciliation results atomically."""
    try:
        import psycopg
        from psycopg.types.json import Jsonb
    except ImportError as exc:
        raise RuntimeError("Install psycopg[binary]>=3.2,<4 to persist reconciliation.") from exc

    if started_at.tzinfo is None or completed_at.tzinfo is None:
        raise ValueError("Reconciliation timestamps must be timezone-aware.")
    run_id = sha256(
        f"yfinance|{started_at.astimezone(timezone.utc).isoformat()}|{completed_at.astimezone(timezone.utc).isoformat()}".encode()
    ).hexdigest()
    statuses = (
        results["status"].value_counts(dropna=False).to_dict()
        if not results.empty and "status" in results.columns else {}
    )
    provider_json = json.loads(provider_events.to_json(orient="records", date_format="iso"))
    coverage_json = json.loads(provider_coverage.to_json(orient="records", date_format="iso"))
    results_json = json.loads(results.to_json(orient="records", date_format="iso"))
    query = """
        INSERT INTO nse_corporate_action_reconciliation_runs (
            run_id, provider_name, started_at, completed_at,
            window_start, window_end, exchange_event_count, provider_event_count,
            result_count, status_counts, provider_coverage, provider_observations, results
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (run_id) DO NOTHING
    """
    with psycopg.connect(_dsn(database_url), connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM atlas_schema_migrations WHERE migration_name = %s",
                ("005_nse_corporate_action_reconciliation.sql",),
            )
            if cursor.fetchone() is None:
                raise RuntimeError(
                    "Reconciliation schema migration 005 is not installed. "
                    "Run python -m scripts.migrate_nse_corporate_actions first."
                )
            cursor.execute(query, (
                run_id, "yfinance", started_at, completed_at,
                start_date, end_date, len(exchange_events), len(provider_events),
                len(results), Jsonb({str(key): int(value) for key, value in statuses.items()}),
                Jsonb(coverage_json), Jsonb(provider_json), Jsonb(results_json),
            ))
    return run_id


def run_yahoo_nse_corporate_action_reconciliation(
    database_url: str | None = None,
    *,
    lookback_days: int = 365,
    period: str = "5y",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Fetch provider actions for resolved NSE candidates, reconcile and persist the run."""
    if not isinstance(lookback_days, int) or isinstance(lookback_days, bool) or lookback_days < 1:
        raise ValueError("lookback_days must be a positive integer.")
    started = now or datetime.now(timezone.utc)
    if started.tzinfo is None:
        raise ValueError("now must be timezone-aware.")
    local_today = pd.Timestamp(started).tz_convert("Asia/Kolkata").date()
    start_date = (local_today - timedelta(days=lookback_days)).isoformat()
    end_date = local_today.isoformat()

    exchange = load_persisted_nse_corporate_action_events(
        database_url, start_date=start_date, end_date=end_date
    )
    mapping = load_latest_nse_symbol_isin_map(database_url)
    symbols = exchange["symbol"].dropna().astype(str).str.upper().unique().tolist() if not exchange.empty else []
    provider_events, coverage = fetch_yahoo_provider_events(
        symbols, period=period, start_date=start_date, end_date=end_date
    )
    available_symbols = set(
        coverage.loc[coverage["status"].eq("available"), "symbol"].astype(str).str.upper()
    ) if not coverage.empty else set()
    comparable_exchange = exchange.loc[
        exchange["symbol"].astype(str).str.upper().isin(available_symbols)
    ].copy() if not exchange.empty else exchange.copy()
    results = reconcile_corporate_action_events(
        comparable_exchange,
        provider_events,
        mapping,
    )
    completed = datetime.now(timezone.utc)
    run_id = persist_corporate_action_reconciliation_run(
        started_at=started,
        completed_at=completed,
        exchange_events=comparable_exchange,
        provider_events=provider_events,
        provider_coverage=coverage,
        results=results,
        database_url=database_url,
        start_date=start_date,
        end_date=end_date,
    )
    status_counts = (
        {str(key): int(value) for key, value in results["status"].value_counts().items()}
        if not results.empty else {}
    )
    available_count = int(coverage["status"].eq("available").sum()) if not coverage.empty else 0
    unavailable_count = int(coverage["status"].eq("unavailable").sum()) if not coverage.empty else 0
    coverage_status = (
        "no_candidates" if coverage.empty
        else "unavailable" if available_count == 0
        else "partial" if unavailable_count > 0
        else "complete"
    )
    return {
        "run_id": run_id,
        "provider": "yfinance",
        "started_at": started.isoformat(),
        "completed_at": completed.isoformat(),
        "window_start": start_date,
        "window_end": end_date,
        "exchange_events_compared": len(comparable_exchange),
        "provider_events_observed": len(provider_events),
        "provider_symbols_available": available_count,
        "provider_symbols_unavailable": unavailable_count,
        "provider_coverage_status": coverage_status,
        "result_count": len(results),
        "status_counts": status_counts,
        "provider_coverage": json.loads(coverage.to_json(orient="records")),
        "results": json.loads(results.to_json(orient="records", date_format="iso")),
        "limitations": [
            "Yahoo Finance is third-party data and is not exchange-authorized or guaranteed complete.",
            "Only symbols with normalized, identity-resolved NSE events are queried; this is not a full-universe provider event scan.",
            "A provider fetch failure is excluded from exchange-only comparison and retained as unavailable coverage.",
            "Yahoo stock-split actions may not distinguish a split from a bonus issue; treat those rows as cross-check evidence, not definitive event classification.",
            "Future ex-dates are excluded because Yahoo historical action series may not publish them before the event date.",
        ],
    }
