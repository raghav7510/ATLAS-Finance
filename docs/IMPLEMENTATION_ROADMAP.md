# ATLAS Finance — Repository Audit & Implementation Roadmap

**Planning baseline:** 22 December 2026  
**Repository:** `raghav7510/ATLAS-Finance`  
**Default branch:** `main`  
**Deployment target:** Existing Streamlit Community Cloud application  
**Product decisions:** NIFTY 500 coverage; hybrid data strategy; delayed/EOD market data initially; retain Streamlit architecture and current ATLAS visual identity.

---

## 1. Executive decision

ATLAS will remain a Streamlit application during this programme. The implementation will be modularised inside the existing repository rather than replaced with a separate frontend or a new repository. The first objective is reliable NIFTY 500 data and research workflows, not a large number of empty screens.

The product will have six primary workspaces:

1. Home — market overview and market monitor combined.
2. Stock Intelligence — search and full company research.
3. Portfolio Review — holdings, performance, risk and improvement analysis.
4. Market Scanners — fundamental, technical and event-driven discovery.
5. Watchlist & Alerts — saved instruments and rule-based monitoring.
6. Services & About — methodology, data sources, disclosures and product information.

Terms, privacy and risk disclosures belong in the footer, not primary navigation.

## 2. Repository audit — current observed state

Audit performed against the current `main` branch.

### 2.1 Repository structure

| Path | Current purpose / observation |
|---|---|
| `app.py` | Main Streamlit application; approximately 52 KB and contains UI, market retrieval, import parsing, portfolio analytics and page routing in one module. |
| `atlas/engine.py` | Existing reusable portfolio, risk, Monte Carlo, backtest and CSV validation functions. |
| `static/atlas.css` | Existing ATLAS styling and market ticker/floating terminal styling. |
| `assets/app.js` | JavaScript for a separate static-page portfolio experience; not the Streamlit app's main interaction layer. |
| `assets/style.css` | Styling for the separate static HTML experience. |
| `index.html` | Separate static website artifact. Streamlit Community Cloud runs `app.py`; this file is not the deployed app entry point. |
| `data/` | Currently contains a portfolio import template. |
| `tests/test_engine.py` | Four small tests for demo data, portfolio metrics, risk metrics and backtesting. |
| `.github/workflows/ci.yml` | Python compile check. |
| `.github/workflows/tests.yml` | Pytest workflow. |
| `.streamlit/config.toml` | Dark theme, static serving enabled, upload size set to 50 MB. |
| `requirements.txt` | Streamlit, Pandas, NumPy, Plotly, yfinance, openpyxl and xlrd. |
| `.python-version` | Python 3.11. |

### 2.2 Existing functionality

- Streamlit navigation currently exposes Home, Portfolio Review, Services and About.
- Home includes index and constituent quote retrieval, market breadth, constituent table and leaders/laggards.
- The current hard-coded equity universe is NIFTY 50, not NIFTY 500.
- Market quote retrieval is implemented with yfinance using 5-minute and daily fallbacks. This must be described as indicative/delayed/third-party data, not an exchange-authorised live feed.
- Portfolio uploads support CSV and Excel, broker worksheet header detection, column alias mapping and duplicate-symbol consolidation.
- Portfolio Review calculates allocation, cost basis, P&L and some historical risk diagnostics from downloaded prices.
- Risk ranking is relative to the imported holdings and based on volatility and drawdown; it is not a fundamental stock-quality score.
- Historical portfolio performance is a current-weight proxy, not a transaction-based, time-weighted account return.
- No persistent transaction ledger, user database, authentication, broker integration, licensed exchange feed or production alert delivery is established.

### 2.3 Quality and architecture findings

**P0 — correctness and trust**
- The app has one large module containing UI, provider calls, parsing and analytical logic. This increases regression risk and makes independent testing difficult.
- Current data retrieval is tied directly to yfinance. There is no provider-neutral interface, source registry, freshness contract or instrument master.
- The application now loads its stock universe from a validated NIFTY 500 membership snapshot, with no hard-coded NIFTY 50 fallback. A weekly Nifty Indices CSV refresh and observed membership-diff workflow are implemented but will run only after PR #24 is merged. The source CSV does not publish a distinct effective date; snapshots are therefore labelled by observation date, not an invented effective date.
- Quote records need explicit exchange/session timestamps, data age, provider attribution and a consistent delayed/EOD label.
- Portfolio price coverage, corporate actions, missing observations and adjusted/unadjusted price semantics need explicit treatment.
- The import path needs broker-specific fixtures and regression tests, including the supplied holdings workbook layout.

**P1 — analytical completeness**
- No individual stock research service exists yet.
- No fundamental statements/ratios/valuation pipeline exists.
- No sector and peer classification service exists.
- No event/news ingestion or entity matching exists.
- Portfolio return attribution and transaction-ledger accounting are not implemented.
- Existing risk metrics need methodology review and tests for sparse histories, missing symbols, non-synchronous returns and portfolio coverage.

**P2 — experience and maintainability**
- Navigation and module layout need to expand without changing the established dark navy / blue accent / ATLAS identity.
- Streamlit app and static HTML artefact should have explicitly separate roles; avoid accidentally deploying or testing the wrong entry point.
- CSS is partly embedded in `app.py` and partly in `static/atlas.css`; consolidate the design system and remove conflicting legacy selectors only after visual regression review.
- The existing CI compiles only `app.py`; add package-wide compile, lint/type checks where practical, tests and app smoke tests.
- Streamlit Community Cloud deployment and browser behaviour must be verified separately from GitHub Actions.

### 2.4 Immediate architecture constraints

- Keep Streamlit as the deployed application and `app.py` as the entry point.
- Do not introduce a mandatory separate FastAPI server in this phase.
- Keep analytical and data services in importable `atlas/` modules.
- Keep provider credentials in Streamlit secrets/environment variables; never commit secrets.
- Use delayed/EOD data initially. Do not label yfinance quotes as live exchange data.
- Do not scrape proprietary website endpoints or redistribute data without the required rights.
- NIFTY 500 means the effective constituent universe with membership history and source metadata, not simply 500 manually typed symbols.
- No made-up prices, financial metrics, ratings, analyst targets or portfolio values.

