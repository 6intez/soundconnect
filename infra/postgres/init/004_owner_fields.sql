ALTER TABLE audio_assets
    ADD COLUMN IF NOT EXISTS owner_user_id BIGINT NULL;

CREATE INDEX IF NOT EXISTS idx_audio_assets_owner_user_id
    ON audio_assets(owner_user_id);

ALTER TABLE match_reports
    ADD COLUMN IF NOT EXISTS owner_user_id BIGINT NULL;

CREATE INDEX IF NOT EXISTS idx_match_reports_owner_user_id
    ON match_reports(owner_user_id);

ALTER TABLE deletion_requests
    ADD COLUMN IF NOT EXISTS requester_user_id BIGINT NULL;

CREATE INDEX IF NOT EXISTS idx_deletion_requests_requester_user_id
    ON deletion_requests(requester_user_id);
