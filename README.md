# ATLAS Finance

ATLAS Finance is a Streamlit-based Indian-equity research and portfolio analytics workspace. It retains the existing Streamlit deployment entry point (`app.py`) and ATLAS visual identity.

## Current workspaces

- **Home:** indicative market terminal, NIFTY 500 universe when a validated snapshot is deployed, market breadth, constituent movers and sector summaries.
- **Stock Intelligence:** price history, candlestick chart and technical indicators.
- **Fundamental Intelligence:** third-party annual/quarterly financial statements, normalised metrics and ratio history. Figures are unverified third-party data and should be checked against company filings.
- **Market Scanners:** on-demand NIFTY 500/NIFTY 50-fallback technical screening using daily SMA-50/SMA-200, RSI-14, MACD and volume expansion, with per-symbol coverage diagnostics and CSV export.
- **Fundamental Screener:** bounded annual/quarterly financial-statement screening for up to 25 selected companies per run, sector-aware metric applicability, provider coverage diagnostics and CSV export. Generic EBITDA, debt/equity and positive-FCF filters exclude financial institutions; unclassified issuers receive only conservative growth filters.
- **Bank / NBFC Screening:** dedicated NIM, ROA, ROE, GNPA, NNPA, provision coverage and capital-adequacy calculations; lending-NBFC analysis also includes credit cost. Requires filing-referenced CSV inputs with consistent statement scope, currency, scale and period type. See [methodology and input contract](docs/BANK_NBFC_SCREENING.md).
- **Filing-linked Operating Metrics Import:** accepts structured JSON observations for bank/NBFC NIM, NPA, PCR, credit cost, CRAR and capital ratios. Retains source IDs/URLs, quotes, periods, confidence and comparability dimensions; quarantines weak or ambiguous evidence. This is a connector-export import workflow, not direct automatic API refresh. See [ingestion contract](docs/OPERATING_METRICS_INGESTION.md).
- **Portfolio Review:** holdings CSV/XLSX import, validation, allocation, cost basis, unrealised P&L and historical risk diagnostics.
- **Transaction Ledger:** optional transaction-level CSV import, FIFO realised P&L, open-lot cost basis, dividend income, cash balance, latest-price valuation and XIRR when complete inputs are available.

## Planned research workspace

- **News Impact Intelligence (blueprint):** event-centric market and stock news research, direct/related-company exposure mapping, next-session briefing, source-linked impact assessments and post-event reaction analysis. This is a documented design, not an implemented feature yet. See [blueprint](docs/NEWS_IMPACT_INTELLIGENCE_BLUEPRINT.md).

## Deployment

The application is deployed through **Streamlit Community Cloud** from the repository root using `app.py`. The project does not require a separate frontend or FastAPI service.

## Data and accounting limitations

- Market prices and financial statements currently use third-party Yahoo Finance data; they are not an exchange-authorised real-time feed or verified exchange filing service.
- The transaction ledger is session-scoped. It does not yet persist user records or connect to brokers.
- Technical scanner output requires at least 200 valid daily observations per instrument; unavailable symbols are excluded and reported. Scanner rules are discovery filters, not recommendations or a backtested strategy.
- Ledger accounting uses FIFO. Buy fees/taxes are capitalised into lot cost; sell fees/taxes reduce proceeds. Dividends are retained as ledger cash.
- XIRR uses dated external deposits/withdrawals and terminal portfolio value. It is not shown if valuation coverage or cash-flow inputs are incomplete.
- Time-weighted return, tax-lot methods other than FIFO, corporate-action adjustment of portfolio lots/prices, broker reconciliation and performance attribution remain unfinished. A separate NSE corporate-actions pipeline persists official RSS observations and versioned security-master snapshots with strict identity resolution, and includes a daily Yahoo cross-check workflow. The development schema is migrated, but no live reconciliation run has yet been persisted. The NSE RSS is a rolling discovery feed, not a complete event master; BSE-derived spot checks exposed a Bosch bonus event missing from the RSS candidates. A licensed/approved BSE source is not yet integrated, and corporate actions are not connected to portfolio accounting or provider-price adjustment.
- Historical portfolio risk calculated from current weights is a proxy, not transaction-based account performance.
- Missing prices and financial inputs are not replaced with fabricated values.

ATLAS is a research and analytics project, not a SEBI-registered investment adviser or research analyst. Outputs are not personalised regulated investment advice.

## Development

Install dependencies from `requirements.txt`, then run:

    python -m pytest -q
    streamlit run app.py

The implementation plan and phase exit criteria are in [docs/IMPLEMENTATION_ROADMAP.md](docs/IMPLEMENTATION_ROADMAP.md). The initial cross-sector fundamental screener validation and known limitations are documented in [docs/FUNDAMENTAL_SCREENER_VALIDATION.md](docs/FUNDAMENTAL_SCREENER_VALIDATION.md).