## 3. Target repository structure

The structure below is an incremental target. Existing working code should be moved in small, tested steps.

```text
ATLAS-Finance/
├── app.py
├── atlas/
│   ├── __init__.py
│   ├── config.py
│   ├── instruments/
│   │   ├── master.py
│   │   └── universe.py
│   ├── data/
│   │   ├── contracts.py
│   │   ├── freshness.py
│   │   ├── cache.py
│   │   └── providers/
│   │       ├── base.py
│   │       ├── yfinance_adapter.py
│   │       └── licensed_adapter.py
│   ├── market/
│   │   ├── quotes.py
│   │   ├── history.py
│   │   ├── breadth.py
│   │   └── sectors.py
│   ├── technical/
│   │   ├── indicators.py
│   │   ├── signals.py
│   │   └── pivots.py
│   ├── fundamentals/
│   │   ├── statements.py
│   │   ├── ratios.py
│   │   ├── valuation.py
│   │   └── peers.py
│   ├── portfolio/
│   │   ├── ingestion.py
│   │   ├── ledger.py
│   │   ├── performance.py
│   │   ├── risk.py
│   │   └── attribution.py
│   ├── research/
│   │   ├── events.py
│   │   ├── news.py
│   │   └── scoring.py
│   └── engine.py
├── pages/                  # Optional only if Streamlit multipage routing is adopted
├── static/
│   └── atlas.css
├── data/
│   ├── templates/
│   └── reference/          # Only redistributable/reference data
├── tests/
│   ├── fixtures/
│   ├── unit/
│   ├── integration/
│   └── smoke/
├── docs/
│   ├── IMPLEMENTATION_ROADMAP.md
│   ├── DATA_DICTIONARY.md
│   ├── DATA_PROVIDER_REGISTER.md
│   └── METHODOLOGY.md
├── .streamlit/config.toml
├── requirements.txt
└── README.md
```

Do not create all directories as empty placeholders. Add each module when its first tested implementation is ready.

## 4. Phased implementation plan

### Phase 0 — Audit, correctness baseline and release gates

**Scope**
- Freeze the current design baseline and capture screenshots of Home and Portfolio Review.
- Confirm the real Streamlit entry point and Community Cloud branch/configuration.
- Add test fixtures for supported broker workbooks, including multi-sheet and title/summary rows.
- Add tests for import mapping, duplicate holdings, missing cost basis, invalid rows and empty files.
- Add tests for portfolio calculations, missing price coverage, date alignment and risk calculations.
- Make CI compile all Python modules and run the full test suite.
- Document the current data provider, timestamp and delayed-data limitations.

**Exit criteria**
- Existing upload regression tests pass.
- No empty portfolio causes an exception.
- All current workflows pass.
- No misleading live-data labels.
- Baseline screenshots and known defects are documented.

### Phase 1 — NIFTY 500 instrument master and data contracts

**Scope**
- Define canonical instrument identity: exchange, symbol, company name, ISIN, instrument type and currency.
- Add NIFTY 500 constituent import with source, retrieval timestamp and effective membership date.
- Support symbol changes, delisted/renamed instruments and historical membership.
- Define standard quote, OHLCV, financial statement and corporate-event schemas.
- Define provider status: delayed, end-of-day, stale, unavailable or licensed real-time.
- Add provider-neutral adapter interfaces and caching rules.

**Exit criteria**
- Universe count and constituents reconcile to the chosen source snapshot.
- Duplicate symbols and unresolved mappings are surfaced.
- Every returned quote has a provider, timestamp and freshness status.
- No provider-specific fields leak into the UI contract.


### Phase 1 implementation status — 20 December 2026

Implemented and covered by regression tests:
- NIFTY 500 constituent snapshot normalisation with source hash, retrieval timestamp and effective date.
- HTTPS constituent-source adapter and atomic snapshot/manifest persistence.
- Canonical NSE security-master normalisation using ISIN as the primary identity.
- Strict constituent reconciliation: a supplied ISIN is authoritative; symbol+series fallback is permitted only when the constituent ISIN is absent.
- Reproducible build command: `python -m atlas.universe_build --constituents <csv> --security-master <csv> --snapshot-date YYYY-MM-DD --retrieved-at <timezone-aware-ISO> --constituent-source-url <https-url> --master-source-url <https-url>`.
- Output includes the joined 500-member universe, normalized security master, unresolved/ambiguous report and JSON provenance manifest. Unresolved rows are retained.

Initial source-file validation:
- Uploaded constituent snapshot: 500 rows and 500 unique symbols.
- Uploaded NSE equity master: 2,658 rows.
- 497 constituent records matched by symbol+series with exact ISIN agreement.
- Three `RR` REIT constituents (BAGMANE, BIRET and EMBASSY) are not in the supplied equity-only master and remain unresolved. They require the appropriate REIT/security segment master; do not infer their identity from symbol alone.
- The source snapshot also contains one `BE` constituent, which is represented in the supplied master.

Provider evaluation:
- DalalOS connection is working. Its freshness endpoint reported no globally stale jobs at the check time, but surfaced warnings and several dataset quality states marked invalid/degraded, including financials, quotes and price history. DalalOS must therefore be integrated by dataset with per-response freshness/provenance checks, not treated as uniformly clean or uniformly real-time.
- DalalOS quote documentation identifies its quote endpoint as end-of-day, not live intraday. This aligns with the current delayed/EOD product baseline.

**Phase 1 membership snapshot update — 21 December 2026**

- Retrieved the published NIFTY 500 membership as of 21 December 2026 through the connected DalalOS source, whose underlying membership source is Nifty Indices.
- Reconciled all 500 returned records: 500 unique NSE symbols, 500 unique valid ISINs, 500 resolved identities and zero unresolved/ambiguous records.
- BAGMANE, BIRET and EMBASSY are present with ISINs in this newer membership response. This supersedes the earlier 497/500 equity-master match result for the membership snapshot; it does not claim that the earlier equity-only NSE master contained REIT records.
- Added the dated membership CSV and provenance manifest under `data/universe/`. Canonical runtime identifiers use `NSE:<ISIN>`; the source does not provide series for every constituent, so series is deliberately left blank rather than inferred.
- Sector/industry metadata is available for 495 of 500 constituents. Missing classifications remain blank.
- Added a regression test requiring exactly 500 unique symbols/ISINs and 500 resolved instrument identities.

