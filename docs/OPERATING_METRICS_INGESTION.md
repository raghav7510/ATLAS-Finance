# Filing-linked operating-metric ingestion

## Purpose

The Fundamental Screener includes an import path for structured operating-metric responses exported from a connected data provider. The current ATLAS Streamlit deployment does not possess the ChatGPT/DalalOS connector credentials or runtime, so this is a validated import workflow, not a direct in-app DalalOS API integration.

## Supported observation keys

- Bank and lending-NBFC common metrics: `net_interest_margin`, `gnpa_ratio`, `nnpa_ratio`, `pcr`, `credit_cost`, `crar`, `tier1_ratio`, `tier2_ratio`, `cet1_ratio`.
- Lending-NBFC additional operating metrics: `aum`.
- Supporting denominator field where supplied: `average_interest_earning_assets`.

The normalizer reads the source response's `data.metrics[]` records and uses `canonical.value` / `canonical.unit` where present. It retains the source metric ID, as-of date, disclosure date, scope, frequency, basis, book, loan base, asset base, filing URL or source filing ID, page, quote, confidence, cache timestamp and comparability note.

## Ingestion gates

A payload is rejected if its top-level status is not successful, the source marks it stale, or the metric array is absent. Individual observations are quarantined rather than silently accepted when:
- the metric key is not supported;
- the canonical value is missing or non-finite;
- the canonical unit is unsupported or not marked known;
- the observation date is missing;
- neither a filing URL nor source filing ID is present;
- source quote/evidence text is absent; or
- confidence is below the configured threshold. Where the source quote contains an unambiguous full date, it must agree with the structured observation date; conflicts are quarantined. Quotes with no full date remain flagged as not independently date-checkable.

The import is not a substitute for checking the underlying filing. A source filing ID is retained as an evidence identifier, not represented as a public URL. Some XBRL observations currently have no direct attachment URL in the structured response; they remain traceable by source ID and quote, but a direct clickable filing link is unavailable.

## Comparability

ATLAS preserves scope, frequency, basis, book, loan base and asset base on each observation. For example, standalone on-book XBRL GNPA and a presentation's consolidated GNPA must not be treated as one continuous series. NIM calculated on total assets is not interchangeable with NIM on average interest-earning assets. Quarterly and annual ratios are not interchangeable. Missing scope or basis is explicitly marked `unspecified`; it is not inferred.

The app displays the latest observation per distinct comparability key. Its strict cross-company comparison view includes only groups with at least two symbols and exact agreement on period end, unit, frequency, scope, basis, book, loan base and asset base. Any unspecified dimension excludes the row from cross-company comparison. This is deliberately conservative and can produce an empty comparison view when the source data lacks enough disclosure detail. It does not produce a composite bank/NBFC score from mixed dimensions.

## Current operational workflow

1. Retrieve a company's operating metrics from the connected structured-data source.
2. Save/export the raw successful JSON response.
3. In ATLAS → Fundamental Screener → Import filing-linked operating metrics, enter the NSE symbol and business group, upload the JSON and set the evidence-confidence threshold.
4. Review accepted and quarantined rows, inspect source evidence and export normalized observations.
5. Verify key values against the original filing before using them in investment research.

## Provider and deployment boundary

The DalalOS connector is available in the ChatGPT tool environment, not as a callable API inside the user's standalone Streamlit deployment. No private API key, endpoint or undocumented access method has been embedded in ATLAS. Direct automated refresh requires an authorised provider API and an explicit entitlement/credential arrangement. Until then, this connector-export import is the supported bridge; it is not advertised as automatic background ingestion.

The source freshness endpoint may report a healthy scheduler while individual datasets carry warnings. Every payload's own `stale`, `as_of`, `cached_at`, metric-level source dates and evidence fields must be evaluated. A healthy global refresh status does not prove every metric is current.
