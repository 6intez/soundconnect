import json
import uuid
from typing import Optional

import psycopg
from psycopg.rows import dict_row

from services.embedding_service.app.db import build_conninfo


def save_audio_feature_snapshot(
    asset_id: str,
    feature_type: str,
    feature_version: str,
    payload: dict,
) -> dict:
    feature_id = uuid.uuid4()

    query = """
    INSERT INTO audio_feature_snapshots (
        feature_id,
        asset_id,
        feature_type,
        feature_version,
        payload_json
    )
    VALUES (
        %s,
        %s,
        %s,
        %s,
        CAST(%s AS jsonb)
    )
    ON CONFLICT (asset_id, feature_type, feature_version)
    DO UPDATE SET
        payload_json = EXCLUDED.payload_json,
        updated_at = NOW()
    RETURNING
        feature_id,
        asset_id,
        feature_type,
        feature_version,
        payload_json,
        created_at,
        updated_at;
    """

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (
                    feature_id,
                    uuid.UUID(asset_id),
                    feature_type,
                    feature_version,
                    json.dumps(payload),
                ),
            )
            row = cur.fetchone()
        conn.commit()

    item = dict(row)
    item["feature_id"] = str(item["feature_id"])
    item["asset_id"] = str(item["asset_id"])
    item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
    item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
    return item


def get_audio_feature_snapshot(
    asset_id: str,
    feature_type: str,
    feature_version: str,
) -> Optional[dict]:
    query = """
    SELECT
        feature_id,
        asset_id,
        feature_type,
        feature_version,
        payload_json,
        created_at,
        updated_at
    FROM audio_feature_snapshots
    WHERE asset_id = %s
      AND feature_type = %s
      AND feature_version = %s;
    """

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (
                    uuid.UUID(asset_id),
                    feature_type,
                    feature_version,
                ),
            )
            row = cur.fetchone()

    if row is None:
        return None

    item = dict(row)
    item["feature_id"] = str(item["feature_id"])
    item["asset_id"] = str(item["asset_id"])
    item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
    item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
    return item