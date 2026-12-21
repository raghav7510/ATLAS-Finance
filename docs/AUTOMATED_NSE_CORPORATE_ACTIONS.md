# Automated NSE Corporate Actions pipeline

## Runtime

GitHub Actions polls the official NSE Corporate Actions RSS feed on weekdays during the configured NSE business-hours window. Each run also retrieves and validates the official NSE equity security-master CSV before opening the persistence transaction.

The job:
1. Fetches the official RSS XML and official NSE equity security master over HTTPS.
2. Validates the security-master schema, required fields, ISIN format, symbol/series uniqueness, payload size and retrieval timestamp.
3. Parses RSS source fields conservatively.
4. Persists the exact RSS XML, security-master CSV, ingestion metadata and versioned security-master snapshot in PostgreSQL.
5. Resolves RSS issuer identity only by exact normalized company name plus exact series against that snapshot.
6. Retains unresolved and ambiguous identities without guessing.
7. Normalizes explicit event terms and persists candidates with the exact security-master payload hash used for identity resolution.
8. Exposes a database-backed adapter that loads only normalized, identity-resolved exchange events into the provider reconciliation engine.
9. Runs a daily post-market Yahoo Finance cross-check for symbols with resolved NSE events, preserving provider observations, retrieval provenance, coverage failures and reconciliation results in PostgreSQL.
10. Runs a read-only health check for RSS freshness, security-master freshness, reconciliation age, identity resolution and manual-review counts.
11. Uploads short-retention execution evidence for troubleshooting.

## Required one-time configuration

Create a managed PostgreSQL database and add its connection string as the repository Actions secret:

- Secret name: `ATLAS_DEV_DATABASE_URL`
- Value: PostgreSQL connection URI with TLS enabled, for example the provider's pooled or direct connection string with `sslmode=require`.

Do not commit credentials or put them in workflow YAML. The workflow deliberately fails closed if the secret is absent; it does not report success when observations were not durably stored.

## Database migrations

Schema changes are versioned under `migrations/`; ingestion no longer creates or alters tables at runtime. Apply migrations once before enabling ingestion, using a direct (non-pooled) PostgreSQL connection:

```bash
python -m scripts.migrate_nse_corporate_actions
```

The runner applies ordered SQL files transactionally and records each completed migration in `atlas_schema_migrations`. The exact RSS XML and security-master CSV bytes are retained in PostgreSQL, alongside their SHA-256 hashes. Run it against the intended environment explicitly. As of 22 December 2026, the `atlas-finance-dev` branch has migrations 001–005 applied and schema-verified. It currently contains 14 ingestion runs, 3 observations, 3 normalized candidates and 0 reconciliation runs; the latest ingestion and security-master retrieval were within the configured 60-minute freshness threshold at the latest audit. This proves development persistence, not continuous scheduled operation or provider reconciliation. The default `production` branch currently has no Atlas application schema. Production migration is a separate release operation and must be completed before enabling scheduled production workflows.

## Tables

- `nse_corporate_action_ingestion_runs`: one record per unique RSS payload/retrieval and security-master version, including raw XML bytes and HTTP/channel metadata.
- `nse_security_master_snapshots`: immutable source metadata and exact raw CSV bytes for each distinct official master payload, keyed by SHA-256. `retrieved_at` records the first stored retrieval; `last_seen_at` advances on every successful retrieval of identical bytes and is the operational freshness timestamp.
- `nse_security_master_instruments`: validated symbol, series, company name and ISIN rows scoped to the exact snapshot hash.
- `nse_corporate_action_observations`: deduplicated RSS items, raw descriptions, extracted source fields, date parsing status, first/last seen timestamps and repeat count.
- `nse_corporate_action_event_candidates`: conservative event classification, numeric terms only where explicit, original purpose text, normalization rule, resolved identity fields and the master snapshot hash used.
- `nse_corporate_action_reconciliation_runs`: daily provider observations, per-symbol coverage outcomes, reconciliation statuses and source-window metadata, stored as queryable JSONB evidence.

