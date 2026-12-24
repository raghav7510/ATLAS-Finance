from __future__ import annotations

from hashlib import sha256
import os

import pandas as pd
import pytest

from atlas.corporate_action_pipeline import (
    fetch_yahoo_provider_events,
    load_latest_nse_symbol_isin_map,
    load_persisted_nse_corporate_action_events,
    persist_corporate_action_reconciliation_run,
    reconcile_persisted_nse_corporate_actions,
)
from atlas.corporate_action_reconciliation import reconcile_corporate_action_events
from atlas.nse_corporate_action_health import get_nse_corporate_action_health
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
                TRUNCATE nse_corporate_action_event_candidates,
                         nse_corporate_action_observations,
                         nse_corporate_action_ingestion_runs,
                         nse_security_master_instruments,
                         nse_security_master_snapshots
                CASCADE
                """
            )
    return value


def sample_inputs(retrieved_at="2026-12-22T10:00:00+05:30", company="Alpha Industries Limited"):
    raw = b"<rss>sample</rss>"
    master_payload = b"stable-master-snapshot"
    master = pd.DataFrame([{
        "company_name": "Alpha Industries Limited",
        "symbol": "ALPHA",
        "series": "EQ",
        "isin": "INE000A01011",
    }])
    item = {
        "guid": "https://nse.example/item/1",
        "title": f"{company} - Ex-Date: 24-Dec-2026",
        "description": "INTERIM DIVIDEND - RS 5 PER SHARE",
        "link": "https://nse.example/item/1",
        "pub_date_raw": "Mon, 21 Dec 2026 10:00:00 +0530",
        "published_at_utc": "2026-12-21T04:30:00+00:00",
        "published_at_local_unqualified": None,
        "published_at_parse_status": "timezone_aware",
        "company_name": company,
        "ex_date": "2026-12-24",
        "title_parse_status": "parsed",
        "source_fields": {"series": "EQ", "purpose": "INTERIM DIVIDEND - RS 5 PER SHARE"},
    }
    parsed = {
        "source_url": "https://nse.example/rss",
        "retrieved_at": retrieved_at,
        "payload_sha256": sha256(raw).hexdigest(),
        "payload_bytes": len(raw),
        "item_count": 1,
        "items": [item],
        "channel": {"title": "NSE test feed"},
    }
    master_metadata = {
        "source_url": "https://nse.example/master.csv",
        "retrieved_at": retrieved_at,
        "payload_sha256": sha256(master_payload).hexdigest(),
        "payload_bytes": len(master_payload),
        "row_count": 1,
    }
    http_metadata = {"status_code": 200, "content_type": "application/xml"}
    return parsed, raw, http_metadata, master, master_metadata


def test_persists_exact_identity_and_normalized_event(database_url):
    parsed, raw, http, master, master_meta = sample_inputs()
    result = persist_nse_rss_observations(
        parsed, raw, http, security_master=master,
        security_master_metadata=master_meta, security_master_raw_payload=b"stable-master-snapshot",
        database_url=database_url,
    )
    assert result["new_observations"] == 1
    assert result["resolved_identities"] == 1
    import psycopg
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT symbol, isin, event_type, value, identity_status,
                       identity_match_method, identity_candidate_count,
                       security_master_sha256
                FROM nse_corporate_action_event_candidates
                """
            )
            row = cursor.fetchone()
    assert row == (
        "ALPHA", "INE000A01011", "dividend", 5,
        "resolved_exact_name_series",
        "exact_normalized_company_name_and_series", 1,
        master_meta["payload_sha256"],
    )
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT raw_payload FROM nse_security_master_snapshots WHERE payload_sha256 = %s",
                (master_meta["payload_sha256"],),
            )
            assert cursor.fetchone()[0] == b"stable-master-snapshot"


