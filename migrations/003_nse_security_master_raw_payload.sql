-- Preserve the exact bytes of every NSE security-master snapshot.
ALTER TABLE nse_security_master_snapshots
    ADD COLUMN IF NOT EXISTS raw_payload BYTEA;
