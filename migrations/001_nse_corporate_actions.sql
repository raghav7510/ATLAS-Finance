-- Initial durable NSE corporate-actions observation schema.
CREATE TABLE IF NOT EXISTS nse_corporate_action_ingestion_runs (
    run_id TEXT PRIMARY KEY,
    source_url TEXT NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL,
    http_status INTEGER NOT NULL,
    payload_sha256 TEXT NOT NULL,
    payload_bytes BIGINT NOT NULL,
    item_count INTEGER NOT NULL,
    http_metadata JSONB NOT NULL,
    channel_metadata JSONB NOT NULL,
    raw_payload BYTEA NOT NULL
);
CREATE TABLE IF NOT EXISTS nse_corporate_action_observations (
    observation_id TEXT PRIMARY KEY,
    source_guid TEXT,
    source_url TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    item_link TEXT NOT NULL,
    pub_date_raw TEXT NOT NULL,
    published_at_utc TIMESTAMPTZ,
    published_at_local_unqualified TIMESTAMP,
    published_at_parse_status TEXT NOT NULL,
    company_name TEXT,
    ex_date DATE,
    title_parse_status TEXT NOT NULL,
    source_fields JSONB NOT NULL,
    first_seen_at TIMESTAMPTZ NOT NULL,
    last_seen_at TIMESTAMPTZ NOT NULL,
    seen_count BIGINT NOT NULL DEFAULT 1,
    latest_payload_sha256 TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_nse_ca_observations_ex_date
    ON nse_corporate_action_observations (ex_date);
CREATE INDEX IF NOT EXISTS idx_nse_ca_observations_company
    ON nse_corporate_action_observations (company_name);
CREATE INDEX IF NOT EXISTS idx_nse_ca_runs_retrieved_at
    ON nse_corporate_action_ingestion_runs (retrieved_at DESC);
CREATE TABLE IF NOT EXISTS nse_corporate_action_event_candidates (
    observation_id TEXT PRIMARY KEY REFERENCES nse_corporate_action_observations(observation_id) ON DELETE CASCADE,
    company_name TEXT,
    ex_date DATE,
    series TEXT,
    event_type TEXT NOT NULL,
    normalization_status TEXT NOT NULL,
    value NUMERIC,
    value_unit TEXT,
    ratio_numerator NUMERIC,
    ratio_denominator NUMERIC,
    raw_purpose TEXT NOT NULL,
    normalization_rule TEXT,
    identity_status TEXT NOT NULL,
    normalized_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_nse_ca_candidates_ex_date
    ON nse_corporate_action_event_candidates (ex_date);
CREATE INDEX IF NOT EXISTS idx_nse_ca_candidates_status
    ON nse_corporate_action_event_candidates (normalization_status, identity_status);
