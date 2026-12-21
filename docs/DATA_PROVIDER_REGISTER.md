# ATLAS Finance — data provider register

Last reviewed: 22 December 2026

This register distinguishes the source of a dataset from the software connector used to retrieve it. A connector being available in ChatGPT does not mean the same connector is available inside the deployed Streamlit application.

| Dataset | Current source/provider | Retrieval in current build | Data status | Main limitations |
|---|---|---|---|---|
| NIFTY 500 membership | Nifty Indices published constituent CSV | Snapshot retrieved through the connected DalalOS source; stored in `data/universe/` | Point-in-time snapshot dated 21 Dec 2026 | No scheduled in-app refresh; historical membership/effective-date and symbol-change history incomplete. |
| NSE equity security master | NSE official equity CSV: https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv | GitHub Actions corporate-actions workflow | Exchange-published snapshot; 2,668 rows in the verified development run | Equity segment only; REIT/InvIT and other security segments require their respective official masters. Snapshot is point-in-time. |
| NSE corporate actions | NSE official RSS: https://nsearchives.nseindia.com/content/RSS/Corporate_action.xml | Scheduled GitHub Actions workflow | Rolling discovery feed | Not a complete historical master; items can be delayed or omitted. Independent spot-checking found a Bosch 3:1 bonus issue in BSE-derived records that was absent from the persisted NSE RSS candidates. No assumption that absence means no event. |
| Historical OHLCV, indicative quotes and action cross-checks | Yahoo Finance via `yfinance` | Streamlit provider adapter and daily corporate-action reconciliation workflow | Third-party; potentially delayed, EOD or indicative intraday | Not exchange-authorised; coverage, adjustments, timestamps and action completeness may vary. Yahoo split actions may not distinguish bonus issues. Redistribution/commercial rights for a public multi-user service are not established. |
| Company financial statements | Yahoo Finance via `yfinance` | Streamlit fundamental service | Third-party, unverified provider statements | Not a substitute for audited company filings; line-item coverage and period comparability vary. |
| Bank/NBFC operating metrics | Filing-linked JSON observations | User-supplied/provider-export workflow | Evidence-linked, reviewed/quarantined by schema | Direct scheduled DalalOS connector access is not available from the standalone Streamlit app. |
| BSE corporate actions | BSE corporate-data product: https://marketdata.bseindia.com/ | Not connected to ATLAS runtime; DalalOS BSE-derived records used for independent spot checks only | Independent exchange-derived cross-check evidence | BSE's official data portal requires registration/KYC and data-plan selection. A licensed feed or approved provider integration is needed before automated in-app ingestion; do not replace it with undocumented endpoints or an unapproved scrape. |
| Independent corporate-action cross-check | BSE-derived structured records accessed through DalalOS | ChatGPT-side research/validation only | Cross-check evidence, not an ATLAS runtime feed | Not currently ingested into the Streamlit application or the Neon event store. |
| Durable corporate-action storage and reconciliation evidence | Neon PostgreSQL `atlas-finance-dev` branch | GitHub Actions using the dedicated `ATLAS_DEV_DATABASE_URL` secret | Development-only; migrations 001–005 applied and schema-verified | Development currently has 14 ingestion runs, 3 observations, 3 candidates and 0 reconciliation runs. The production branch has no Atlas application tables and has not been migrated. |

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
