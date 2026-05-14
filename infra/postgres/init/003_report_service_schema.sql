CREATE TABLE IF NOT EXISTS match_reports (
    report_id UUID PRIMARY KEY,
    source_asset_id UUID NOT NULL REFERENCES audio_assets(asset_id) ON DELETE CASCADE,
    report_status VARCHAR(32) NOT NULL DEFAULT 'generated',
    top_k INTEGER NOT NULL,
    analysis_duration_ms INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_match_reports_source_asset_id
    ON match_reports(source_asset_id);


CREATE TABLE IF NOT EXISTS match_report_items (
    item_id UUID PRIMARY KEY,
    report_id UUID NOT NULL REFERENCES match_reports(report_id) ON DELETE CASCADE,
    matched_asset_id UUID NOT NULL REFERENCES audio_assets(asset_id) ON DELETE CASCADE,
    rank_position INTEGER NOT NULL,
    cosine_distance DOUBLE PRECISION NOT NULL,
    vector_similarity_score DOUBLE PRECISION NOT NULL,
    chroma_similarity_score DOUBLE PRECISION NOT NULL,
    final_match_score DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_match_report_items_report_match
        UNIQUE (report_id, matched_asset_id)
);

CREATE INDEX IF NOT EXISTS idx_match_report_items_report_id
    ON match_report_items(report_id);

CREATE INDEX IF NOT EXISTS idx_match_report_items_rank_position
    ON match_report_items(report_id, rank_position);


CREATE TABLE IF NOT EXISTS deletion_requests (
    deletion_request_id UUID PRIMARY KEY,
    report_id UUID NOT NULL REFERENCES match_reports(report_id) ON DELETE CASCADE,
    report_item_id UUID NOT NULL REFERENCES match_report_items(item_id) ON DELETE CASCADE,
    request_reason TEXT NULL,
    requester_subject VARCHAR(255) NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending_review',
    admin_comment TEXT NULL,
    reviewed_at TIMESTAMP NULL,
    reviewer_subject VARCHAR(255) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_deletion_requests_report_item UNIQUE (report_item_id)
);

CREATE INDEX IF NOT EXISTS idx_deletion_requests_report_id
    ON deletion_requests(report_id);

CREATE INDEX IF NOT EXISTS idx_deletion_requests_status
    ON deletion_requests(status);