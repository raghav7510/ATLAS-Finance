-- User-scoped portfolio, broker-import, watchlist, scan and alert persistence.
-- All tables enforce tenant isolation through the transaction-local atlas.user_id setting.
CREATE TABLE IF NOT EXISTS atlas_portfolio_accounts (
    account_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    account_name TEXT NOT NULL,
    broker_name TEXT,
    base_currency CHAR(3) NOT NULL DEFAULT 'INR',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (account_id, user_id),
    UNIQUE (user_id, account_name)
);

CREATE TABLE IF NOT EXISTS atlas_portfolio_import_batches (
    batch_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    account_id UUID NOT NULL,
    broker_name TEXT NOT NULL,
    file_sha256 TEXT NOT NULL,
    statement_date DATE,
    row_count INTEGER NOT NULL,
    accepted_count INTEGER NOT NULL DEFAULT 0,
    review_count INTEGER NOT NULL DEFAULT 0,
    rejected_count INTEGER NOT NULL DEFAULT 0,
    import_status TEXT NOT NULL CHECK (import_status IN ('accepted','review_required','rejected')),
    imported_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (batch_id, user_id),
    UNIQUE (user_id, file_sha256),
    FOREIGN KEY (account_id, user_id)
        REFERENCES atlas_portfolio_accounts (account_id, user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS atlas_portfolio_transactions (
    transaction_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    account_id UUID NOT NULL,
    batch_id UUID,
    source_row_number INTEGER,
    transaction_date DATE NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('BUY','SELL','DIVIDEND','DEPOSIT','WITHDRAWAL')),
    symbol TEXT,
    isin TEXT,
    quantity NUMERIC(24,8),
    price NUMERIC(24,8),
    fees NUMERIC(24,8) NOT NULL DEFAULT 0,
    taxes NUMERIC(24,8) NOT NULL DEFAULT 0,
    amount NUMERIC(24,8),
    transaction_fingerprint TEXT NOT NULL,
    broker_reference TEXT,
    raw_row JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (transaction_id, user_id),
    FOREIGN KEY (account_id, user_id)
        REFERENCES atlas_portfolio_accounts (account_id, user_id) ON DELETE CASCADE,
    FOREIGN KEY (batch_id, user_id)
        REFERENCES atlas_portfolio_import_batches (batch_id, user_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_atlas_portfolio_tx_account_date
    ON atlas_portfolio_transactions (account_id, transaction_date, symbol);
CREATE INDEX IF NOT EXISTS idx_atlas_portfolio_tx_fingerprint
    ON atlas_portfolio_transactions (user_id, transaction_fingerprint);

CREATE TABLE IF NOT EXISTS atlas_portfolio_statement_rows (
    statement_row_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    batch_id UUID NOT NULL,
    source_row_number INTEGER NOT NULL,
    row_fingerprint TEXT NOT NULL,
    raw_row JSONB NOT NULL,
    reconciliation_status TEXT NOT NULL CHECK (
        reconciliation_status IN ('accepted','potential_duplicate','invalid','manual_review')
    ),
    matched_transaction_id UUID,
    issue TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    FOREIGN KEY (batch_id, user_id)
        REFERENCES atlas_portfolio_import_batches (batch_id, user_id) ON DELETE CASCADE,
    FOREIGN KEY (matched_transaction_id, user_id)
        REFERENCES atlas_portfolio_transactions (transaction_id, user_id) ON DELETE RESTRICT,
    UNIQUE (batch_id, source_row_number)
);

CREATE TABLE IF NOT EXISTS atlas_saved_watchlists (
    watchlist_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    symbols JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, name)
);

CREATE TABLE IF NOT EXISTS atlas_saved_scans (
    scan_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    scan_type TEXT NOT NULL,
    configuration JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, name)
);

CREATE TABLE IF NOT EXISTS atlas_user_alerts (
    alert_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    alert_type TEXT NOT NULL,
    configuration JSONB NOT NULL,
    is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    last_evaluated_at TIMESTAMPTZ,
    last_triggered_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, name)
);

CREATE TABLE IF NOT EXISTS atlas_research_notes (
    note_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    title TEXT NOT NULL,
    note_body TEXT NOT NULL,
    tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, symbol, title)
);

DO $atlas$
DECLARE
    table_name TEXT;
BEGIN
    FOREACH table_name IN ARRAY ARRAY[
        'atlas_portfolio_accounts',
        'atlas_portfolio_import_batches',
        'atlas_portfolio_transactions',
        'atlas_portfolio_statement_rows',
        'atlas_saved_watchlists',
        'atlas_saved_scans',
        'atlas_user_alerts',
        'atlas_research_notes'
    ] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', table_name);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', table_name);
        EXECUTE format(
            'CREATE POLICY %I ON %I USING (user_id = current_setting(''atlas.user_id'', true)) WITH CHECK (user_id = current_setting(''atlas.user_id'', true))',
            table_name || '_tenant_isolation',
            table_name
        );
    END LOOP;
END $atlas$;
