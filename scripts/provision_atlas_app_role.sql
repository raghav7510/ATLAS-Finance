-- Run once against the atlas-finance-dev database as the Neon project owner.
-- This creates a least-privilege login. Set its password interactively with
-- the psql command: \password atlas_app
-- Never place a password in this file, shell history, CI logs or chat.

CREATE ROLE atlas_app
    LOGIN
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    NOINHERIT
    NOREPLICATION
    NOBYPASSRLS;

GRANT CONNECT ON DATABASE neondb TO atlas_app;
GRANT USAGE ON SCHEMA public TO atlas_app;

-- Tenant-scoped CRUD. FORCE RLS remains active for this non-owner role.
GRANT SELECT, INSERT, UPDATE, DELETE ON
    atlas_portfolio_accounts,
    atlas_portfolio_holdings_snapshots,
    atlas_portfolio_import_batches,
    atlas_portfolio_transactions,
    atlas_portfolio_statement_rows,
    atlas_saved_watchlists,
    atlas_saved_scans,
    atlas_user_alerts,
    atlas_research_notes
TO atlas_app;

-- Shared corporate-action/reference data is read-only to the application.
GRANT SELECT ON
    nse_corporate_action_event_candidates,
    nse_corporate_action_ingestion_runs,
    nse_corporate_action_observations,
    nse_corporate_action_reconciliation_runs,
    nse_security_master_instruments,
    nse_security_master_snapshots
TO atlas_app;

-- Deliberately do not grant schema ownership, CREATE, TRUNCATE, REFERENCES,
-- TRIGGER, role membership, BYPASSRLS or access to migration/ingestion writes.
