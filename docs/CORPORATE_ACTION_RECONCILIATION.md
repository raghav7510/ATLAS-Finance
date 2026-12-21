# Corporate-action reconciliation design

## Objective

Compare third-party Yahoo Finance dividend and stock-split observations with independently sourced exchange or issuer records. The output is an auditable exception report, not a claim that either source is infallible.

## Source policy

1. Prefer NSE/BSE exchange corporate-action records and exchange notices.
2. Issuer filings may supplement an exchange record when the exchange record is incomplete; retain the issuer document URL and filing identifier.
3. Do not use undocumented JSON endpoints as a production integration contract.
4. Do not treat a missing provider field or missing exchange row as proof that no corporate action occurred.
5. Preserve raw source files and source URLs outside the derived report so a reviewer can reproduce each row.

NSE's Corporate Actions page exposes a search and CSV export. The displayed fields include symbol, company, series, purpose, face value, ex-date, record date and book-closure dates. The purpose is free text; a human-reviewed normalization step is required before comparing numeric amounts or ratios. NSE Clearing's market-report documentation also describes a corporate-action report with symbol/series and relevant dates. BSE provides corporate-data products and publishes corporate-action notices.

## Normalized event contract

The reconciliation function accepts two normalized tables.

### Exchange events

Required columns:

| Column | Meaning |
| --- | --- |
| `isin` | 12-character security identifier; required for identity matching |
| `ex_date` | Exchange ex-date in India local calendar date |
| `event_type` | `dividend` or `stock_split` |
| `value` | Dividend: INR per share. Split: new shares per old share |
| `source_url` | Direct exchange/issuer source URL |
| `source_record_id` | Exchange notice or source row identifier |
| `raw_description` | Original purpose/subject text, unchanged |

Do not derive a split ratio from a face-value description unless the share-capital terms support that calculation. Bonus, rights, consolidation, merger, demerger and other event types remain outside automatic comparison until their economics are modelled explicitly.

### Provider events

Required columns:

| Column | Meaning |
| --- | --- |
| `symbol` | Canonical NSE symbol mapped through the dated instrument snapshot |
| `date` | Provider action date |
| `event_type` | `dividend` or `stock_split` |
| `value` | Provider-reported amount or split multiplier |
| `provider` | Provider name |
| `retrieved_at` | Retrieval timestamp |

Provider symbols are mapped to ISIN using the persisted NIFTY 500 instrument snapshot. Do not join on company name or fuzzy symbol similarity.

## Matching and statuses

Match only on `ISIN + ex-date + event type`.

- `matched`: both sources contain one event and numeric values agree within the explicit tolerance.
- `value_mismatch`: same identity/date/type, but values differ beyond tolerance.
- `exchange_only`: event exists in exchange input but not provider input.
- `provider_only`: event exists in provider input but not exchange input.
- `ambiguous_exchange` / `ambiguous_provider`: duplicate candidate records; require review.
- `unverified_identity`: provider symbol cannot be mapped to a valid ISIN.
- Unsupported event types are not silently coerced into dividends or splits.

Default tolerances are ₹0.01 per share for dividends and 1e-8 for split multipliers. These are comparison tolerances, not assertions about exchange or provider rounding policies.

## Important boundaries

- A match means the normalized observations agree; it does not prove adjusted-close methodology.
- A mismatch is an investigation flag, not automatic evidence that Yahoo or the exchange is wrong.
- The exchange source may publish revised/corrected records. Preserve source record identifiers and avoid collapsing revisions without review.
- Corporate actions can be announced, revised, cancelled or have multiple relevant dates. The normalized input must use the effective ex-date and retain the original description.
- The reconciliation engine supports dividends, stock splits, bonus issues and share consolidations when both normalized inputs explicitly identify the same event type. Yahoo Finance currently supplies dividend and stock-split fields; its stock-split field may not distinguish a bonus issue from a conventional split, so it is treated as cross-check evidence rather than definitive classification.
- This reconciliation does not independently calculate or certify Yahoo's adjusted-close series.

## Operational workflow

1. The scheduled NSE ingestion workflow automatically retrieves the official Corporate Actions RSS feed and the official equity security master, validates both sources, and persists the raw payloads and normalized observations in PostgreSQL.
2. The deterministic normalizer resolves only exact, unambiguous issuer identity and explicit economic terms. Ambiguous identity or purpose text is retained for exceptional review; it is not silently guessed.
3. The daily reconciliation workflow fetches Yahoo Finance history for symbols with normalized, identity-resolved NSE events and maps provider symbols through the latest validated security-master snapshot.
4. Provider request failures or missing corporate-action fields are retained as unavailable coverage and are not mislabeled as exchange-only events.
5. Inspect all non-matched statuses and preserve the source URLs, raw descriptions, retrieval timestamps and provider provenance.
6. Use official NSE/BSE exports or issuer notices as supplemental evidence when the rolling RSS feed omits an event, when a source record is revised, or when a candidate requires manual review. This is an exception path, not the recurring ingestion mechanism.
7. Persist provider observations, coverage and reconciliation results in PostgreSQL; publish a diagnostic JSON artifact. Never promote an event to independently verified based solely on a provider observation.

## Portfolio accounting integration

- Verified official NSE events with exact ISIN identity and explicit normalized economic units are applied chronologically through the FIFO ledger before post-ex-date transactions are processed. This supports sells after a split/bonus without creating artificial negative inventory.
- Total lot cost basis is conserved across share-count changes; average cost is recomputed from adjusted quantity.
- Dividend entitlements are calculated separately and are not posted to cash automatically. They must be reconciled against broker-statement dividend credits to prevent double counting.
- Events for unmapped ISINs, non-normalized descriptions, unverified identities or unsupported units are not applied.
- A dividend and share-count action for the same ISIN/ex-date is quarantined unless the entitlement share basis is explicitly established from the source disclosure.
- The accounting adapter currently consumes only normalized, resolved official NSE RSS candidates. BSE-derived events are not yet ingested; RSS absence does not prove that no corporate action occurred.

## Official source entry points

- NSE Corporate Actions: https://www.nseindia.com/companies-listing/corporate-filings-actions
- NSE Data Portal Corporate Actions: https://data.nseindia.com/corporate-actions
- NSE Clearing market data/report descriptions: https://www.nseindia.in/static/products-services/equity-market-data-reports-download
- BSE Self Data Feed (corporate data product): https://marketdata.bseindia.com/
- Example BSE corporate-action notice: https://www.bseindia.com/xml-data/corpfiling/AttachHis/7166e474-2db1-43de-b351-0798a0bed8a1.pdf

Source access and formats may change. Verify the source page and the actual exported file before each production run.