**Remaining Phase 1 gates:** run the scheduled source refresh, validate provider quote coverage and data freshness across all 500 instruments, and build a longer historical membership series. The static 500-member snapshot is not evidence of 500/500 usable price histories.

**Corporate-actions ingestion vertical slice — 22 December 2026**
- Added scheduled NSE RSS discovery with bounded HTTP retries, explicit source timestamps, raw payload hashes and fail-closed parsing.
- Added validated official NSE equity security-master retrieval (2,668 rows in the verified development run) and exact normalized company-name + series identity resolution. Ambiguous/unmatched rows remain quarantined.
- Added versioned SQL migrations, durable raw RSS/security-master payload retention, immutable security-master snapshot hashes, and idempotent observation/candidate persistence in the Neon development branch.
- Added operational health diagnostics for RSS freshness, last-successful security-master retrieval age, latest reconciliation age (36-hour threshold), identity resolution and manual-review counts. Repeated retrievals of identical master bytes update `last_seen_at` without changing the immutable payload hash.
- Identity resolution uses exact normalized company name + series where RSS supplies series; if series is absent, it accepts the exact issuer name only when it identifies one valid master instrument across all series. Multi-instrument matches remain quarantined.
- Added a database-backed reconciliation adapter: it loads only normalized and identity-resolved exchange candidates, derives an unambiguous symbol-to-ISIN map from the latest master snapshot, fetches Yahoo Finance action history for those symbols, and passes the observations to the deterministic reconciliation engine. Provider failures are excluded from exchange-only comparisons and retained as coverage failures.
- Added a daily post-market reconciliation workflow and migration 005. Provider action observations, per-symbol coverage, and reconciliation results are persisted as JSONB evidence in PostgreSQL; a diagnostic JSON report is also uploaded as a GitHub Actions artifact.
- Verified development data in Neon: 14 ingestion runs, 3 observations, 3 normalized candidates, 1 security-master snapshot and 2,668 master instruments. All three candidates were resolved (GAIL dividend, Bosch split, Shivalik Bimetal bonus). This is a persisted development snapshot, not evidence of continuous current ingestion.
- Latest development database audit (22 December 2026): migrations 001–005 are applied and schema-verified. The latest recorded ingestion and security-master retrieval were 40.6 and 50.0 minutes old respectively at the latest check, within the configured 60-minute thresholds. The reconciliation table exists but contains zero runs. The default `production` Neon branch contains no Atlas application tables.
- CI run #370 passed Python compilation, the full regression suite, Streamlit startup smoke test and PostgreSQL 16 migration/persistence integration after the reconciliation-quality health gates and dedicated development-secret routing were added.
- Independent structured corporate-action cross-check (DalalOS, BSE source, data as of 21 December 2026): GAIL's ₹5 dividend and SBCL's 2:1 bonus match the RSS candidates; Bosch's 10:2 split matches, but the structured source also reports a separate 3:1 Bosch bonus on the same ex-date that was not present in the RSS item. This is direct evidence that the RSS feed is not a complete corporate-action master and that reconciliation must report source-only events rather than treating RSS absence as proof no event exists.
- Extended the deterministic reconciliation engine to compare dividends, splits, bonus issues and share consolidations with explicit event-type aliases. A daily Yahoo Finance retrieval workflow and durable PostgreSQL persistence are implemented, including coverage and critical-exception failure gates, but no live reconciliation run has yet been persisted. Added FIFO open-lot preservation, exact-ISIN corporate-action adjustments and dividend-entitlement calculations for independently verified official NSE events. Dividend cash is not auto-credited, to avoid double-counting broker-statement payments. The known BSE-only Bosch bonus remains outside the NSE RSS candidate store.
- **Release boundary:** PR #24 remains draft and unmerged. Development migrations 001–005 are applied; private-workspace migration 006 is not. The development database has 14 ingestion runs, 3 observations, 3 candidates and 0 reconciliation runs. A fresh live ingestion and at least one live reconciliation are still required. GitHub Actions expects `ATLAS_DEV_DATABASE_URL`, but its presence/target is not verified. Private workspace activation additionally requires migration 006, an RLS-restricted `ATLAS_APP_DATABASE_URL` role and Streamlit OIDC secrets. Production has not been migrated or configured. BSE data access and market-data redistribution rights require contracts/credentials. Backup/restore, independent security and legal reviews remain outstanding. RSS is a rolling discovery feed, not a complete historical event master.


