# ATLAS Finance — data provider register

Last reviewed: 22 December 2026

This register distinguishes the source of a dataset from the software connector used to retrieve it. A connector being available in ChatGPT does not mean the same connector is available inside the deployed Streamlit application.

| Dataset | Current source/provider | Retrieval in current build | Data status | Main limitations |
|---|---|---|---|---|
| NIFTY 500 membership | Nifty Indices published constituent CSV: https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv | New scheduled GitHub Actions refresh validates exactly 500 unique symbols and 500 unique source-published ISINs, then commits a dated snapshot to `data/universe/` | Source-published membership; ISIN is the canonical identity and series is not inferred | Workflow is implemented but cannot run on the default branch until the PR is merged. Historical membership/effective-date and symbol-change history still need longitudinal validation. |
| NSE equity security master | NSE official equity CSV: https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv | GitHub Actions corporate-actions workflow | Exchange-published snapshot; 2,668 rows in the verified development run | Equity segment only; REIT/InvIT and other security segments require their respective official masters. Snapshot is point-in-time. |
| NSE corporate actions | NSE official RSS: https://nsearchives.nseindia.com/content/RSS/Corporate_action.xml | Scheduled GitHub Actions workflow | Rolling discovery feed | Not a complete historical master; items can be delayed or omitted. Independent spot-checking found a Bosch 3:1 bonus issue in BSE-derived records that was absent from the persisted NSE RSS candidates. No assumption that absence means no event. |
| DalalOS connected research data | DalalOS connector | ChatGPT-side research/spot-check only; not an ATLAS runtime source | Dataset-specific EOD/financial/announcement data with freshness metadata | A 500-symbol NIFTY 500 EOD quote availability audit returned 500/500 successful symbol records, all as of 21 Dec 2026. This proves symbol coverage, not current-session freshness. The 21 Dec 22:00 UTC freshness check reported overall stale, quote refresh price-feed-behind and quotes dataset degraded, while historical price history was healthy. Not a uniform live feed and not licensed for app redistribution through this connector. |
| Historical OHLCV, indicative quotes and action cross-checks | Yahoo Finance via `yfinance` | Streamlit provider adapter and daily corporate-action reconciliation workflow; scheduled NIFTY 500 coverage audit | Third-party; potentially delayed, EOD or indicative intraday | Not exchange-authorised; coverage, adjustments, timestamps and action completeness may vary. Yahoo split actions may not distinguish bonus issues. Redistribution/commercial rights for a public multi-user service are not established. |
| Company financial statements | Yahoo Finance via `yfinance` | Streamlit fundamental service | Third-party, unverified provider statements | Not a substitute for audited company filings; line-item coverage and period comparability vary. |
| Bank/NBFC operating metrics | Filing-linked JSON observations | User-supplied/provider-export workflow | Evidence-linked, reviewed/quarantined by schema | Direct scheduled DalalOS connector access is not available from the standalone Streamlit app. |
| BSE corporate actions | BSE Self Data Feed corporate-data API: https://marketdata.bseindia.com/ | Selected as the preferred direct exchange source; not yet connected to ATLAS runtime | Official BSE corporate-data product covering announcements, disclosures and corporate actions | Registration, KYC, plan selection, pricing and data agreements are required. API manuals/credentials must be obtained from the portal before implementing the transport adapter; no endpoint or payload is guessed. |
| Independent corporate-action cross-check | BSE-derived structured records accessed through DalalOS | ChatGPT-side research/validation only | Cross-check evidence, not an ATLAS runtime feed | Not currently ingested into the Streamlit application or the Neon event store. |
| Durable corporate-action storage and reconciliation evidence | Neon PostgreSQL `atlas-finance-dev` branch | GitHub Actions using the dedicated `ATLAS_DEV_DATABASE_URL` secret | Development-only; migrations 001–005 applied and schema-verified | Development currently has 14 ingestion runs, 3 observations, 3 candidates and 0 reconciliation runs. Migration 006 adds private portfolio tables but has not been applied. The production branch has no Atlas application tables and has not been migrated. |

## Licensed provider evaluation

