from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import os

import pandas as pd
import pytest

from atlas.corporate_action_pipeline import (
    fetch_yahoo_provider_events,
    persist_corporate_action_reconciliation_run,
    run_yahoo_nse_corporate_action_reconciliation,
)
from atlas.corporate_action_reconciliation import reconcile_corporate_action_events
from atlas.market_data import DataProvenance, PriceHistory
from atlas.nse_corporate_action_store import persist_nse_rss_observations
from scripts.migrate_nse_corporate_actions import apply_migrations


@pytest.fixture
def database_url():
    value = os.environ.get("ATLAS_TEST_DATABASE_URL")
    if not value:
        pytest.skip("ATLAS_TEST_DATABASE_URL is not configured.")
    pytest.importorskip("psycopg")
    apply_migrations(value)
    import psycopg
    with psycopg.connect(value) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                TRUNCATE nse_corporate_action_reconciliation_runs,
                         nse_corporate_action_event_candidates,
                         nse_corporate_action_observations,
                         nse_corporate_action_ingestion_runs,
                         nse_security_master_instruments,
                         nse_security_master_snapshots
                CASCADE
                """
            )
    return value


def seed_nse_dividend(database_url):
    raw = b"<rss>pipeline-test</rss>"
    master_payload = b"pipeline-master-snapshot"
    master = pd.DataFrame([{
        "company_name": "Alpha Industries Limited",
        "symbol": "ALPHA",
        "series": "EQ",
        "isin": "INE000A01011",
    }])
    item = {
        "guid": "https://nse.example/item/pipeline-test",
        "title": "Alpha Industries Limited - Ex-Date: 22-Dec-2026",
        "description": "SERIES:EQ | PURPOSE:INTERIM DIVIDEND - RS 5 PER SHARE",
        "link": "https://nse.example/item/pipeline-test",
        "pub_date_raw": "Tue, 22 Dec 2026 10:00:00 +0530",
        "published_at_utc": "2026-12-22T04:30:00+00:00",
        "published_at_local_unqualified": None,
        "published_at_parse_status": "timezone_aware",
        "company_name": "Alpha Industries Limited",
        "ex_date": "2026-12-22",
        "title_parse_status": "parsed",
        "source_fields": {"series": "EQ", "purpose": "INTERIM DIVIDEND - RS 5 PER SHARE"},
    }
    parsed = {
        "source_url": "https://nse.example/rss",
        "retrieved_at": "2026-12-22T10:05:00+05:30",
        "payload_sha256": sha256(raw).hexdigest(),
        "payload_bytes": len(raw),
        "item_count": 1,
        "items": [item],
        "channel": {"title": "NSE test feed"},
    }
    master_metadata = {
        "source_url": "https://nse.example/master.csv",
        "retrieved_at": "2026-12-22T10:05:00+05:30",
        "payload_sha256": sha256(master_payload).hexdigest(),
        "payload_bytes": len(master_payload),
        "row_count": 1,
    }
    persist_nse_rss_observations(
        parsed,
        raw,
        {"status_code": 200, "content_type": "application/xml"},
        security_master=master,
        security_master_metadata=master_metadata,
        security_master_raw_payload=master_payload,
        database_url=database_url,
    )


def test_fetch_yahoo_provider_events_extracts_actions_and_coverage(monkeypatch):
    import atlas.instrument_mapping

    index = pd.DatetimeIndex(["2026-12-20", "2026-12-21"], tz="Asia/Kolkata")
    frame = pd.DataFrame({
        "open": [100.0, 100.0], "high": [101.0, 101.0],
        "low": [99.0, 99.0], "close": [100.0, 100.0],
        "volume": [1000, 1100], "dividends": [0.0, 5.0],
        "stock_splits": [0.0, 0.0],
    }, index=index)
    history = PriceHistory(
        symbol="ALPHA.NS",
        frame=frame,
        provenance=DataProvenance(
            provider="yfinance",
            retrieved_at="2026-12-22T10:05:00+00:00",
            as_of="2026-12-21T00:00:00+05:30",
            data_status="third_party_delayed_or_eod",
            is_exchange_authorised=False,
        ),
    )
    monkeypatch.setattr(
        atlas.instrument_mapping,
        "fetch_mapped_history",
        lambda provider, symbol, **kwargs: history,
    )
    events, coverage = fetch_yahoo_provider_events(
        ["ALPHA"],
        start_date="2026-12-01",
        end_date="2026-12-31",
        provider=object(),
    )
    assert len(events) == 1
    assert events.iloc[0]["event_type"] == "dividend"
    assert events.iloc[0]["value"] == 5.0
    assert events.iloc[0]["actual_ticker"] == "ALPHA.NS"
    assert coverage.iloc[0]["status"] == "available"


def test_reconciliation_run_persists_provider_evidence_and_results(database_url):
    started = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    completed = datetime(2026, 12, 22, 10, 1, tzinfo=timezone.utc)
    exchange = pd.DataFrame([{
        "isin": "INE000A01011", "ex_date": "2026-12-22",
        "event_type": "dividend", "value": 5.0,
        "source_url": "https://nse.example/item/1",
        "source_record_id": "nse-record-1",
        "raw_description": "INTERIM DIVIDEND - RS 5 PER SHARE",
    }])
    provider = pd.DataFrame([{
        "symbol": "ALPHA", "date": "2026-12-22", "event_type": "dividend",
        "value": 5.0, "provider": "yfinance",
        "retrieved_at": "2026-12-22T10:00:00+00:00",
        "actual_ticker": "ALPHA.NS", "value_unit": "INR_PER_SHARE",
    }])
    coverage = pd.DataFrame([{
        "symbol": "ALPHA", "status": "available", "actual_ticker": "ALPHA.NS",
        "retrieved_at": "2026-12-22T10:00:00+00:00", "event_count": 1, "error": None,
    }])
    results = reconcile_corporate_action_events(
        exchange, provider, {"ALPHA": "INE000A01011"}
    )
    run_id = persist_corporate_action_reconciliation_run(
        started_at=started,
        completed_at=completed,
        exchange_events=exchange,
        provider_events=provider,
        provider_coverage=coverage,
        results=results,
        database_url=database_url,
        start_date="2026-12-22",
        end_date="2026-12-22",
    )
    import psycopg
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT provider_event_count, result_count, status_counts,
                       provider_coverage, provider_observations, results
                FROM nse_corporate_action_reconciliation_runs
                WHERE run_id = %s
                """,
                (run_id,),
            )
            row = cursor.fetchone()
    assert row[0] == 1
    assert row[1] == 1
    assert row[2] == {"matched": 1}
    assert row[3][0]["status"] == "available"
    assert row[4][0]["actual_ticker"] == "ALPHA.NS"
    assert row[5][0]["status"] == "matched"


