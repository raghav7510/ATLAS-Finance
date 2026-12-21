-- Track repeated successful retrievals without mutating immutable snapshot metadata.
ALTER TABLE nse_security_master_snapshots
    ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMPTZ;
UPDATE nse_security_master_snapshots
    SET last_seen_at = retrieved_at
    WHERE last_seen_at IS NULL;
ALTER TABLE nse_security_master_snapshots
    ALTER COLUMN last_seen_at SET DEFAULT NOW();
ALTER TABLE nse_security_master_snapshots
    ALTER COLUMN last_seen_at SET NOT NULL;
