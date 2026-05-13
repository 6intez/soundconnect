CREATE TABLE IF NOT EXISTS audio_assets (
    asset_id UUID PRIMARY KEY,
    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL,
    format VARCHAR(32) NOT NULL,
    source VARCHAR(64) NOT NULL,
    size_bytes BIGINT NOT NULL,
    sha256 VARCHAR(64) NOT NULL,
    storage_path TEXT NOT NULL,
    normalized_path TEXT NULL,
    duration_seconds DOUBLE PRECISION NULL,
    sample_rate INTEGER NULL,
    channels INTEGER NULL,
    status VARCHAR(64) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audio_assets_status
    ON audio_assets(status);

CREATE INDEX IF NOT EXISTS idx_audio_assets_created_at
    ON audio_assets(created_at DESC);