def test_daily_orchestrator_reconciles_and_persists(database_url, monkeypatch):
    import atlas.corporate_action_pipeline as pipeline

    seed_nse_dividend(database_url)
    provider_events = pd.DataFrame([{
        "symbol": "ALPHA", "date": "2026-12-22", "event_type": "dividend",
        "value": 5.0, "provider": "yfinance",
        "retrieved_at": "2026-12-22T10:30:00+00:00",
        "actual_ticker": "ALPHA.NS", "value_unit": "INR_PER_SHARE",
    }])
    coverage = pd.DataFrame([{
        "symbol": "ALPHA", "status": "available", "actual_ticker": "ALPHA.NS",
        "retrieved_at": "2026-12-22T10:30:00+00:00", "event_count": 1, "error": None,
    }])
    monkeypatch.setattr(
        pipeline,
        "fetch_yahoo_provider_events",
        lambda symbols, **kwargs: (provider_events, coverage),
    )
    report = run_yahoo_nse_corporate_action_reconciliation(
        database_url,
        lookback_days=365,
        now=datetime(2026, 12, 22, 10, 30, tzinfo=timezone.utc),
    )
    assert report["provider_symbols_available"] == 1
    assert report["provider_coverage_status"] == "complete"
    assert report["status_counts"] == {"matched": 1}
    assert report["results"][0]["status"] == "matched"
    import psycopg
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT result_count, status_counts FROM nse_corporate_action_reconciliation_runs WHERE run_id = %s",
                (report["run_id"],),
            )
            assert cursor.fetchone() == (1, {"matched": 1})

def test_missing_provider_action_columns_are_unavailable_not_zero_events(monkeypatch):
    import atlas.instrument_mapping

    index = pd.DatetimeIndex(["2026-12-20", "2026-12-21"], tz="Asia/Kolkata")
    frame = pd.DataFrame({
        "open": [100.0, 100.0], "high": [101.0, 101.0],
        "low": [99.0, 99.0], "close": [100.0, 100.0],
        "volume": [1000, 1100],
    }, index=index)
    history = PriceHistory(
        symbol="ALPHA.NS",
        frame=frame,
        provenance=DataProvenance(
            provider="yfinance",
            retrieved_at="2026-12-22T10:05:00+00:00",
            as_of="2026-12-21T00:00:00+05:30",
            data_status="third_party_delayed_or_eod",
            is_exchange_authorised=False,
        ),
    )
    monkeypatch.setattr(
        atlas.instrument_mapping,
        "fetch_mapped_history",
        lambda provider, symbol, **kwargs: history,
    )

    events, coverage = fetch_yahoo_provider_events(
        ["ALPHA"],
        start_date="2026-12-01",
        end_date="2026-12-31",
        provider=object(),
    )

    assert events.empty
    assert coverage.iloc[0]["status"] == "unavailable"
    assert "coverage is unknown" in coverage.iloc[0]["error"].lower()
