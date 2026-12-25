-- Durable provider observations and reconciliation run evidence.
CREATE TABLE IF NOT EXISTS nse_corporate_action_reconciliation_runs (
    run_id TEXT PRIMARY KEY,
    provider_name TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ NOT NULL,
    window_start DATE,
    window_end DATE,
    exchange_event_count INTEGER NOT NULL,
    provider_event_count INTEGER NOT NULL,
    result_count INTEGER NOT NULL,
    status_counts JSONB NOT NULL,
    provider_coverage JSONB NOT NULL,
    provider_observations JSONB NOT NULL,
    results JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_nse_ca_reconciliation_started_at
    ON nse_corporate_action_reconciliation_runs (started_at DESC);