**Platform implementation update — 22 December 2026**
- Replaced the application's static NIFTY 50 stock list with the validated NIFTY 500 snapshot. Intraday polling is bounded to 50 symbols to control provider load; the broader universe uses daily bars.
- Added a weekly GitHub Actions refresh from the published Nifty Indices CSV. It validates 500 unique symbols and ISINs, stores dated snapshots and observed additions/removals, and refuses malformed, incomplete or date-regressing source data. The workflow has not yet executed from the default branch.
- Added a scheduled NIFTY 500 provider audit with explicit minimum gates of 90% symbol coverage and 85% last-session freshness. It retains JSON/CSV evidence and fails when thresholds are missed. No full-universe audit has yet run.
- Added a tenant-isolated private workspace implementation: OIDC subject identity, PostgreSQL RLS, portfolio transaction imports, holdings snapshots, duplicate-review rows, saved watchlists/scans, EOD price alerts, research notes and user-controlled workspace deletion. Migration 006 is separate from the ingestion migrations and has not been applied to Neon. OIDC and application database credentials are not configured.
- Added a broker statement reconciliation path: identical file hashes are idempotent; potential duplicate transactions from a different file are flagged for review and shown by source row. This is not yet a broker-specific parser catalogue or a complete back-office reconciliation service.
- Added an EOD alert evaluator for price and daily-change thresholds. Evaluation is user-initiated in the workspace; email, push and scheduled notification delivery are not configured.
- Added privacy/retention documentation, CodeQL, Dependabot, Streamlit XSRF/CORS protections and a 25 MB upload limit. Independent security review, backup/restore drills and legal review remain release gates.
- Added a deterministic corporate-action accounting layer that adjusts FIFO lots only for exact-ISIN, explicitly normalized and verified official NSE events. This is limited by NSE RSS completeness and does not automatically reconcile broker dividend cash.
- Provider procurement is not complete. A full 500-symbol NIFTY 500 EOD quote availability audit through DalalOS returned 500/500 successful symbol records, all as of 21 December 2026. This is 100% symbol availability but not fresh 22 December session coverage. The DalalOS freshness check (21 December 2026, 22:00 UTC) reported overall stale status; quote refreshes were marked price-feed-behind and the quotes dataset degraded, while historical price history was healthy. DalalOS/Yahoo data must not be presented as exchange-authorized real-time data or redistributed through ATLAS without a licence. A licensed vendor and written downstream display rights are required.
- Vendor research identifies BSE Self Data Feed as the direct BSE corporate-data route; its domestic tariff lists Corporate Action via Internet at ₹5 lakh/year EOD or ₹6 lakh/year continuous, before tax. A separate BSE Corporate Data (all 3) open-user website/mobile redistribution row is ₹12 lakh/year continuous, with no EOD option listed; the corporate-action API tariff alone is not proof of public redistribution rights. Global Datafeeds and TrueData ordinary APIs are personal-use only; public multi-user use requires separate written exchange agreements. NSE's 2026 domestic tariff lists EOD Capital Market data at ₹1 lakh/year per site, EOD Corporate Data at ₹5 lakh/year per site and full Corporate Data at ₹10.6 lakh/year via dedicated leased line, before taxes/other charges.
- CI run #477 passed Python compilation, the full regression suite, Streamlit startup smoke test and PostgreSQL 16 migration/persistence integration on the current functional PR head, including non-superuser RLS tests, broker import idempotency, holdings snapshots, workspace deletion and chronological corporate-action FIFO accounting. CodeQL run #50 also passed. Manual CI dispatch remains enabled.

### Phase 2 — Market data and Home terminal

**Scope**
- Fetch index and NIFTY 500 constituent EOD/delayed quotes.
- Add historical OHLCV retrieval and cache.
- Build Home index overview, market breadth, sector performance, heatmap, movers and volume activity.
- Build the slow top-edge market tape using the same quote service.
- Add search and navigation from market rows to stock profiles.
- Show data age and market-session status prominently.

**Exit criteria**
- Quotes, changes and timestamps are internally consistent.
- Missing symbols show unavailable rather than zero.
- Market breadth excludes missing observations.
- Data refresh is rate-limited and cached.
- Home remains responsive under partial provider failure.

**Phase 2 implementation status — current development build**
- Added provider-neutral MarketDataProvider, PriceHistory and DataProvenance contracts, with a Yahoo Finance adapter explicitly marked third-party and non-exchange-authorised.
- Added OHLCV validation, IST date normalization, adjusted-close validation, provider-reported dividend/split extraction and batch history retrieval.
- Home loads the dated reconciled NIFTY 500 snapshot for daily constituent quotes; the original liquid NIFTY 50 set and benchmark indices retain 5-minute history where the provider supplies it.
- Added quote availability, freshness and NSE-session coverage diagnostics; missing, stale and invalid observations are distinguished from zero.
- Streamlit caches market and historical data and labels the source as indicative/delayed rather than exchange-authorised real-time.
- **Still open:** 500/500 quote coverage parity, a licensed production provider, a formal rate-limit/cache policy across all data products, full sector heatmap/volume-quality validation and hosted-app performance checks.

### Phase 3 — Stock Intelligence: company and chart

**Scope**
- NIFTY 500 company search and instrument profile.
- Interactive OHLCV chart, selectable periods and timeframes supported by data.
- Volume and chart overlays.
- SMA/EMA, RSI, MACD, Bollinger Bands, ATR, ADX and pivot levels.
- Technical signal explanations with reproducible rules.
- Historical returns, volatility and drawdown.
- Watchlist add/remove.

**Exit criteria**
- Indicator outputs reconcile with independent test fixtures.
- Signals identify timeframe, input data and calculation timestamp.
- Chart never fabricates missing candles.
- No unsupported intraday intervals are displayed.

**Phase 3 implementation status — current development build**
- Added NIFTY 500 instrument selection with a clearly labelled NIFTY 50 fallback when no valid universe snapshot is available.
- Added daily OHLCV candlestick history for selectable 1y/2y/5y/max windows, plus SMA 20/50/200, EMA 12/26, RSI 14, MACD 12/26/9, Bollinger Bands, ATR, directional indicators, ADX and volume average.
- Warm-up observations remain missing; no forward filling or fabricated candles. Provider and retrieval/as-of timestamps are shown.
- Provider-reported dividends/splits are displayed only when the history response contains action fields; the UI labels this as unverified provider coverage.
- **Still open:** independent indicator parity fixtures against a second implementation, intraday chart entitlements, total-return chart adjustments, event overlays from the official corporate-actions pipeline, signal explainability beyond raw indicators and saved watchlists.

### Phase 4 — Stock Intelligence: fundamentals and company research

**Scope**
- Source-backed annual and quarterly income statement, balance sheet and cash flow.
- Normalised ratios, growth rates and margins.
- P/E, P/B and EV/EBITDA where inputs are valid.
- Shareholding and promoter pledge history where source data is available.
- Peer comparison and sector benchmarks.
- Corporate actions, earnings history and announcement timeline.
- Transparent fundamental quality and valuation assessments.

**Exit criteria**
- Every figure has period, unit, basis and source.
- Consolidated and standalone data are not mixed.
- Missing data is not imputed as zero.
- Scoring methodology and limitations are visible.
- No analyst consensus is displayed without a licensed/traceable source.

