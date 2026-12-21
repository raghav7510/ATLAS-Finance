# ATLAS Finance privacy and data-retention draft

**Status:** implementation draft; not a legal opinion, compliance certification or production privacy notice. It must be reviewed by Indian privacy counsel and updated with the final hosting, identity, data-provider and commercial arrangements before public launch.

## Data ATLAS may process

| Data category | Examples | Purpose |
|---|---|---|
| Account identity | OIDC subject; optional name/email claims if enabled | Authentication and account isolation |
| Portfolio data | Holdings, quantities, cost basis, transaction dates, broker names and statement rows | Portfolio analytics, FIFO accounting and broker-statement reconciliation |
| Saved research | Watchlists, scan configurations, alerts, research notes | User-requested workspace features |
| Operational metadata | Import hashes, timestamps, provider provenance, access/error logs | Idempotency, security, troubleshooting and data-quality monitoring |
| Public market/reference data | Exchange instruments, index constituents, prices and corporate actions | Market intelligence; not user-provided personal data |

The app should request only OIDC claims needed for authentication. It should not request or store broker passwords, trading API secrets, bank credentials, Aadhaar, PAN or unrelated identity documents.

## Purposes and controls

- Authenticate users through a configured OIDC identity provider.
- Keep private portfolios and saved research isolated by the authenticated OIDC subject.
- Validate broker uploads before storing normalized transactions or holdings.
- Preserve duplicate and ambiguous broker statement rows for review rather than silently double-counting them.
- Use public market/reference data for research and portfolio valuation.
- Do not execute trades, hold client funds, or provide regulated investment advice through this application.

## Storage and processors

The current implementation is designed for:
- Streamlit hosting for the application.
- Neon PostgreSQL for user portfolio and application data.
- GitHub Actions for CI and scheduled public-data ingestion.
- An OIDC identity provider selected by the deployment owner.
- Market-data and exchange-data vendors selected under separate licence agreements.

The final notice must identify the actual hosting regions, subprocessors, transfer locations, retention controls, support contacts and applicable contracts. Do not represent this draft as a complete processor register.

## Retention and deletion

Proposed policy, subject to counsel and business approval:
- Keep portfolio transactions, holdings snapshots and saved research while the account remains active and the user continues to request the service.
- Provide user-initiated workspace deletion. The implementation deletes user-scoped portfolio accounts (and dependent imports/snapshots) plus watchlists, scans, alerts and research notes.
- Retain required security/access logs for at least the period prescribed by applicable rules; DPDP Rules 2025 Rule 6(1)(e) specifies a one-year minimum for relevant logs once that rule is in force. Define separate schedules for backups, import evidence, billing records and records that must be retained by law.
- Ensure deleted user data expires from backups under a documented backup lifecycle; immediate deletion from immutable backups may not be technically possible.
- Do not use uploaded portfolio data for model training or unrelated profiling.

A production launch must specify retention periods, deletion SLAs, backup expiry and legal holds. These are not yet configured.

## Security baseline implemented in code

- OIDC subject is the tenant identifier; user IDs are not accepted from client form fields.
- Private tables use PostgreSQL row-level security with FORCE ROW LEVEL SECURITY and transaction-local tenant context.
- A dedicated application database role must not have BYPASSRLS.
- Broker import hashes make same-file imports idempotent; possible cross-file duplicates are flagged for review.
- Streamlit CORS and XSRF protections are enabled; upload size is limited to 25 MB.
- CodeQL and Dependabot workflows are included.
- Dynamic custom HTML values are escaped before rendering.

## Production controls still required

1. Complete a threat model and independent security review.
2. Create and test a restricted application DB role; verify RLS with at least two real OIDC users.
3. Configure encrypted transport, secrets rotation, least-privilege GitHub/Neon access and separate production credentials.
4. Configure encrypted backups, point-in-time recovery, restore drills, RPO/RTO and incident ownership.
5. Implement audit logs for login, data export, imports, deletion and privileged operations.
6. Publish a contact and grievance channel, privacy notice, consent/notice flow and data-principal request process.
7. Review data processor agreements, cross-border transfers, breach response and retention/deletion obligations.
8. Obtain counsel's assessment of the Digital Personal Data Protection Act 2023 and the Digital Personal Data Protection Rules 2025, including their phased commencement dates.
9. Review exchange/vendor display, caching, derived-data and redistribution rights before exposing market data to public users.

## India legal reference

The Digital Personal Data Protection Act 2023 and DPDP Rules 2025 have phased commencement provisions. The Gazette notification dated 13 November 2025 schedules several core Act sections and Rules to commence 18 months after publication (13 May 2027), while selected provisions commenced earlier. ATLAS should build the controls now and obtain counsel's view on which obligations are in force at each release date. This document does not determine ATLAS's legal classification or compliance status.

Primary references:
- Digital Personal Data Protection Act 2023: https://www.meity.gov.in/static/uploads/2024/02/Digital-Personal-Data-Protection-Act-2023.pdf
- Digital Personal Data Protection Rules 2025, Gazette notification G.S.R. 846(E), 13 November 2025: https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf
