# Automated NSE Corporate Actions pipeline

## Runtime

GitHub Actions polls the official NSE Corporate Actions RSS feed every five minutes on weekdays during the configured NSE business-hours window. A manual workflow dispatch is retained for operational testing.

The job:
1. Fetches the official RSS XML over HTTPS.
2. Parses source fields conservatively.
3. Persists the exact XML and ingestion-run metadata in PostgreSQL.
4. Upserts each feed item using a deterministic observation key, retaining first-seen/last-seen timestamps and a seen counter.
5. Classifies explicit dividend, stock-split, bonus and other event wording into a separate normalized-candidate table.
6. Uploads a short-retention execution artifact for troubleshooting.

## Required one-time configuration

Create a managed PostgreSQL database and add its connection string as the repository Actions secret:

- Secret name: `DATABASE_URL`
- Value: PostgreSQL connection URI with TLS enabled, for example the provider's pooled or direct connection string with `sslmode=require`.

Do not commit credentials or put them in workflow YAML. The workflow deliberately fails closed if the secret is absent; it does not report a successful run when observations were not durably stored.

## Tables

- `nse_corporate_action_ingestion_runs`: one record per unique source payload/retrieval, including raw XML bytes, HTTP metadata and channel metadata.
- `nse_corporate_action_observations`: deduplicated feed items, raw descriptions, extracted source fields, date parsing status, first/last seen timestamps and repeat count.
- `nse_corporate_action_event_candidates`: conservative event classification, numeric terms only where explicit, original purpose text, normalization rule and unresolved identity status.

## Event normalization policy

- Dividend: normalize only an explicit rupee amount stated per share.
- Stock split: normalize only an explicit face-value subdivision stating both old and new face value; share multiplier is old face value divided by new face value.
- Share consolidation: kept distinct from a stock split; multiplier is also old face value divided by new face value.
- Bonus: normalize only an explicit `BONUS n:d` ratio, stored as bonus shares per existing share. Bonus is never treated as a stock split.
- Rights, buybacks and other/ambiguous descriptions are classified or quarantined without inventing numeric economics.
- Every candidate remains `pending_exact_security_identity`. The RSS title's company name is not used to infer a ticker or ISIN.

## Automation guarantees and limitations

- Repeated polling of the same GUID updates one observation rather than creating a duplicate event row.
- Items without a GUID use a deterministic hash of source URL and raw item fields.
- Failed fetches, parse errors and database failures fail the workflow.
- GitHub scheduled workflows are best-effort and may be delayed; this is not a guaranteed five-minute SLA.
- The RSS feed is a rolling discovery feed and is not certified as a complete historical corporate-action master. Missed items cannot be assumed recoverable.
- This stage does not resolve securities, retrieve official notices, reconcile Yahoo Finance, or certify adjusted-close methodology.
- Artifact retention is diagnostic only. PostgreSQL is the durable record.
- No user portfolio or broker credentials are stored.

## Next stages

1. Resolve security identity through exact exchange identifiers and dated security-master records; never fuzzy-match company names.
2. Retrieve and preserve the official exchange/issuer notice or structured corporate-action record.
3. Reconcile provider observations against official records using ISIN + ex-date + event type.
4. Validate adjusted-price behaviour and publish coverage/quality metrics.