def test_replay_of_same_run_is_idempotent(database_url):
    parsed, raw, http, master, master_meta = sample_inputs()
    first = persist_nse_rss_observations(
        parsed, raw, http, security_master=master,
        security_master_metadata=master_meta,
        security_master_raw_payload=b"stable-master-snapshot", database_url=database_url,
    )
    replay = persist_nse_rss_observations(
        parsed, raw, http, security_master=master,
        security_master_metadata=master_meta,
        security_master_raw_payload=b"stable-master-snapshot", database_url=database_url,
    )
    assert first["new_observations"] == 1
    assert replay["duplicate_run"] == 1
    import psycopg
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*), MAX(seen_count) FROM nse_corporate_action_observations")
            assert cursor.fetchone() == (1, 1)


def test_unmatched_identity_is_persisted_as_unresolved(database_url):
    parsed, raw, http, master, master_meta = sample_inputs(company="Alpha Industry Ltd")
    result = persist_nse_rss_observations(
        parsed, raw, http, security_master=master,
        security_master_metadata=master_meta,
        security_master_raw_payload=b"stable-master-snapshot", database_url=database_url,
    )
    assert result["resolved_identities"] == 0
    import psycopg
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT symbol, isin, identity_status FROM nse_corporate_action_event_candidates")
            assert cursor.fetchone() == (None, None, "unresolved_no_exact_master_match")


def test_rejects_payload_hash_mismatch_before_persistence(database_url):
    parsed, raw, http, master, master_meta = sample_inputs()
    parsed["payload_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="RSS payload hash"):
        persist_nse_rss_observations(
            parsed, raw, http, security_master=master,
            security_master_metadata=master_meta,
            security_master_raw_payload=b"stable-master-snapshot",
            database_url=database_url,
        )


def test_new_poll_updates_existing_observation_without_duplicate_event(database_url):
    parsed, raw, http, master, master_meta = sample_inputs()
    first = persist_nse_rss_observations(
        parsed, raw, http, security_master=master,
        security_master_metadata=master_meta,
        security_master_raw_payload=b"stable-master-snapshot",
        database_url=database_url,
    )
    later = dict(parsed)
    later["retrieved_at"] = "2026-12-22T10:05:00+05:30"
    later_master_meta = dict(master_meta)
    later_master_meta["retrieved_at"] = "2026-12-22T10:05:00+05:30"
    second = persist_nse_rss_observations(
        later, raw, http, security_master=master,
        security_master_metadata=later_master_meta,
        security_master_raw_payload=b"stable-master-snapshot",
        database_url=database_url,
    )
    assert first["new_observations"] == 1
    assert second["new_observations"] == 0
    assert second["repeat_observations"] == 1
    import psycopg
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*), MAX(seen_count) FROM nse_corporate_action_observations"
            )
            assert cursor.fetchone() == (1, 2)
            cursor.execute("SELECT COUNT(*) FROM nse_corporate_action_event_candidates")
            assert cursor.fetchone()[0] == 1
            cursor.execute(
                "SELECT retrieved_at, last_seen_at FROM nse_security_master_snapshots WHERE payload_sha256 = %s",
                (master_meta["payload_sha256"],),
            )
            retrieved_at, last_seen_at = cursor.fetchone()
            assert retrieved_at.isoformat() == "2026-12-22T04:30:00+00:00"
            assert last_seen_at.isoformat() == "2026-12-22T04:35:00+00:00"
    health = get_nse_corporate_action_health(database_url, now=last_seen_at)
    assert health["latest_master_at"] == last_seen_at
    assert health["master_age_minutes"] == 0.0


