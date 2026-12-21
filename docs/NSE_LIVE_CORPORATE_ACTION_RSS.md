# Live NSE Corporate Actions RSS ingestion

## Official source

NSE lists a dedicated **Corporate Actions** RSS feed on its official RSS page:

- Feed URL: https://nsearchives.nseindia.com/content/RSS/Corporate_action.xml
- NSE RSS directory: https://www.nseindia.in/static/rss-feed

NSE describes RSS as a way to receive fresh corporate information without repeatedly visiting the website. NSE also cautions that delivery may be delayed by online service providers. The feed is therefore a live monitoring/discovery input, not a guaranteed tick-by-tick feed or a certified complete historical master.

## Run locally

```bash
python -m scripts.poll_nse_corporate_action_rss \
  --output-dir data/corporate_actions/rss
```

Each run stores:
- `source_original.xml`: exact bytes received from NSE.
- `observations.json`: parsed channel and item fields, preserving title, description, link, GUID and publication date text.
- `manifest.json`: retrieval time, payload checksum, HTTP metadata and item count.

## Identity and normalization policy

This first live-ingestion stage deliberately stores raw observations only.

- Do not map a company name to a security using fuzzy matching.
- Do not infer an ISIN, symbol, event type, dividend amount, split ratio or completeness from the RSS headline.
- Do not treat a missing RSS item as evidence that no event exists.
- Resolve a security only when a source detail provides an exact symbol/series or an independently verified identifier against a dated instrument snapshot.
- Normalize event economics only after the underlying official record supports them.

The NSE Corporate Actions page also exposes a downloadable CSV, and NSE documentation describes a structured symbol-wise/series-wise corporate-action report. Those are useful for structured reconciliation, but the RSS feed is the automated live discovery source for this milestone.

## Operational boundary

This module is a fetcher and parser, not yet a scheduled production ingestion service. It does not write to a durable database, deduplicate across polling runs, backfill missed items, or certify feed completeness. Add scheduling only after a successful live smoke test and an explicit retention/storage decision. Streamlit Community Cloud's local filesystem must not be treated as durable storage.