**Phase 4 implementation status — current development build**
- Added annual and quarterly Yahoo Finance statement retrieval with period labels, provider provenance and explicit missing-value handling.
- Added derived growth, profitability, leverage, cash-flow and return ratios, with methodology disclosures and no fabricated valuation multiples.
- Added bounded fundamental screening, sector-aware filter applicability and a separate bank/lending-NBFC metric workflow with source/evidence requirements.
- Added filing-linked operating-metric JSON normalization and quarantine of stale, unsupported, ambiguous-unit or low-confidence observations.
- **Still open:** automated source-verified filings ingestion, Yahoo-versus-filing numerical parity, full peer/valuation coverage, insurer-specific ratios and a licensed/traceable consensus source.

### Phase 5 — Portfolio Review 2.0

**Scope**
- Preserve the current holdings import workflow.
- Add transaction ledger for buys, sells, fees, taxes and cash flows.
- Define realised and unrealised P&L accounting method.
- Calculate time-weighted and money-weighted returns when source data permits.
- Benchmark comparison and contribution attribution.
- Position, sector, industry and factor concentration.
- Volatility, beta, drawdown, historical VaR and expected shortfall.
- Scenario and stress testing.
- Evidence-based rebalancing suggestions with explicit assumptions and estimated costs.

**Exit criteria**
- Ledger balances reconcile to imported statements.
- Returns reconcile to transaction/cash-flow test cases.
- Risk coverage is explicit.
- Rebalance recommendations show current and proposed weights, trade sizes and constraints.
- No trade is executed.

### Phase 5 implementation status — transaction-ledger foundation

Implemented in the existing Streamlit Portfolio Review workspace:
- Optional CSV transaction ledger with strict schema and action validation for BUY, SELL, DIVIDEND, DEPOSIT and WITHDRAWAL.
- FIFO lot accounting. Buy fees/taxes are capitalised into lot cost; sell fees/taxes reduce net proceeds.
- Rejects oversells and invalid transaction values; reports realised P&L, open positions/cost basis, dividends and ledger cash.
- Latest-price valuation leaves total equity and unrealised P&L unavailable when any open position lacks a price.
- XIRR uses investor-perspective deposits/withdrawals and terminal portfolio value on a conventional 365-day basis; valuation and transaction timestamps are normalised across timezones.
- CSV template download and in-app accounting disclosures.

**Still open:** transaction persistence, broker statement reconciliation, corporate actions, tax-lot alternatives, cash reconciliation against broker statements, transaction-date NAVs, true time-weighted return, benchmark attribution, sector/factor exposures and scenario stress tests. Current XIRR is only as reliable as the completeness of the uploaded ledger and terminal price coverage. Phase 5 is in progress, not complete.

### Phase 6 — Market Scanners

**Implementation status — first technical scanner delivered**
- Added a deterministic technical screening engine using validated daily OHLCV history.
- Supports trend classification using Close/SMA-50/SMA-200, RSI-14, MACD line versus signal and volume versus 20-day average.
- Requires 200 valid daily observations before including an instrument in the scanner results.
- Added an on-demand Streamlit Market Scanners workspace with filter conditions, coverage diagnostics and CSV export.
- Uses the reconciled NIFTY 500 universe when a verified snapshot is available; otherwise clearly labels the NIFTY 50 fallback.
- History retrieval is cached for six hours and can be manually refreshed.
- Scanner output is a rule-based discovery aid, not a recommendation or backtested strategy.

**Fundamental screener increment delivered**
- Added a deterministic screening engine over the existing statement normalisation and ratio calculations.
- Each run is capped at 25 explicitly selected companies; there is no automatic 500-company fan-out.
- Annual and quarterly modes are supported. Provider failures are isolated per company and shown in diagnostics.
- Results expose reported-period metrics and provider provenance; missing metrics remain unavailable and active filters exclude missing values.
- UI includes explicit revenue growth, net-profit growth, EBITDA margin, ROE, debt/equity and positive-FCF filters, plus CSV export.
- Yahoo Finance remains a third-party, unverified statement source. Sector-specific financial screening, valuation filters and composite scoring are not included.

**Cross-sector validation — initial sample completed**
- Reviewed FY2025-26 consolidated BSE-XBRL-derived data for Reliance Industries, Infosys, Hindustan Unilever, HDFC Bank and Cholamandalam Investment & Finance.
- Confirmed that banks/NBFCs require different metric applicability: their top line is total income and generic EBITDA/debt/equity/cash-flow filters are not cross-sector comparable.
- Identified a demerger-related comparability warning in Hindustan Unilever's FY26 growth series; positive prior-period bases alone do not guarantee like-for-like growth.
- Validation findings and source filing links are recorded in `docs/FUNDAMENTAL_SCREENER_VALIDATION.md`.
- This is a methodology cross-check, not a numerical parity test against captured Yahoo Finance payloads. Full NIFTY 500 and provider parity remain unvalidated.

**Sector-aware screening increment delivered**
- Added explicit classification for non-financial operating companies, banks, NBFCs, insurers, other financial institutions and unclassified issuers using available sector/industry metadata.
- Generic EBITDA margin, debt/equity and positive-FCF filters are restricted to non-financial operating companies; they are not applied to banks/NBFCs/insurers/other financial institutions.
- Financial companies retain limited revenue/top-line growth, net-profit growth and ROE filters. Unclassified companies receive only conservative growth filters until metadata is available.
- Streamlit now allows business-group selection and displays sector, industry, screening group and applicable filters with each result.
- Added regression tests for classification, metadata gaps and filter applicability.

**Bank and lending-NBFC screening increment delivered**
- Added a separate sector calculation engine for NIM, ROA, ROE, GNPA, NNPA, provision coverage and reported capital adequacy; NBFCs additionally support period credit cost.
- Ratios use supplied average balances. Quarterly credit cost is not annualised. Missing or non-positive denominators remain unavailable.
- Added a Streamlit CSV workflow and downloadable input template. Every row requires a source reference, statement scope, currency, unit scale, reporting frequency and period end. Mixed scopes, currencies, scales or frequencies within one issuer are rejected.
- Bank and NBFC filters operate on the latest supplied period per symbol. Generic industrial filters remain excluded for financial institutions.
- Added unit tests for formulas, missing data, invalid values, provenance, multi-company periods and filter behaviour.
- This is filing-referenced manual input, not automated regulatory-data ingestion or independent verification of transcription. See `docs/BANK_NBFC_SCREENING.md`.


