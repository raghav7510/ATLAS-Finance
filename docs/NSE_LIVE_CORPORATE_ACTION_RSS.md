# NSE Corporate Actions RSS: source and legacy raw-fetch utility

## Official source

NSE lists a dedicated Corporate Actions RSS feed on its official RSS page:

- Feed URL: https://nsearchives.nseindia.com/content/RSS/Corporate_action.xml
- NSE RSS directory: https://www.nseindia.in/static/rss-feed

NSE describes RSS as a way to receive fresh corporate information without repeatedly visiting the website. NSE also cautions that delivery may be delayed by online service providers. The feed is therefore a discovery input, not a guaranteed tick-by-tick feed or a certified complete historical master.

## Current automated pipeline

The production-oriented implementation is documented in [Automated NSE Corporate Actions pipeline](AUTOMATED_NSE_CORPORATE_ACTIONS.md).

- `.github/workflows/automated-nse-corporate-actions.yml` schedules RSS + official security-master retrieval, validation, identity resolution, normalization, PostgreSQL persistence and health checks.
- `.github/workflows/corporate-action-reconciliation.yml` schedules the daily Yahoo Finance cross-check and durable reconciliation report.
- The current schema is versioned under `migrations/`; all five migrations must be applied before ingestion and reconciliation are enabled.
- The workflow requires the repository Actions secret `DATABASE_URL`. It fails closed when the database or schema is unavailable.

The daily Yahoo cross-check is a third-party validation signal, not an exchange-authorized source. The RSS feed remains a rolling discovery feed, not a complete historical corporate-action master.

## Legacy local raw-fetch utility

The following command is retained for manual source inspection and evidence capture:

```bash
python -m scripts.poll_nse_corporate_action_rss \
  --output-dir data/corporate_actions/rss
```

Each run stores:
- `source_original.xml`: exact bytes received from NSE.
- `observations.json`: parsed channel and item fields, preserving title, description, link, GUID and publication date text.
- `manifest.json`: retrieval time, payload checksum, HTTP metadata and item count.

The legacy utility does not resolve identities, normalize events, persist to PostgreSQL or deduplicate across runs. The old `.github/workflows/nse-corporate-action-rss.yml` is a manually triggered artifact-only workflow; it is not the automated durable pipeline.

## Identity and normalization policy

- Do not map a company name to a security using fuzzy matching.
- Use exact normalized company name + series where the RSS supplies series.
- If series is absent, resolve by exact issuer name only when it maps to exactly one valid instrument in the dated security-master snapshot.
- Ambiguous and unmatched identities remain quarantined.
- Normalize dividend and share-capital terms only when the source wording is explicit; retain the original purpose text and normalization rule.
- Do not treat a missing RSS item as evidence that no event exists.

## Operational boundary

The automated code and CI are implemented, but a passing CI run does not prove production operation. The current Neon development branch still requires migrations 004–005 and a fresh ingestion/reconciliation run; the default production branch has no Atlas application tables. Production scheduling must remain blocked until the intended database, schema and `DATABASE_URL` secret are verified.