## Identity policy

- If RSS supplies a series, only exact normalized company name + exact series matches are eligible.
- If RSS omits series, an exact normalized company-name match is accepted only when it maps to exactly one valid instrument across all series in the official master. Multiple instruments are quarantined as ambiguous.
- Punctuation and repeated whitespace are normalized; semantic aliases and fuzzy name matching are not.
- Exactly one valid candidate yields symbol and ISIN.
- Multiple candidates are quarantined as `ambiguous_multiple_master_rows`.
- Missing series, missing names, invalid ISINs and unmatched names remain unresolved.
- Every candidate records the security-master payload hash used for the decision.
- The current resolver is point-in-time: it does not claim that a present-day master proves historical identity on an earlier ex-date. Historical symbol/issuer changes require dated master snapshots and temporal reconciliation before historical mapping can be certified.

## Event normalization policy

- Dividend: normalize only an explicit rupee amount stated per share.
- Stock split: normalize only an explicit face-value subdivision stating both old and new face value; share multiplier is old face value divided by new face value.
- Share consolidation: kept distinct from a stock split.
- Bonus: normalize only an explicit `BONUS n:d` ratio, stored as bonus shares per existing share.
- Rights, buybacks and ambiguous descriptions are classified or quarantined without inventing numeric economics.
- Identity resolution and event normalization are independent. A resolved security does not certify the event's economic terms.

## Automation guarantees and limitations

- Repeated polling of the same RSS GUID updates one observation rather than creating a duplicate event row.
- Replaying the same feed payload at the same retrieval timestamp and master hash does not increment observation counters a second time.
- Repeated retrievals of identical security-master bytes update `last_seen_at` without changing the immutable snapshot hash or first-retrieval timestamp.
- Failed fetches, validation errors, parse errors and database failures fail the workflow.
- GitHub scheduled workflows are best-effort and may be delayed; this is not a guaranteed five-minute SLA.
- The RSS feed is a rolling discovery feed and is not certified as a complete historical corporate-action master. Missed items cannot be assumed recoverable.
- Exact name+series matching is conservative but is not a substitute for issuer notices or historical security-master records.
- Provider reconciliation is a third-party cross-check, not official certification. The pipeline does not yet certify adjusted-close methodology or event completeness.
- The reconciliation workflow runs daily, including weekends, so the 36-hour freshness gate does not fail solely because of a normal weekend gap. It fails on unavailable/partial provider coverage and critical mismatches or ambiguous/unverified identities; source-only rows remain diagnostic for review.
- The health report includes RSS and security-master age, reconciliation age (36-hour freshness window), identity-resolution coverage and manual-review counts. It fails on stale reconciliation, partial/unavailable provider coverage and critical mismatches or ambiguous/unverified identities after the first reconciliation run; a never-run state is temporarily allowed until the scheduled workflow has executed. Ingestion refuses to run unless all five schema migrations are installed.
- `atlas.corporate_action_pipeline` loads only normalized, identity-resolved events from PostgreSQL, derives an unambiguous symbol-to-ISIN map from the latest validated security-master snapshot, and passes both to the deterministic provider reconciliation engine. Provider observations remain an explicit input; the adapter does not invent provider data.
- Artifact retention is diagnostic only. PostgreSQL is the durable record.
- No user portfolio or broker credentials are stored.

## Next stages

1. Add dated historical security-master snapshots and explicit effective-date rules for historical events.
2. Retrieve and preserve official exchange/issuer notices or structured corporate-action records to supplement RSS discovery.
3. Add dated provider/official-source reconciliation and revision handling, including source-only events and corrected notices.
4. Connect verified events to portfolio price-history and lot-adjustment logic only after economic-term validation.
5. Validate adjusted-price behaviour, provider coverage and quality metrics; add operational alerting and confirm data licensing for public deployment.