**Filing-linked operating-metric import delivered**
- Added a strict JSON-response normalizer for source-linked bank/NBFC operating observations: NIM, GNPA, NNPA, PCR, credit cost, CRAR, Tier 1/Tier 2/CET1 and AUM.
- Preserves metric ID, source filing URL or filing identifier, source quote/page, confidence, reporting date, disclosure/cache timestamps, scope, frequency, book, loan base and asset base.
- Rejects stale payloads and quarantines unsupported metrics, ambiguous units, missing dates/evidence and low-confidence observations.
- Added Streamlit import, review, quarantine diagnostics and normalized CSV export, plus regression tests.
- **Integration boundary:** the ChatGPT/DalalOS connector is not callable from the standalone Streamlit deployment. Current workflow imports a raw provider JSON export; direct scheduled refresh requires an authorised API endpoint and credentials. No undocumented endpoint or private credential has been assumed. See `docs/OPERATING_METRICS_INGESTION.md`.
**Still open:** automated and source-verified bank/NBFC data ingestion, insurer-specific solvency/combined-ratio analysis, statement-scope/unit contracts for the generic Yahoo feed, corporate-action comparability, Yahoo-versus-filing numerical parity, valuation filters, liquidity/volume-quality checks, earnings/event scanners, saved scans and reproducibility against historical data snapshots.

**Scope**
- Fundamental filters.
- Technical filters.
- Earnings/event-driven filters.
- Custom scanner builder.
- Saved scans and CSV export.
- Result-to-stock-profile navigation.

**Exit criteria**
- Every scan has documented fields, operators and data timestamp.
- Scan results can be reproduced from the same input snapshot.
- No look-ahead bias in historical scanner evaluation.

### Phase 7 — Watchlists and Alerts

**Scope**
- Watchlists and saved research.
- Price, volume, technical, earnings and corporate-event triggers.
- Portfolio concentration and risk triggers.
- In-app alerts first; external delivery only after identity and notification infrastructure is ready.

**Exit criteria**
- Alert conditions are deterministic and testable.
- Duplicate notifications are controlled.
- Trigger time, data time and rule are visible.

### Phase 8 — Quant research and AI-assisted analysis

**Scope**
- Backtesting with costs, slippage and execution assumptions.
- Walk-forward and out-of-sample evaluation.
- Benchmark and factor comparison.
- Portfolio optimisation under explicit constraints.
- Monte Carlo and historical stress scenarios.
- AI summaries grounded in retrieved company and portfolio data, with citations and uncertainty.

**Exit criteria**
- No look-ahead or survivorship bias is silently ignored.
- Costs and corporate actions are modelled or clearly excluded.
- AI cannot invent unavailable metrics.
- Research outputs are reproducible and source traceable.

### Phase 9 — Production readiness

**Scope**
- Authentication and private workspaces.
- Secure secrets, encryption and session isolation.
- Retention, export and deletion controls.
- Backups, monitoring, error reporting and recovery.
- Data licensing review and source attribution.
- Security, performance and accessibility checks.
- Legal review of privacy, terms and financial-risk disclosures.

**Exit criteria**
- Security and privacy controls independently tested.
- Provider terms permit intended use.
- Recovery and monitoring procedures documented.
- Release can be rolled back.

## 5. Data provider strategy

The initial hybrid strategy has two stages.

**Stage A — development and delayed/EOD**
- Use the current third-party adapter only as an indicative development source.
- Clearly label source, timestamp and data delay.
- Keep provider-specific logic behind an adapter.
- Use historical datasets for indicator and portfolio testing.

**Stage B — licensed production data**
- Evaluate exchange-authorised or licensed providers for prices, historical OHLCV, fundamentals, shareholding, corporate actions and news.
- Compare coverage, timestamp, corporate-action handling, rate limits, redistribution rights, commercial use and pricing.
- Do not assume a broker API grants rights to redistribute data to all ATLAS users.
- Do not scrape Moneycontrol, Zerodha or Streak proprietary endpoints.

A provider decision is a formal gate. No live-data claim until the entitlement and latency are verified.

## 6. UI and design rules

- Preserve the current navy/blue ATLAS identity, typography and logo.
- Keep the top ticker fixed and slow; ticker values must come from the shared quote service.
- Use dense but readable market tables and clear financial units.
- Use a consistent 8/16/24/32 px spacing scale.
- One intentional blue accent; green/red reserved for market direction and risk status.
- Avoid excessive gradients, decorative AI-style cards and fabricated dashboard metrics.
- Make charts and tables responsive with horizontal overflow where needed.
- Every research module must have loading, empty, stale-data, partial-data and provider-error states.
- Navigation should not reset the user's portfolio analysis state.

## 7. Initial delivery order

The first implementation increment should not attempt to build all modules. It should deliver:

1. Phase 0 test and repository baseline.
2. Phase 1 instrument master and data contracts.
3. A minimal Phase 2 quote service using the existing data source, with explicit delayed/EOD labelling.
4. Home market terminal wired to that service.
5. A first Stock Intelligence profile with historical chart and technical indicators.

Only after these pass should fundamentals, ledger accounting and the full portfolio review expansion proceed.

## 8. Current known release limitations