| Candidate | Relevant coverage | Assessment for ATLAS |
|---|---|---|
| BSE Self Data Feed | Official BSE equity/reference data and Corporate Data APIs, including corporate actions | Preferred direct BSE source for corporate-action completeness. Requires registration/KYC, selected data plans and signed pricing/data agreements. Obtain the API manual and trial credentials before coding the vendor-specific adapter. |
| Global Datafeeds | NSE/BSE market data and Fundamental Data APIs, including corporate actions, announcements and financials | Technically strong for a 500-symbol universe. Corporate Actions are EOD with 30 days of history. Published API terms restrict APIs to individual/personal use; commercial use requires separate exchange agreements and fees. Not eligible for a public multi-user deployment until written commercial rights are secured. |
| TrueData | Authorised NSE/BSE/MCX market-data APIs and corporate/fundamental data | Strong alternative for market-data transport and corporate data. Obtain exact segment entitlements, history depth, API limits, end-user display and redistribution rights in a written quote. |
| NSE Data & Analytics direct | Official NSE real-time, EOD/historical and Corporate Data products | Authoritative direct route. Published 2026 domestic pricing lists EOD Capital Market data at ₹1,00,000/year per site, EOD Corporate Data at ₹5,00,000/year per site and full Corporate Data at ₹10,60,000/year via dedicated leased line (taxes/other charges may apply). Website/mobile are separate display media; confirm exact downstream rights and any additional-medium fee in writing. |

**Recommended procurement path:** request a BSE Self Data Feed trial and a written public-display licence quote for the EOD Corporate Action via Internet product. The published ₹5 lakh EOD / ₹6 lakh continuous tariff is not, by itself, proof of open-website redistribution rights; the separate BSE Corporate Data (all 3) open-user website/mobile redistribution row is ₹12 lakh/year continuous, with no EOD option listed. In parallel, request a commercial/public-platform quote from TrueData and Global Datafeeds for NSE/BSE prices. Their ordinary API plans are not sufficient for public multi-user redistribution. Compare the BSE terms with NSE's ₹1 lakh EOD Capital Market + ₹5 lakh EOD Corporate Data route; full NSE Corporate Data is a separate ₹10.6 lakh/year leased-line product. Select only after confirming (1) exchange authorization, (2) written public/client display and redistribution rights, (3) caching and historical storage rights, (4) corporate-action revision/cancellation history and backfill, (5) 500-symbol concurrency/rate limits, and (6) SLA and support. No vendor has been purchased or approved yet.

## Source and usage rules

1. Every displayed market value must retain provider, retrieval time, observation time and a freshness label where available.
2. Yahoo Finance values must never be labelled exchange-authorised live prices.
3. Missing provider observations remain missing; they are not zero-filled.
4. Adjusted close is required for historical total-return analysis. Raw close is used for current mark-to-market valuation.
5. Corporate-action identity uses exact normalized issuer name plus series where supplied by NSE RSS; if series is absent, exact issuer-name resolution is allowed only when it maps to one valid instrument in the versioned NSE security-master snapshot. Ambiguous and unmatched rows are quarantined.
6. Corporate-action economics are normalized only when explicit source wording supports the value or ratio.
7. RSS is discovery, not completeness. Provider-only and exchange-only events must remain visible during reconciliation.
8. No undocumented private endpoint, proprietary scrape or credential is part of the approved source contract.
9. Before public production, verify provider terms for commercial use, storage, caching and redistribution. A user-facing disclaimer does not grant data rights.
10. Production migration and provider-secret changes require an explicit release operation; development verification must not be described as production readiness.

## Operational references

- Corporate-actions ingestion and schema: `docs/AUTOMATED_NSE_CORPORATE_ACTIONS.md`
- Fundamental screener validation: `docs/FUNDAMENTAL_SCREENER_VALIDATION.md`
- Bank/NBFC screening: `docs/BANK_NBFC_SCREENING.md`
- Filing-linked operating metrics: `docs/OPERATING_METRICS_INGESTION.md`
- Current limitations and release gates: `docs/IMPLEMENTATION_ROADMAP.md`
