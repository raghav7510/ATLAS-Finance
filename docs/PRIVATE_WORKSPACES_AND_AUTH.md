# Private workspaces, authentication and broker-statement persistence

## Current implementation

- Streamlit OIDC login is used as the identity boundary when `ATLAS_REQUIRE_AUTH=true`.
- `Authlib>=1.3.2,<2` is installed explicitly because Streamlit's `st.login()` authentication flow requires Authlib.
- The application derives the tenant key from the authenticated OIDC `sub`; it never accepts a user id from a form.
- Portfolio transaction imports are validated by the FIFO ledger before persistence.
- Re-importing the same file SHA-256 is idempotent.
- An identical transaction fingerprint in a different file is stored as `potential_duplicate` for review; it is not silently double-counted.
- Migration `006_private_portfolio_workspaces.sql` creates tenant-scoped accounts, import batches, transactions, broker statement rows, holdings snapshots, saved watchlists, saved scans, alerts and research notes. It was applied to the Neon `atlas-finance-dev` branch on 24 December 2026 and its migration ledger and RLS flags were verified.
- Every private table enables and forces PostgreSQL row-level security using the transaction-local `atlas.user_id` setting.

## Required deployment configuration

Configure Streamlit OIDC in the deployment's private secrets store; do not commit credentials:

```toml
[auth]
redirect_uri = "https://YOUR-ATLAS-HOST/oauth2callback"
cookie_secret = "GENERATE-A-LONG-RANDOM-SECRET"
client_id = "YOUR-OIDC-CLIENT-ID"
client_secret = "YOUR-OIDC-CLIENT-SECRET"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
```

Add these top-level values to Streamlit Community Cloud Secrets (or equivalent deployment environment variables):

```toml
ATLAS_REQUIRE_AUTH = true
ATLAS_APP_DATABASE_URL = "postgresql://APP_ROLE:...@HOST/DB?sslmode=require"
```

- `ATLAS_APP_DATABASE_URL`: PostgreSQL URL for a dedicated application role.
- `ATLAS_CORPORATE_ACTIONS_DATABASE_URL`: optional read-only connection for the shared NSE corporate-action event store; if omitted, the app database URL is used.
- `ATLAS_DEV_DATABASE_URL`: GitHub Actions repository secret reserved for automated development ingestion/reconciliation; do not reuse it as the user-facing application credential.

The application role must not have `BYPASSRLS`. Grant only the required table privileges. The schema migration must be applied before enabling the private persistence controls.

## Migration and role release checklist

1. Migration 006 is applied on the Neon `atlas-finance-dev` branch. Verify the migration ledger before any repeat application.
2. Run `scripts/provision_atlas_app_role.sql` once against the development database as the Neon project owner. It creates a dedicated `atlas_app` login with `NOSUPERUSER`, `NOBYPASSRLS`, no role/database creation and no schema ownership. It grants CRUD only on the nine tenant-scoped workspace tables and SELECT only on the six shared NSE corporate-action/reference tables.
3. Set the role password interactively using `psql`'s `\\password atlas_app` command. Do not put the password in SQL, shell history, CI logs, GitHub, or chat. Then store the resulting connection URL only in Streamlit Community Cloud Secrets as `ATLAS_APP_DATABASE_URL`.
4. Configure OIDC redirect URI, client credentials and cookie secret in the deployment secret store.
5. Set `ATLAS_REQUIRE_AUTH=true` and `ATLAS_APP_DATABASE_URL` only after the restricted role and live OIDC configuration are ready.
6. Test two distinct OIDC users: each must see only their own accounts, transactions, statement rows, holdings snapshots, saved screens, watchlists, alerts and notes. CI integration tests exist, but a live Neon application-role test is still outstanding.
7. Test same-file re-import, cross-file duplicate detection, invalid rows and transaction rollback.
8. Verify database backups, restore drills, audit logging, retention and deletion procedures before production. The current Neon project does not permit automatic snapshot scheduling; see [Operations and Recovery](OPERATIONS_AND_RECOVERY.md).

## Broker statement reconciliation policy

- The import pipeline validates rows before persistence.
- A repeated file hash returns the prior batch without inserting another copy.
- A transaction fingerprint match from a different file is marked `potential_duplicate` and linked to the existing transaction for review.
- No fuzzy matching, symbol-only identity guesses or automatic overwrite of previously imported transactions is permitted.
- Corporate-action adjustments are applied chronologically only for normalized official NSE events with exact ISIN, ex-date and economic ratio. BSE-derived events are not yet ingested; the NSE RSS feed is incomplete.

## Not yet enabled

Migration 006 is applied and verified on the Neon development branch only. It has not been applied to production. The OIDC provider, deployment secrets, restricted app database role, and live cross-user isolation tests still require configuration and verification. The application remains in development mode unless `ATLAS_REQUIRE_AUTH=true` is set.


## Authentication dependency and redirect verification

- The deployed application must use an OIDC provider supported by Streamlit, such as Google Identity, Microsoft Entra ID, Okta or Auth0. Generic OAuth-only configuration is not sufficient.
- The `redirect_uri` must exactly match the deployed application origin plus `/oauth2callback`, and the same URI must be registered at the identity provider.
- The `cookie_secret` must be a strong randomly generated secret. Never use a sample value or commit the secret.
- Streamlit Community Cloud secrets belong in the app's private Secrets settings, not in GitHub source or the public repository. The OIDC client secret, cookie secret and database role password must never be pasted into chat or issue comments.
- The current CI tests the authentication helper's fail-closed behavior, but it does not perform a live OIDC redirect or cross-user deployed test. Those remain mandatory before enabling `ATLAS_REQUIRE_AUTH=true` in the public app.

Official Streamlit references: [st.login API](https://docs.streamlit.io/develop/api-reference/user/st.login), [OIDC authentication guide](https://docs.streamlit.io/develop/concepts/connections/authentication), and [Community Cloud secrets management](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management).
