# NSE Corporate Actions CSV ingestion

## Source and format

The official NSE Corporate Actions page provides a CSV download. The displayed equity export fields include symbol, company name, series, purpose, face value, ex-date, record date and book-closure dates. The NSE market-report documentation separately describes a corporate-action CSV report.

- UI/export entry point: https://www.nseindia.com/companies-listing/corporate-filings-actions
- Market-report documentation: https://www.nseindia.in/static/products-services/equity-market-data-reports-download

The export is not assumed to contain ISIN. The adapter resolves symbol/series against a supplied dated instrument snapshot. Company name is retained for audit only and is never an identity key.

## Normalization policy

- Preserve the source URL, original purpose text and deterministic source-record fingerprint.
- Parse a dividend only when the purpose explicitly states an INR amount per share.
- Parse a split only when the purpose explicitly states a face-value subdivision from an old face value to a new face value. The share multiplier is old face value / new face value.
- Do not classify bonus, rights, buyback, merger, demerger, interest, distribution or generic descriptions as dividends/splits.
- Route missing/ambiguous identity, missing dates and unsupported descriptions to a manual-review table.
- Never interpret an absent row as proof that an event did not occur.

## Identity resolution

Use the instrument snapshot appropriate to the event period. Match exact symbol and series when the snapshot has series. If series is blank in the snapshot, accept a symbol only when it resolves to exactly one matched ISIN. If multiple ISINs remain, route the row to review. Historical symbol changes require a historical identity snapshot or an independently verified mapping; do not use today's symbol list as a universal historical identity source.

## Output

The normalized event table conforms to the reconciliation engine's exchange schema:
`isin, ex_date, event_type, value, source_url, source_record_id, raw_description`.

The second output is a review queue containing the original source row and the reason it was not normalized. Review rows must not be dropped.

## Known limitation

The UI CSV export may change column labels or semantics. Unknown formats fail closed. This adapter is not an automated authenticated NSE API client and does not bypass access controls. Before production scheduling, test against fresh exports and retain the exact original CSV bytes with retrieval timestamp and checksum.