def test_repeated_identical_event_with_changed_publication_time_is_deduplicated(database_url):
    parsed, raw, http, master, master_meta = sample_inputs()
    first = persist_nse_rss_observations(
        parsed, raw, http, security_master=master,
        security_master_metadata=master_meta,
        security_master_raw_payload=b"stable-master-snapshot",
        database_url=database_url,
    )
    revised = dict(parsed)
    revised["retrieved_at"] = "2026-12-23T10:00:00+05:30"
    revised_item = dict(parsed["items"][0])
    revised_item["guid"] = ""  # NSE RSS items currently omit GUIDs; identity uses the source fields.
    revised_item["pub_date_raw"] = "Tue, 22 Dec 2026 10:00:00 +0530"
    revised_item["published_at_utc"] = "2026-12-22T04:30:00+00:00"
    revised["items"] = [revised_item]
    revised["payload_sha256"] = sha256(b"<rss>revised</rss>").hexdigest()
    revised_raw = b"<rss>revised</rss>"
    revised["payload_bytes"] = len(revised_raw)
    revised_master_meta = dict(master_meta)
    revised_master_meta["retrieved_at"] = revised["retrieved_at"]
    second = persist_nse_rss_observations(
        revised, revised_raw, http, security_master=master,
        security_master_metadata=revised_master_meta,
        security_master_raw_payload=b"stable-master-snapshot",
        database_url=database_url,
    )
    assert first["new_observations"] == 1
    assert second["new_observations"] == 1
    events = load_persisted_nse_corporate_action_events(
        database_url, start_date="2026-12-24", end_date="2026-12-24"
    )
    assert len(events) == 1
    assert events.iloc[0]["isin"] == "INE000A01011"
    assert events.iloc[0]["event_type"] == "dividend"
    assert events.iloc[0]["value"] == 5


def test_pending_identity_backfill_uses_master_snapshot_at_observation_time(database_url):
    parsed, raw, http, master, master_meta = sample_inputs()
    parsed["items"][0]["guid"] = ""
    master_meta["retrieved_at"] = "2026-12-21T10:00:00+05:30"
    first_master_hash = master_meta["payload_sha256"]
    first = persist_nse_rss_observations(
        parsed, raw, http, security_master=master,
        security_master_metadata=master_meta,
        security_master_raw_payload=b"stable-master-snapshot",
        database_url=database_url,
    )
    assert first["new_observations"] == 1

    import psycopg
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE nse_corporate_action_event_candidates
                SET symbol=NULL, isin=NULL,
                    identity_status='pending_exact_security_identity',
                    identity_match_method=NULL,
                    security_master_sha256=NULL
                """
            )

    revised = dict(parsed)
    revised["retrieved_at"] = "2026-12-24T10:00:00+05:30"
    revised_item = dict(parsed["items"][0])
    revised_item["pub_date_raw"] = "Thu, 24 Dec 2026 10:00:00 +0530"
    revised_item["published_at_utc"] = "2026-12-24T04:30:00+00:00"
    revised["items"] = [revised_item]
    revised_raw = b"<rss>revised</rss>"
    revised["payload_sha256"] = sha256(revised_raw).hexdigest()
    revised["payload_bytes"] = len(revised_raw)

    current_master = master.copy()
    current_master.loc[0, "isin"] = "INE000A01029"
    current_master_raw = b"new-current-master-snapshot"
    current_master_meta = {
        "source_url": "https://nse.example/master.csv",
        "retrieved_at": revised["retrieved_at"],
        "payload_sha256": sha256(current_master_raw).hexdigest(),
        "payload_bytes": len(current_master_raw),
        "row_count": 1,
    }
    second = persist_nse_rss_observations(
        revised, revised_raw, http, security_master=current_master,
        security_master_metadata=current_master_meta,
        security_master_raw_payload=current_master_raw,
        database_url=database_url,
    )

    assert second["backfilled_resolved_identities"] == 1
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT c.isin, c.security_master_sha256, c.identity_status
                FROM nse_corporate_action_event_candidates c
                JOIN nse_corporate_action_observations o USING (observation_id)
                WHERE o.pub_date_raw = %s
                """,
                (parsed["items"][0]["pub_date_raw"],),
            )
            historical = cursor.fetchone()
    assert historical == (
        "INE000A01011", first_master_hash, "resolved_exact_name_series"
    )


