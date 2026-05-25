import uuid
from typing import Optional

import psycopg
from psycopg.rows import dict_row

from services.embedding_service.app.db import build_conninfo


def get_audio_asset(asset_id: str) -> Optional[dict]:
    query = """
    SELECT
        asset_id,
        original_filename,
        stored_filename,
        format,
        source,
        size_bytes,
        sha256,
        storage_path,
        normalized_path,
        duration_seconds,
        sample_rate,
        channels,
        status,
        owner_user_id,
        created_at,
        updated_at
    FROM audio_assets
    WHERE asset_id = %s;
    """

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(query, (uuid.UUID(asset_id),))
            row = cur.fetchone()

    if row is None:
        return None

    item = dict(row)
    item["asset_id"] = str(item["asset_id"])
    item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
    item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
    return item
