# NSE RSS parser: live-format validation

## Evidence fixture

The parser is regression-tested against `tests/fixtures/nse_corporate_actions_rss_sample.xml`, captured from the official NSE Corporate Actions RSS endpoint by the GitHub Actions manual workflow on 21 December 2026. Its exact payload checksum is asserted by the fixture test at runtime.

The observed response contained three items: GAIL interim dividend, Bosch face-value subdivision and Shivalik Bimetal bonus. These are source descriptions, not yet reconciled event records.

## Extracted fields

- Company display name and ex-date are parsed from the item title.
- The pipe-delimited description is split into exact source fields such as series, purpose, face value and record date.
- Purpose text is retained verbatim. This parser does not yet convert it into event economics.
- No symbol or ISIN is inferred from company name.
- RSS publication and channel build timestamps are retained as timezone-unqualified local wall-clock values when they use the observed `DD-Mon-YYYY HH:MM:SS` format. They are not converted to UTC or assumed to be IST.
- Standard timezone-aware RFC 822 timestamps continue to normalize to UTC.

## Why timezone is not guessed

The captured NSE response has `pubDate=21-Dec-2026 06:12:14` and `lastBuildDate=21-Dec-2026 18:01:19`, without an offset or timezone identifier. HTTP `Date` is UTC, but that does not prove the timezone of those XML fields. Atlas retains the raw text and naive parsed wall-clock value until NSE documents or otherwise verifies the timezone.

## Next integration boundary

The RSS feed is discovery only. To reconcile a specific security, Atlas still needs an exact symbol/series or ISIN from a trusted NSE detail source and a dated instrument identity mapping. The RSS feed's company-name string must not be fuzzy-joined to the instrument master.
