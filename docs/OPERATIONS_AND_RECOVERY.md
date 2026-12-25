# ATLAS Finance operations, backup and recovery

## Current environment boundary

- Neon project: `winter-morning-24417981`.
- Development branch: `atlas-finance-dev` (`br-shiny-resonance-biw07dc0`).
- Default production branch: currently contains no Atlas application schema.
- The development branch has corporate-action migrations 001–005; private-workspace migration 006 is not applied.
- No production credentials, application database role or scheduled production job has been configured.

## Development recovery checkpoint

A point-in-time child branch named `atlas-finance-dev-backup-20261222` was created from the development branch at parent LSN `0/1CB22A0` / parent timestamp `2026-12-21T21:42:59Z`. A temporary 0.25-CU read-only endpoint was created, used to verify the copied counts (5 migrations, 14 ingestion runs, 3 observations, 3 candidates, 0 reconciliation runs), and deleted after the check. The backup branch now has no compute endpoint and is configured to expire on 29 December 2026. This is a verified short-term development recovery checkpoint, not a long-term backup policy or a full application restore drill.

Neon reported that automatic snapshot scheduling is not enabled for this project. A manual snapshot of the non-root development branch is also not supported by the current project configuration. No production backup schedule exists.

## Required production backup policy

Before production data is accepted:
1. Enable a supported automatic backup/PITR policy with a documented retention period.
2. Define and approve recovery point objective (RPO) and recovery time objective (RTO).
3. Separate development, staging and production credentials and branches.
4. Restrict backup administration to a small set of privileged operators.
5. Run a restore drill into an isolated recovery branch; verify schema migrations, row counts, user isolation and application startup.
6. Document point-in-time restore, branch promotion, rollback and incident communications.
7. Verify backup expiry against privacy retention and deletion obligations.

## Scheduled job operations

- NIFTY 500 membership refresh: weekly Monday after the Indian cash-market session; commits a dated snapshot and observed membership-diff report.
- NIFTY 500 Yahoo coverage audit: weekdays after the Indian cash-market session; fails below 90% symbol coverage or 85% last-session freshness.
- NSE corporate-action ingestion: scheduled RSS/security-master ingestion; requires GitHub Actions secret `ATLAS_DEV_DATABASE_URL`.
- Yahoo/NSE corporate-action reconciliation: daily, including weekends; requires the same development secret and all corporate-action migrations 001–005.

The workflows have manual dispatch triggers where operationally appropriate. They become active on the default branch after PR #24 is merged. GitHub Actions secret values cannot be read through the current repository integration; an operator must verify their presence and destination.

## Alerting and evidence

- Workflow failures and diagnostic artifacts are retained by GitHub Actions according to repository retention settings.
- Reconciliation stores provider coverage, observations and status counts in PostgreSQL.
- Health checks fail on stale ingestion/master data, stale reconciliation, unavailable/partial provider coverage and critical mismatches.
- User-defined EOD alerts are currently evaluated manually in the app. External email/push delivery and a scheduled per-user alert worker are not configured.

## Operational sign-off

Do not declare production readiness until live ingestion and reconciliation have run successfully, market-data licensing has been signed, BSE source coverage has been integrated, OIDC/RLS tests pass on a non-owner application role, and a restore drill has been completed.
