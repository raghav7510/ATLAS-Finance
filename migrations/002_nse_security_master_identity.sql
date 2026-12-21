-- Versioned NSE security-master snapshots and strict event identity fields.
CREATE TABLE IF NOT EXISTS nse_security_master_snapshots (
    payload_sha256 TEXT PRIMARY KEY,
    source_url TEXT NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL,
    payload_bytes BIGINT NOT NULL,
    row_count INTEGER NOT NULL,
    metadata JSONB NOT NULL
);
CREATE TABLE IF NOT EXISTS nse_security_master_instruments (
    payload_sha256 TEXT NOT NULL REFERENCES nse_security_master_snapshots(payload_sha256) ON DELETE CASCADE,
    symbol TEXT NOT NULL,
    series TEXT NOT NULL,
    company_name TEXT NOT NULL,
    isin TEXT NOT NULL,
    PRIMARY KEY (payload_sha256, symbol, series)
);
CREATE INDEX IF NOT EXISTS idx_nse_security_master_isin
    ON nse_security_master_instruments (isin);
ALTER TABLE nse_corporate_action_event_candidates
    ADD COLUMN IF NOT EXISTS symbol TEXT;
ALTER TABLE nse_corporate_action_event_candidates
    ADD COLUMN IF NOT EXISTS isin TEXT;
ALTER TABLE nse_corporate_action_event_candidates
    ADD COLUMN IF NOT EXISTS identity_match_method TEXT;
ALTER TABLE nse_corporate_action_event_candidates
    ADD COLUMN IF NOT EXISTS identity_candidate_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE nse_corporate_action_event_candidates
    ADD COLUMN IF NOT EXISTS security_master_sha256 TEXT;
CREATE INDEX IF NOT EXISTS idx_nse_ca_candidates_isin_ex_date
    ON nse_corporate_action_event_candidates (isin, ex_date);
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_nse_ca_candidate_security_master'
    ) THEN
        ALTER TABLE nse_corporate_action_event_candidates
            ADD CONSTRAINT fk_nse_ca_candidate_security_master
            FOREIGN KEY (security_master_sha256)
            REFERENCES nse_security_master_snapshots(payload_sha256);
    END IF;
END $$;