- NIFTY 500 is backed by a dated 21 December 2026 membership snapshot. Historical membership, symbol/ISIN changes and automated reproducible membership refresh are not yet complete.
- Yahoo Finance remains a third-party delayed/EOD or indicative intraday source. It is not an exchange-authorised live feed, and redistribution/commercial rights for a public multi-user product are not established.
- The app has a provider-neutral OHLCV contract and quote-coverage diagnostics, but no licensed production market-data adapter.
- Fundamental statements and ratios are available through a bounded Yahoo Finance workflow; company filing verification, full peer/valuation coverage and cross-sector numerical parity are incomplete.
- The NSE corporate-actions workflow is a rolling RSS discovery feed, not a complete historical event master. Development persistence and migrations 001–005 are verified; no live provider-reconciliation run has yet been persisted. Independent BSE-derived spot checks found a Bosch 3:1 bonus issue absent from the NSE RSS candidates, confirming a source-coverage gap. A licensed BSE corporate-data feed or approved provider integration, official notice retrieval and portfolio price/lot adjustments remain outstanding.
- The deterministic reconciliation engine is connected to a daily Yahoo Finance cross-check workflow and stores provider observations, coverage and results in PostgreSQL. The workflow has not yet completed a live run in the development database. Yahoo is third-party evidence, not exchange certification; source-only, provider-only and critical mismatch statuses must remain visible.
- Portfolio Review has a CSV transaction-ledger foundation with FIFO lots and XIRR, but no persistent account database, broker reconciliation, true time-weighted return, benchmark attribution, complete tax-lot handling or corporate-action-adjusted accounting.
- Market scanners are rule-based and on-demand. Full historical reproducibility, walk-forward evaluation, costs/slippage and saved scans are incomplete.
- Watchlists, saved research, alerts, persistent workspaces and user authentication are not implemented. Session state is not a substitute for durable private user storage.
- NSE session-calendar coverage is currently bounded by the published calendar snapshot. Unsupported years (including 2027 until a verified calendar is added) must remain explicitly unknown rather than guessed.
- The corporate-actions Neon development branch has migrations 001–005 applied and schema-verified. Production database migration, production secret routing and production workflow activation are separate release operations and have not been performed.
- GitHub Actions verifies regression tests, PostgreSQL integration, compilation and Streamlit startup. Streamlit Community Cloud deployment, browser behaviour and the hosted application still require independent verification.
- Privacy, retention/deletion, backup/recovery, security, accessibility, licensing and legal reviews remain production gates.

## 9. Definition of done

A feature is complete only when:
- its source and data contract are documented;
- calculations have unit tests and relevant integration tests;
- missing/stale data is handled explicitly;
- UI states are tested;
- the GitHub quality gate passes;
- Streamlit Community Cloud deployment is checked;
- the feature has been reviewed in the hosted application.

**No feature should be described as live, production-ready, accurate or complete solely because its code has been committed.**


## Live infrastructure validation — 24 December 2026

Read-only inspection of the Neon project confirmed:

- Development branch `atlas-finance-dev` exists and is separate from `production`.
- Development database has migrations 001–005 recorded.
- Development database contains 22 NSE RSS ingestion runs, 19 observations, 19 event candidates and 2,668 security-master instrument rows.
- Three event candidates currently have exact resolved security identities; the remaining candidates require identity resolution or manual review. The RSS feed is a discovery source and this limited set is not a complete corporate-action universe.
- No Yahoo/NSE reconciliation run has yet been persisted.
- Production branch currently has no ATLAS application tables; do not apply development migrations to production as part of this stage.

A first scheduled reconciliation was triggered from the development pipeline branch. It failed closed at the secret check because GitHub Actions secret `ATLAS_DEV_DATABASE_URL` is missing. No provider fetch or database write was attempted. Tracking issue: https://github.com/raghav7510/ATLAS-Finance/issues/29. Configure the secret with the TLS-enabled connection URI for Neon branch `atlas-finance-dev`, never the production branch, then rerun reconciliation.

The PR #24 integration suite initially exposed a non-deterministic freshness test: a fixture timestamp from 22 December was compared with the actual 24 December wall clock while asserting zero age. The health function now accepts an optional reference time and the integration test injects the fixture timestamp. The full ATLAS CI run for this change passed, including PostgreSQL migration/persistence integration and Streamlit startup.

The next infrastructure gates remain: complete live reconciliation and inspect its exceptions; apply migration 006 to the development branch only after review; verify full 500-member coverage and source freshness; then validate corporate-action accounting. No production readiness claim is made.


## Superseding implementation status — 24 December 2026 (latest evidence)

This section supersedes any earlier statements in this document that conflict with the dated results below. Historical notes above are retained as a development record, not as the current system state.

### Verified CI and browser QA

- PR #27 head `594217c26300192ec278f2a75048824d81e63c1b`: ATLAS CI run #500 passed; Playwright QA run #21 passed. The earlier QA run #20 also passed local Streamlit browser tests and uploaded a 21.8 MB evidence artifact.
- Feature-branch browser QA covers the local application. The deployed Community Cloud test is intentionally skipped for feature-branch pushes and pull requests because the feature branch is not yet deployed. A main-branch, scheduled or manual workflow run is still required to verify the deployed revision.
- The browser suite is a smoke/interaction suite, not proof of financial calculation correctness, market-data accuracy, persistence, authentication or corporate-action accounting.
- Failure issue #30 was closed after the feature-branch selector and workflow-scope fixes. This closes that QA incident only.

### Verified provider and reconciliation runs

