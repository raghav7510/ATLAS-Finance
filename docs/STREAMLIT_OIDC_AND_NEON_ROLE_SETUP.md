# Streamlit OIDC and Neon application-role setup

This runbook configures authentication for the **development deployment only**. It does not enable authentication or alter database privileges automatically.

## Current release gate

- Neon project: `winter-morning-24417981`
- Target branch: `atlas-finance-dev` (`br-shiny-resonance-biw07dc0`)
- Private workspace migration 006: applied.
- RLS and FORCE RLS: enabled on all nine private workspace tables.
- Dedicated `atlas_app` login: **not yet created**.
- OIDC client: **not yet created**.
- `ATLAS_REQUIRE_AUTH`: keep `false` until every gate below passes.
- Production branch: do not modify as part of this runbook.

## 1. Create the OIDC client

Google Identity is the simplest supported initial provider. If a different provider is preferred, use its OIDC discovery URL and provider-specific console instead.

1. Open Google Cloud Console and select/create a project dedicated to ATLAS authentication.
2. Configure the OAuth consent screen. Use the minimum profile scopes required; do not request Gmail, Drive or other unrelated permissions.
3. Create an OAuth client ID of type **Web application**.
4. Add the exact Streamlit callback URL to **Authorised redirect URIs**:
   `https://YOUR-STREAMLIT-APP.streamlit.app/oauth2callback`
5. Add the deployed app origin to authorised JavaScript origins only if the provider console requires it.
6. Save the client ID and client secret in a password manager. Never put either in GitHub, source code, issue comments or this chat.

For local testing, register `http://localhost:8501/oauth2callback` as a separate redirect URI. Do not use the local callback in the deployed app.

## 2. Create the restricted Neon application role

Use the Neon console on the **atlas-finance-dev** branch only. Do not use the owner connection as the Streamlit application connection.

Create a login role named `atlas_app` with:
- LOGIN enabled.
- SUPERUSER, CREATEDB, CREATEROLE and BYPASSRLS disabled.
- No inherited elevated roles.
- A unique, strong password generated and stored directly in a password manager.

Grant schema USAGE and only the table privileges required by the app. The private workspace tables are:

- `atlas_portfolio_accounts`
- `atlas_portfolio_holdings_snapshots`
- `atlas_portfolio_import_batches`
- `atlas_portfolio_statement_rows`
- `atlas_portfolio_transactions`
- `atlas_research_notes`
- `atlas_saved_scans`
- `atlas_saved_watchlists`
- `atlas_user_alerts`

Grant SELECT, INSERT, UPDATE and DELETE on those tables. Grant USAGE/SELECT on their owned sequences if any. Do not grant access to unrelated schemas, role administration, database creation, or RLS bypass. If the app requires additional shared reference tables, grant SELECT on only the explicitly identified tables after inspecting its queries.

The role must not own these tables. RLS policies use the transaction-local `atlas.user_id` setting and FORCE RLS remains enabled. The application sets this value from the authenticated OIDC subject inside each transaction; never accept it from a browser form or URL.

After creation, verify:
```sql
SELECT rolname, rolsuper, rolbypassrls, rolcreatedb, rolcreaterole, rolcanlogin
FROM pg_roles
WHERE rolname = 'atlas_app';
```
Expected: one row; `rolsuper=false`, `rolbypassrls=false`, `rolcreatedb=false`, `rolcreaterole=false`, `rolcanlogin=true`.

Then configure the app role's connection string privately. It must point to the dev branch and use SSL. Do not send the URL or password in chat.

## 3. Configure Streamlit Community Cloud secrets

Open the ATLAS app in Streamlit Community Cloud → **Settings** → **Secrets**. Add the following TOML, replacing every placeholder locally in the private settings screen:

```toml
[auth]
redirect_uri = "https://YOUR-STREAMLIT-APP.streamlit.app/oauth2callback"
cookie_secret = "REPLACE_WITH_A_LONG_RANDOM_SECRET"
client_id = "YOUR_GOOGLE_OIDC_CLIENT_ID"
client_secret = "YOUR_GOOGLE_OIDC_CLIENT_SECRET"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"

ATLAS_REQUIRE_AUTH = false
ATLAS_APP_DATABASE_URL = "YOUR_RESTRICTED_ATLAS_APP_DATABASE_URL"
```

Important: `ATLAS_REQUIRE_AUTH` and `ATLAS_APP_DATABASE_URL` are top-level secrets, not members of `[auth]`. The example above illustrates the TOML layout; keep authentication disabled initially. The cookie secret must be independently generated and never reused as a database or OAuth secret.

Do not add `ATLAS_DEV_DATABASE_URL` to the public app. It is reserved for CI/automated development ingestion and must not be reused as the user-facing credential.

## 4. Verification sequence before enabling login

1. Save provider configuration and Streamlit secrets while `ATLAS_REQUIRE_AUTH=false`.
2. Confirm the app starts and public market pages still load.
3. Verify the OIDC redirect and callback using a test account.
4. Verify `st.user.is_logged_in` and a stable, non-empty OIDC `sub` are present after login.
5. Set `ATLAS_REQUIRE_AUTH=true` only after the app-role connection works.
6. Run live tests using the `atlas_app` role, not the Neon owner:
   - User A can create/read their private data.
   - User B cannot read, update or delete User A's data.
   - User B can create/read their own data.
   - Missing tenant context returns no private rows and cannot write cross-tenant data.
   - Re-import of the same statement remains idempotent.
7. Verify sign-out and login again.
8. Confirm the deployed app has no secrets in logs, error messages, browser output or repository history.

Do not call this production-ready until the live isolation tests, backup/restore drill, security review and data-rights review have passed.

## Official references

- [Streamlit st.login API](https://docs.streamlit.io/develop/api-reference/user/st.login)
- [Streamlit authentication guide](https://docs.streamlit.io/develop/concepts/connections/authentication)
- [Streamlit Community Cloud secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)
