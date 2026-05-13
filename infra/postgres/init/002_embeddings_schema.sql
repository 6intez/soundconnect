CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS embedding_jobs (
    job_id UUID PRIMARY KEY,
    asset_id UUID NOT NULL REFERENCES audio_assets(asset_id) ON DELETE CASCADE,
    status VARCHAR(32) NOT NULL,
    error_message TEXT NULL,
    started_at TIMESTAMP NULL,
    finished_at TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_embedding_jobs_asset_id
    ON embedding_jobs(asset_id);

CREATE TABLE IF NOT EXISTS audio_embeddings (
    embedding_id UUID PRIMARY KEY,
    asset_id UUID NOT NULL REFERENCES audio_assets(asset_id) ON DELETE CASCADE,
    embedding_model VARCHAR(64) NOT NULL,
    embedding_version VARCHAR(32) NOT NULL,
    dimension INTEGER NOT NULL,
    embedding vector(128) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_audio_embeddings_asset_model_version
        UNIQUE (asset_id, embedding_model, embedding_version)
);

CREATE INDEX IF NOT EXISTS idx_audio_embeddings_asset_id
    ON audio_embeddings(asset_id);

CREATE INDEX IF NOT EXISTS idx_audio_embeddings_vector_cosine
    ON audio_embeddings
    USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 100);

CREATE TABLE IF NOT EXISTS audio_feature_snapshots (
    feature_id UUID PRIMARY KEY,
    asset_id UUID NOT NULL REFERENCES audio_assets(asset_id) ON DELETE CASCADE,
    feature_type VARCHAR(32) NOT NULL,
    feature_version VARCHAR(32) NOT NULL,
    payload_json JSONB NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_audio_feature_snapshots_asset_type_version
        UNIQUE (asset_id, feature_type, feature_version)
);

CREATE INDEX IF NOT EXISTS idx_audio_feature_snapshots_asset_id
    ON audio_feature_snapshots(asset_id);