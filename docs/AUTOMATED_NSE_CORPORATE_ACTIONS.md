# Automated NSE Corporate Actions pipeline

## Runtime

GitHub Actions polls the official NSE Corporate Actions RSS feed every five minutes on weekdays during the configured NSE business-hours window. A manual workflow dispatch is retained for operational testing.

The job:
1. Fetches the official RSS XML over HTTPS.
2. Parses source fields conservatively.
3. Persists the exact XML and ingestion-run metadata in PostgreSQL.
4. Upserts each feed item using a deterministic observation key, retaining first-seen/last-seen timestamps and a seen counter.
5. Uploads a short-retention execution artifact for troubleshooting.

## Required one-time configuration

Create a managed PostgreSQL database and add its connection string as the repository Actions secret:

- Secret name: `DATABASE_URL`
- Value: PostgreSQL connection URI with TLS enabled, for example the provider's pooled or direct connection string with `sslmode=require`.

Do not commit credentials or put them in workflow YAML. The workflow deliberately fails closed if the secret is absent; it does not report a successful run when observations were not durably stored.

## Tables

- `nse_corporate_action_ingestion_runs`: one record per unique source payload/retrieval, including raw XML bytes, HTTP metadata and channel metadata.
- `nse_corporate_action_observations`: deduplicated feed items, raw descriptions, extracted source fields, date parsing status, first/last seen timestamps and repeat count.

Schema creation is idempotent and occurs inside the ingestion transaction.

## Automation guarantees and limitations

- Repeated polling of the same GUID updates one observation rather than creating a duplicate event row.
- Items without a GUID use a deterministic hash of source URL and raw item fields.
- Failed fetches, parse errors and database failures fail the workflow.
- GitHub scheduled workflows are best-effort and may be delayed; this is not a guaranteed five-minute SLA.
- The RSS feed is rolling and is not a complete historical corporate-action master. Missed items cannot be assumed recoverable.
- This stage stores discovery observations only. It does not infer ISIN/ticker from company names, normalize dividend/split/bonus economics, or reconcile Yahoo Finance.
- Artifact retention is diagnostic only. PostgreSQL is the durable record.
- No user portfolio or broker credentials are stored.

## Next stages

1. Resolve securities through official identifiers and dated NSE instrument masters.
2. Normalize dividend, split and bonus events from source-supported fields.
3. Reconcile provider action observations and quarantine exceptions.
4. Validate adjusted-price behaviour and publish coverage/quality metrics.