def test_persisted_exchange_event_reconciles_to_provider_event(database_url):
    parsed, raw, http, master, master_meta = sample_inputs()
    persist_nse_rss_observations(
        parsed, raw, http, security_master=master,
        security_master_metadata=master_meta,
        security_master_raw_payload=b"stable-master-snapshot",
        database_url=database_url,
    )
    exchange = load_persisted_nse_corporate_action_events(
        database_url, start_date="2026-12-24", end_date="2026-12-24"
    )
    assert len(exchange) == 1
    assert exchange.iloc[0]["isin"] == "INE000A01011"
    assert load_latest_nse_symbol_isin_map(database_url) == {"ALPHA": "INE000A01011"}
    provider = pd.DataFrame([{
        "symbol": "ALPHA", "date": "2026-12-24", "event_type": "dividend",
        "value": 5.0, "provider": "test-provider",
        "retrieved_at": "2026-12-22T10:05:00+05:30",
    }])
    result = reconcile_persisted_nse_corporate_actions(
        provider, None, database_url,
        start_date="2026-12-24", end_date="2026-12-24",
    )
    assert len(result) == 1
    assert result.iloc[0]["status"] == "matched"
    assert result.iloc[0]["difference"] == 0.0


def test_fetch_yahoo_provider_events_extracts_actions_with_provenance(monkeypatch):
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
        ["ALPHA"], start_date="2026-12-01", end_date="2026-12-31",
        provider=object(),
    )
    assert len(events) == 1
    assert events.iloc[0]["event_type"] == "dividend"
    assert events.iloc[0]["value"] == 5.0
    assert events.iloc[0]["actual_ticker"] == "ALPHA.NS"
    assert coverage.iloc[0]["status"] == "available"


def test_persists_reconciliation_run_and_provider_evidence(database_url):
    started = pd.Timestamp("2026-12-22T10:00:00+00:00").to_pydatetime()
    completed = pd.Timestamp("2026-12-22T10:01:00+00:00").to_pydatetime()
    exchange = pd.DataFrame([{
        "isin": "INE000A01011", "symbol": "ALPHA", "ex_date": "2026-12-24",
        "event_type": "dividend", "value": 5.0,
        "source_url": "https://nse.example/item/1",
        "source_record_id": "nse-record-1", "raw_description": "DIVIDEND RS 5 PER SHARE",
    }])
    provider = pd.DataFrame([{
        "symbol": "ALPHA", "date": "2026-12-24", "event_type": "dividend",
        "value": 5.0, "provider": "yfinance",
        "retrieved_at": "2026-12-22T10:00:00+00:00",
        "actual_ticker": "ALPHA.NS", "value_unit": "INR_PER_SHARE",
    }])
    coverage = pd.DataFrame([{
        "symbol": "ALPHA", "status": "available", "actual_ticker": "ALPHA.NS",
        "retrieved_at": "2026-12-22T10:00:00+00:00", "event_count": 1, "error": None,
    }])
    result = reconcile_corporate_action_events(
        exchange, provider, {"ALPHA": "INE000A01011"}
    )
    run_id = persist_corporate_action_reconciliation_run(
        started_at=started, completed_at=completed,
        exchange_events=exchange, provider_events=provider,
        provider_coverage=coverage, results=result,
        database_url=database_url, start_date="2026-12-24", end_date="2026-12-24",
    )
    import psycopg
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT provider_event_count, result_count, status_counts, provider_coverage, provider_observations, results FROM nse_corporate_action_reconciliation_runs WHERE run_id = %s",
                (run_id,),
            )
            row = cursor.fetchone()
    assert row[0] == 1
    assert row[1] == 1
    assert row[2] == {"matched": 1}
    assert row[3][0]["status"] == "available"
    assert row[4][0]["actual_ticker"] == "ALPHA.NS"
    assert row[5][0]["status"] == "matched"