- Yahoo NIFTY 500 audit run [51604807982](https://github.com/raghav7510/ATLAS-Finance/actions/runs/51604807982) passed for the 21 December 2026 universe snapshot: 500 instruments evaluated, 500 resolved after two direct-ticker fallbacks, 498/500 session-fresh observations (99.6%). This is a single run and does not establish an SLA or redistribution rights.
- Yahoo/NSE reconciliation run [51604807862](https://github.com/raghav7510/ATLAS-Finance/actions/runs/51604807862) completed and persisted evidence to the development database. The report compared 3 normalized NSE events with 8 Yahoo observations: 2 matched, 6 provider-only and 1 exchange-only.
- The matched records were a GAIL interim dividend (₹5/share) and a BOSCHLTD face-value subdivision from ₹10 to ₹2. The exchange-only record was an SBCL 2:1 bonus issue. The six provider-only rows were historical dividends for GAIL, SBCL and BOSCHLTD.
- Provider-only rows are not automatically missing exchange announcements: the NSE side is a small rolling RSS discovery sample, not a complete event history. Yahoo stock-split data also cannot independently distinguish every split from a bonus issue. Do not use Yahoo-only rows as verified accounting events.
- The earlier missing-secret blocker is resolved: `ATLAS_DEV_DATABASE_URL` is configured and the reconciliation workflow completed successfully.

### Private workspace and migration state

- The Streamlit application already contains OIDC-gated UI paths for private ledger import, holdings snapshots, watchlists, saved scans, EOD price alerts, research notes and workspace deletion.
- Those UI paths remain deployment-gated. They require `ATLAS_REQUIRE_AUTH=true`, a configured Streamlit OIDC provider, `ATLAS_APP_DATABASE_URL` using a dedicated non-superuser/non-BYPASSRLS application role, and migration 006 on the development database.
- Neon development currently has migrations 001–005. Migration 006 is present in the branch and covered by disposable PostgreSQL CI integration tests, but it has **not** been applied to the Neon development branch. Production remains untouched. Do not claim private persistence is live until deployment configuration and authenticated end-to-end tenant-isolation tests pass.
- Applying migration 006 to Neon development is a separate state-changing operation and requires explicit approval for the `atlas-finance-dev` branch. No production migration is authorised.

### Remaining release blockers (ordered)

1. Expand and validate the NSE corporate-action source coverage; the RSS feed alone is not a complete historical register. Add completeness diagnostics, event parsing regression cases and source-health alerts.
2. Integrate an approved BSE/issuer corporate-action source and reconcile exact ISIN, event type, ex-date, record date, ratio and per-share units. Preserve source-only and ambiguous exceptions for review.
3. Keep corporate-action accounting disabled for events that are not exact-identity, source-verified and unit-validated. Test splits, subdivisions, bonus issues, dividends and consolidation against broker-statement cases.
4. Obtain explicit approval before applying migration 006 to the Neon development branch; then configure OIDC and a restricted application role and run live tenant-isolation tests.
5. Finish persistent broker-ledger reconciliation, saved workspace workflows and deterministic alert evaluation; distinguish user-initiated EOD evaluation from scheduled delivery.
6. Validate the automated NIFTY 500 refresh on a real scheduled/manual run and verify its commit, data freshness and rollback behaviour. The workflow's presence in a draft PR does not mean it is active on `main`.
7. Obtain licensed market-data and corporate-action rights before public/commercial redistribution or any claim of exchange-authorised real-time service.
8. Complete production security, privacy, retention/deletion, backup/restore, monitoring, accessibility, performance and legal reviews.

PR #24 and PR #27 remain open draft pull requests. No merge or production deployment is implied by the successful feature-branch checks. The application is not yet production-ready, and zero defects cannot be guaranteed; release readiness must be demonstrated through repeatable tests and operational evidence.


### Reconciliation hardening — latest branch head 24 Dec 2026

- The latest feature-branch CI run [51609702888](https://github.com/raghav7510/ATLAS-Finance/actions/runs/51609702888) passed Python compilation, regression tests, Streamlit startup and PostgreSQL migration/persistence integration. CodeQL [51609703047](https://github.com/raghav7510/ATLAS-Finance/actions/runs/51609703047) passed.
- The live ingestion run [51609693891](https://github.com/raghav7510/ATLAS-Finance/actions/runs/51609693891) passed, persisted the NSE RSS payload and 2,663-row security master, and passed persisted health checks.
- The latest reconciliation [51609694038](https://github.com/raghav7510/ATLAS-Finance/actions/runs/51609694038) passed with 3 normalized NSE events, 8 Yahoo observations, 2 matches, 6 provider-only observations and 1 exchange-only event. All 3 provider symbol requests were available.
- A real duplicate was identified in Neon development: Shivalik Bimetal Controls' identical 2:1 bonus announcement was stored twice because the RSS publication timestamp changed and the feed supplied no GUID. The query now collapses repeated observations only when ISIN, ex-date, event type, value, unit and raw purpose agree; materially different duplicates remain ambiguous. A PostgreSQL integration regression test covers the no-GUID case.
- A real historical ISIN transition was identified for Bosch's 10-to-2 face-value subdivision. The exchange event retains the historical ISIN while the latest security master carries a different current ISIN. Reconciliation now permits a narrowly scoped bridge only when the NSE event supplies one unique exact symbol + ex-date + event-type key, and exposes `exact_exchange_symbol_date_event_type_bridge` in the report. This is not fuzzy identity matching.
- **Remaining identity limitation:** provider-only historical events still use the latest symbol-to-ISIN map. This is not an effective-dated historical identity registry. Those rows are diagnostic only and must not be promoted to verified accounting events. Building and validating historical symbol/ISIN effective dates remains a release blocker.
- Automated ingestion and reconciliation workflows now open/update deduplicated GitHub issues on failure and close them after a successful run. These workflow changes are on the draft feature branch and do not become scheduled main-branch operations until the PR is merged.


### Historical identity backfill — latest development evidence, 24 Dec 2026

- Added a conservative backfill for legacy pending NSE RSS identities. Each observation is resolved against the most recent security-master snapshot retrieved at or before its original `first_seen_at`; a later master is never used to rewrite an earlier event's ISIN.
- PostgreSQL integration test covers a real ISIN-transition scenario: an observation first seen under the older ISIN remains mapped to that historical ISIN even after a later security-master snapshot publishes a new ISIN.
- Live development ingestion [51610353476](https://github.com/raghav7510/ATLAS-Finance/actions/runs/51610353476) passed and backfilled all 16 legacy pending candidates: 16 resolved, 0 ambiguous, 0 unresolved, and 0 lacking a historical master snapshot.
- The resulting health report showed 23/23 exact-resolved candidates (100%), 0 ambiguous, 0 unresolved, 32 ingestion runs, 23 observations, 2 security-master snapshots and 12 reconciliation runs. This is 100% identity resolution for the persisted 23 candidates only; it is not proof that the rolling RSS has complete event coverage.
- Latest post-backfill reconciliation [51610353484](https://github.com/raghav7510/ATLAS-Finance/actions/runs/51610353484) passed. The remaining 6 Yahoo-only historical observations still use the latest symbol-to-ISIN mapping and remain diagnostic; effective-dated identity history beyond the two stored snapshots is still required before they can be considered verified.
- ATLAS CI [51610362442](https://github.com/raghav7510/ATLAS-Finance/actions/runs/51610362442) and CodeQL [51610362540](https://github.com/raghav7510/ATLAS-Finance/actions/runs/51610362540) passed for this code revision.
