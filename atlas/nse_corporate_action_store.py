"""Idempotent PostgreSQL persistence for raw NSE corporate-action RSS observations."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import os
from typing import Any

import pandas as pd

from atlas.nse_corporate_action_normalizer import normalise_nse_rss_event
from atlas.nse_security_identity import resolve_nse_rss_identity





def _aware_datetime(value: str) -> datetime:
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("retrieved_at must include an explicit timezone.")
    return stamp.astimezone(timezone.utc)


def _observation_id(item: dict[str, Any], source_url: str) -> str:
    guid = str(item.get("guid") or "").strip()
    identity = f"guid|{source_url}|{guid}" if guid else "|".join(
        [source_url, item.get("title", ""), item.get("description", ""),
         item.get("link", ""), item.get("pub_date_raw", "")]
    )
    return sha256(identity.encode("utf-8")).hexdigest()


def _backfill_pending_identities(cursor) -> dict[str, int]:
    """Resolve legacy pending observations against the latest master snapshot
    that existed at or before each observation's first-seen timestamp.

    This preserves historical ISIN identity across later corporate-action-driven
    ISIN changes. It never uses a newer snapshot to rewrite an older event.
    """
    cursor.execute(
        """
        SELECT
            candidate.observation_id,
            observation.company_name,
            observation.source_fields,
            observation.first_seen_at,
            (
                SELECT snapshot.payload_sha256
                FROM nse_security_master_snapshots AS snapshot
                WHERE snapshot.retrieved_at <= observation.first_seen_at
                ORDER BY snapshot.retrieved_at DESC
                LIMIT 1
            ) AS historical_master_sha256
        FROM nse_corporate_action_event_candidates AS candidate
        JOIN nse_corporate_action_observations AS observation
          ON observation.observation_id = candidate.observation_id
        WHERE candidate.identity_status = 'pending_exact_security_identity'
          AND candidate.security_master_sha256 IS NULL
        ORDER BY observation.first_seen_at, candidate.observation_id
        """
    )
    pending = cursor.fetchall()
    grouped: dict[str, list[tuple]] = {}
    for row in pending:
        master_hash = row[4]
        if master_hash:
            grouped.setdefault(str(master_hash), []).append(row)

    counts = {"backfilled_resolved_identities": 0, "backfilled_ambiguous_identities": 0,
              "backfilled_unresolved_identities": 0, "backfill_without_historical_master": 0}
    for master_hash, rows in grouped.items():
        cursor.execute(
            """
            SELECT company_name, symbol, series, isin
            FROM nse_security_master_instruments
            WHERE payload_sha256 = %s
            ORDER BY symbol, series
            """,
            (master_hash,),
        )
        master_rows = cursor.fetchall()
        master = pd.DataFrame(
            master_rows, columns=["company_name", "symbol", "series", "isin"]
        )
        for observation_id, company_name, source_fields, _first_seen_at, _hash in rows:
            observation = {
                "company_name": company_name,
                "source_fields": source_fields or {},
            }
            identity = resolve_nse_rss_identity([observation], master)[0]
            cursor.execute(
                """
                UPDATE nse_corporate_action_event_candidates
                SET symbol = %s,
                    isin = %s,
                    identity_status = %s,
                    identity_match_method = %s,
                    identity_candidate_count = %s,
                    security_master_sha256 = %s,
                    normalized_at = NOW()
                WHERE observation_id = %s
                  AND identity_status = 'pending_exact_security_identity'
                  AND security_master_sha256 IS NULL
                """,
                (
                    identity.get("symbol"),
                    identity.get("isin"),
                    identity["identity_status"],
                    identity.get("identity_match_method"),
                    int(identity.get("identity_candidate_count", 0)),
                    master_hash,
                    observation_id,
                ),
            )
            if cursor.rowcount:
                status = identity["identity_status"]
                if status in {"resolved_exact_name_series", "resolved_exact_name_unique_master"}:
                    counts["backfilled_resolved_identities"] += 1
                elif status == "ambiguous_multiple_master_rows":
                    counts["backfilled_ambiguous_identities"] += 1
                else:
                    counts["backfilled_unresolved_identities"] += 1

    counts["backfill_without_historical_master"] = len(pending) - sum(
        len(rows) for rows in grouped.values()
    )
    return counts


def persist_nse_rss_observations(
    parsed: dict[str, Any],
    raw_payload: bytes,
    http_metadata: dict[str, Any],
    *,
    security_master,
    security_master_metadata: dict[str, Any],
    security_master_raw_payload: bytes,
    database_url: str | None = None,
) -> dict[str, int | str]:
    """Persist source and validated master snapshots, then resolve identities exactly."""
    try:
        import psycopg
        from psycopg.types.json import Jsonb
    except ImportError as exc:
        raise RuntimeError("Install psycopg[binary]>=3.2,<4 to enable PostgreSQL persistence.") from exc

    dsn = database_url or os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL is required; refusing non-durable ingestion.")

    retrieved_at = _aware_datetime(parsed["retrieved_at"])
    source_url = parsed["source_url"]
    payload_hash = parsed["payload_sha256"]
    master_hash = str(security_master_metadata["payload_sha256"])
    master_retrieved_at = _aware_datetime(security_master_metadata["retrieved_at"])
    if sha256(raw_payload).hexdigest() != payload_hash:
        raise ValueError("RSS payload hash does not match parsed metadata.")
    if len(raw_payload) != int(parsed["payload_bytes"]):
        raise ValueError("RSS payload size does not match parsed metadata.")
    if sha256(security_master_raw_payload).hexdigest() != master_hash:
        raise ValueError("Security-master payload hash does not match parsed metadata.")
    if len(security_master_raw_payload) != int(security_master_metadata["payload_bytes"]):
        raise ValueError("Security-master payload size does not match metadata.")
    if len(security_master) != int(security_master_metadata["row_count"]):
        raise ValueError("Security-master row count does not match metadata.")
    resolved_items = resolve_nse_rss_identity(parsed["items"], security_master)
    run_id = sha256(
        f"{source_url}|{retrieved_at.isoformat()}|{payload_hash}|{master_hash}".encode("utf-8")
    ).hexdigest()

    normalized_count = 0
    resolved_count = 0
    ambiguous_count = 0
    with psycopg.connect(dsn, connect_timeout=15) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    to_regclass('public.nse_corporate_action_ingestion_runs') IS NOT NULL,
                    to_regclass('public.nse_corporate_action_observations') IS NOT NULL,
                    to_regclass('public.nse_corporate_action_event_candidates') IS NOT NULL,
                    to_regclass('public.nse_security_master_snapshots') IS NOT NULL,
                    to_regclass('public.nse_security_master_instruments') IS NOT NULL,
                    to_regclass('public.atlas_schema_migrations') IS NOT NULL
                """
            )
            schema_state = cursor.fetchone()
            if not all(schema_state):
                raise RuntimeError(
                    "NSE corporate-actions schema is not installed. "
                    "Run python -m scripts.migrate_nse_corporate_actions first."
                )
            cursor.execute(
                """
                SELECT COUNT(*) FROM atlas_schema_migrations
                WHERE migration_name IN (
                    '001_nse_corporate_actions.sql',
                    '002_nse_security_master_identity.sql',
                    '003_nse_security_master_raw_payload.sql',
                    '004_nse_security_master_last_seen.sql',
                    '005_nse_corporate_action_reconciliation.sql'
                )
                """
            )
            if cursor.fetchone()[0] != 5:
                raise RuntimeError(
                    "NSE corporate-actions migrations are incomplete. "
                    "Run python -m scripts.migrate_nse_corporate_actions first."
                )
            cursor.execute(
                """
                INSERT INTO nse_security_master_snapshots (
                    payload_sha256, source_url, retrieved_at, payload_bytes, row_count, metadata, raw_payload, last_seen_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (payload_sha256) DO UPDATE SET
                    raw_payload = COALESCE(nse_security_master_snapshots.raw_payload, EXCLUDED.raw_payload),
                    last_seen_at = GREATEST(nse_security_master_snapshots.last_seen_at, EXCLUDED.last_seen_at)
                """,
                (
                    master_hash, security_master_metadata["source_url"], master_retrieved_at,
                    int(security_master_metadata["payload_bytes"]),
                    int(security_master_metadata["row_count"]), Jsonb(security_master_metadata),
                    security_master_raw_payload, master_retrieved_at,
                ),
            )
            cursor.executemany(
                """
                INSERT INTO nse_security_master_instruments (
                    payload_sha256, symbol, series, company_name, isin
                ) VALUES (%s,%s,%s,%s,%s)
                ON CONFLICT (payload_sha256, symbol, series) DO NOTHING
                """,
                [
                    (master_hash, str(row.symbol), str(row.series), str(row.company_name), str(row.isin))
                    for row in security_master.itertuples(index=False)
                ],
            )
            cursor.execute(
                """
                INSERT INTO nse_corporate_action_ingestion_runs (
                    run_id, source_url, retrieved_at, http_status, payload_sha256,
                    payload_bytes, item_count, http_metadata, channel_metadata, raw_payload
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (run_id) DO NOTHING
                RETURNING run_id
                """,
                (
                    run_id, source_url, retrieved_at, int(http_metadata["status_code"]),
                    payload_hash, int(parsed["payload_bytes"]), int(parsed["item_count"]),
                    Jsonb(http_metadata), Jsonb(parsed["channel"]), raw_payload,
                ),
            )
            if cursor.fetchone() is None:
                return {
                    "run_id": run_id,
                    "feed_items": len(parsed["items"]),
                    "new_observations": 0,
                    "repeat_observations": 0,
                    "normalized_candidates": 0,
                    "resolved_identities": 0,
                    "ambiguous_identities": 0,
                    "duplicate_run": 1,
                }

            inserted = 0
            updated = 0
            for item, identity in zip(parsed["items"], resolved_items, strict=True):
                observation_id = _observation_id(item, source_url)
                cursor.execute(
                    """
                    INSERT INTO nse_corporate_action_observations (
                        observation_id, source_guid, source_url, title, description,
                        item_link, pub_date_raw, published_at_utc,
                        published_at_local_unqualified, published_at_parse_status,
                        company_name, ex_date, title_parse_status, source_fields,
                        first_seen_at, last_seen_at, seen_count, latest_payload_sha256
                    ) VALUES (
                        %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,1,%s
                    )
                    ON CONFLICT (observation_id) DO UPDATE SET
                        last_seen_at = EXCLUDED.last_seen_at,
                        seen_count = nse_corporate_action_observations.seen_count + 1,
                        latest_payload_sha256 = EXCLUDED.latest_payload_sha256,
                        title = EXCLUDED.title,
                        description = EXCLUDED.description,
                        pub_date_raw = EXCLUDED.pub_date_raw,
                        published_at_utc = EXCLUDED.published_at_utc,
                        published_at_local_unqualified = EXCLUDED.published_at_local_unqualified,
                        published_at_parse_status = EXCLUDED.published_at_parse_status,
                        company_name = EXCLUDED.company_name,
                        ex_date = EXCLUDED.ex_date,
                        title_parse_status = EXCLUDED.title_parse_status,
                        source_fields = EXCLUDED.source_fields
                    RETURNING (xmax = 0) AS inserted
                    """,
                    (
                        observation_id, item.get("guid") or None, source_url,
                        item.get("title", ""), item.get("description", ""),
                        item.get("link", ""), item.get("pub_date_raw", ""),
                        item.get("published_at_utc"), item.get("published_at_local_unqualified"),
                        item.get("published_at_parse_status", "unparsed"),
                        item.get("company_name"), item.get("ex_date"),
                        item.get("title_parse_status", "unparsed"),
                        Jsonb(item.get("source_fields", {})), retrieved_at, retrieved_at, payload_hash,
                    ),
                )
                result = cursor.fetchone()
                if result and result[0]:
                    inserted += 1
                else:
                    updated += 1

                candidate = normalise_nse_rss_event(item)
                candidate.update(
                    symbol=identity.get("symbol"),
                    isin=identity.get("isin"),
                    identity_status=identity["identity_status"],
                    identity_match_method=identity.get("identity_match_method"),
                    identity_candidate_count=int(identity.get("identity_candidate_count", 0)),
                )
                if candidate["identity_status"] in {"resolved_exact_name_series", "resolved_exact_name_unique_master"}:
                    resolved_count += 1
                elif candidate["identity_status"] == "ambiguous_multiple_master_rows":
                    ambiguous_count += 1
                cursor.execute(
                    """
                    INSERT INTO nse_corporate_action_event_candidates (
                        observation_id, company_name, ex_date, series, event_type,
                        normalization_status, value, value_unit, ratio_numerator,
                        ratio_denominator, raw_purpose, normalization_rule,
                        identity_status, symbol, isin, identity_match_method,
                        identity_candidate_count, security_master_sha256, normalized_at
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (observation_id) DO UPDATE SET
                        company_name = EXCLUDED.company_name,
                        ex_date = EXCLUDED.ex_date,
                        series = EXCLUDED.series,
                        event_type = EXCLUDED.event_type,
                        normalization_status = EXCLUDED.normalization_status,
                        value = EXCLUDED.value,
                        value_unit = EXCLUDED.value_unit,
                        ratio_numerator = EXCLUDED.ratio_numerator,
                        ratio_denominator = EXCLUDED.ratio_denominator,
                        raw_purpose = EXCLUDED.raw_purpose,
                        normalization_rule = EXCLUDED.normalization_rule,
                        identity_status = EXCLUDED.identity_status,
                        symbol = EXCLUDED.symbol,
                        isin = EXCLUDED.isin,
                        identity_match_method = EXCLUDED.identity_match_method,
                        identity_candidate_count = EXCLUDED.identity_candidate_count,
                        security_master_sha256 = EXCLUDED.security_master_sha256,
                        normalized_at = EXCLUDED.normalized_at
                    """,
                    (
                        observation_id, candidate["company_name"], candidate["ex_date"],
                        candidate["series"], candidate["event_type"],
                        candidate["normalization_status"], candidate["value"],
                        candidate["value_unit"], candidate["ratio_numerator"],
                        candidate["ratio_denominator"], candidate["raw_purpose"],
                        candidate["normalization_rule"], candidate["identity_status"],
                        candidate["symbol"], candidate["isin"], candidate["identity_match_method"],
                        candidate["identity_candidate_count"], master_hash, retrieved_at,
                    ),
                )
                normalized_count += 1

            backfill_counts = _backfill_pending_identities(cursor)

    return {
        "run_id": run_id,
        **backfill_counts,
        "feed_items": len(parsed["items"]),
        "new_observations": inserted,
        "repeat_observations": updated,
        "normalized_candidates": normalized_count,
        "resolved_identities": resolved_count,
        "ambiguous_identities": ambiguous_count,
    }
