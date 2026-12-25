# ATLAS Finance

ATLAS Finance is a Streamlit-based Indian-equity research and portfolio analytics workspace. It retains the existing Streamlit deployment entry point (`app.py`) and ATLAS visual identity.

## Current workspaces

- **Home:** indicative market terminal, validated NIFTY 500 membership, market breadth, constituent movers and sector summaries. The app does not fall back to a hard-coded NIFTY 50 list when the membership snapshot is missing or invalid.
- **Stock Intelligence:** price history, candlestick chart and technical indicators.
- **Fundamental Intelligence:** third-party annual/quarterly financial statements, normalised metrics and ratio history. Figures are unverified third-party data and should be checked against company filings.
- **Market Scanners:** NIFTY 500 technical screening using daily SMA-50/SMA-200, RSI-14, MACD and volume expansion, with per-symbol coverage diagnostics and CSV export. The scheduled provider audit uses minimum coverage/freshness gates; Yahoo is not exchange-authorised.
- **Fundamental Screener:** bounded annual/quarterly financial-statement screening for up to 25 selected companies per run, sector-aware metric applicability, provider coverage diagnostics and CSV export. Generic EBITDA, debt/equity and positive-FCF filters exclude financial institutions; unclassified issuers receive only conservative growth filters.
- **Bank / NBFC Screening:** dedicated NIM, ROA, ROE, GNPA, NNPA, provision coverage and capital-adequacy calculations; lending-NBFC analysis also includes credit cost. Requires filing-referenced CSV inputs with consistent statement scope, currency, scale and period type. See [methodology and input contract](docs/BANK_NBFC_SCREENING.md).
- **Filing-linked Operating Metrics Import:** accepts structured JSON observations for bank/NBFC NIM, NPA, PCR, credit cost, CRAR and capital ratios. Retains source IDs/URLs, quotes, periods, confidence and comparability dimensions; quarantines weak or ambiguous evidence. This remains a connector-export import workflow, not direct automatic API refresh. See [ingestion contract](docs/OPERATING_METRICS_INGESTION.md).
- **Portfolio Review:** holdings CSV/XLSX import, validation, allocation, cost basis, unrealised P&L and historical risk diagnostics. OIDC-enabled deployments can persist holdings snapshots to a tenant-isolated PostgreSQL workspace.
- **Transaction Ledger:** FIFO realised P&L, open-lot cost basis, dividend income, cash balance, latest-price valuation and XIRR when complete inputs are available. OIDC-enabled deployments can persist broker statement imports, flag cross-file potential duplicates and display row-level reconciliation results.
- **Research Workspace:** private watchlists, saved scan configurations, EOD price alerts and research notes. Alert evaluation is currently user-initiated; push/email delivery is not configured.

## Automated data pipelines

- Weekly NIFTY 500 membership refresh from the published Nifty Indices CSV, with exact 500-symbol/ISIN validation, immutable dated snapshots and observed membership-change reports. The workflow runs after PR #24 is merged to the default branch.
- Scheduled NIFTY 500 Yahoo coverage audit with 90% minimum symbol coverage and 85% last-session freshness gates. Yahoo is a diagnostic/third-party source, not an exchange-authorised market-data licence.
- Scheduled NSE Corporate Actions RSS ingestion, official NSE security-master refresh, identity resolution, durable PostgreSQL persistence and operational health checks.
- Daily Yahoo/NSE reconciliation with durable evidence, per-symbol provider coverage and failure gates for critical mismatches. A live reconciliation run has not yet been persisted in the development database.
- Corporate-action accounting applies exact-ISIN, explicitly normalized official NSE events chronologically before post-ex-date FIFO sales, preserving total cost basis while adjusting share quantities. Dividend entitlements are shown separately and are not auto-credited to cash, avoiding duplicate recognition against broker statements.

## Private workspace activation

Private persistence is implemented in code but is not yet activated in Neon or Streamlit hosting. It requires:
- Streamlit OIDC configuration and `ATLAS_REQUIRE_AUTH=true`.
- Migration `006_private_portfolio_workspaces.sql` applied to the intended database.
- A dedicated `ATLAS_APP_DATABASE_URL` application role without PostgreSQL `BYPASSRLS`.
- Cross-user RLS verification, backup/restore testing and production security review.

See [private workspace and authentication setup](docs/PRIVATE_WORKSPACES_AND_AUTH.md).

## Data and accounting limitations

- Current market prices and financial statements use third-party Yahoo Finance data. They are not an exchange-authorised real-time feed, and redistribution/commercial rights for a public multi-user product have not been established.
- DalalOS freshness checks on 21 December 2026 reported an overall stale state, quote refreshes marked price-feed-behind and the quotes dataset degraded. Historical price history was healthy at that check. Provider data must be evaluated per dataset and per response.
- The NSE Corporate Actions RSS is a rolling discovery feed, not a complete historical event master. Independent BSE-derived spot checks found a Bosch bonus issue absent from the persisted RSS candidates. An approved BSE corporate-data source has not yet been connected.
- Time-weighted return, tax-lot methods other than FIFO, complete corporate-action backfill/revisions, broker-specific statement parsers, automated cash-dividend reconciliation and performance attribution remain unfinished.
- Portfolio transaction persistence and saved research require OIDC and migration 006; the development Neon branch currently has only corporate-action migrations 001–005 applied.
- Historical portfolio risk calculated from current weights is a proxy, not transaction-based account performance.
- Missing prices and financial inputs are not replaced with fabricated values.

ATLAS is a research and analytics project, not a SEBI-registered investment adviser or research analyst. Outputs are not personalised regulated investment advice.

## Deployment

The application is deployed through **Streamlit Community Cloud** from the repository root using `app.py`. The project does not require a separate frontend or FastAPI service.

The deployment owner must configure OIDC and private secrets outside Git, obtain appropriate exchange/vendor licences for public display, and verify database credentials before enabling private workspaces or scheduled ingestion. Production has not been migrated or configured.

## Development

Install dependencies from `requirements.txt`, then run:

    python -m pytest -q
    streamlit run app.py

The implementation plan and phase exit criteria are in [docs/IMPLEMENTATION_ROADMAP.md](docs/IMPLEMENTATION_ROADMAP.md). Provider selection and licensing constraints are in [docs/DATA_PROVIDER_REGISTER.md](docs/DATA_PROVIDER_REGISTER.md). Privacy, retention and security release requirements are in [docs/PRIVACY_AND_DATA_RETENTION.md](docs/PRIVACY_AND_DATA_RETENTION.md). Backup, recovery and scheduled operations are in [docs/OPERATIONS_AND_RECOVERY.md](docs/OPERATIONS_AND_RECOVERY.md).
