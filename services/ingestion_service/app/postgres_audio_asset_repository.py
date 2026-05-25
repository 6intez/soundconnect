import uuid
from typing import Optional

import psycopg
from psycopg.rows import dict_row

from services.ingestion_service.app.audio_asset import AudioAsset
from services.ingestion_service.app.config import Settings


class PostgresAudioAssetRepository:
    def __init__(self, conninfo: str):
        self.conninfo = conninfo

    def ping(self) -> bool:
        with psycopg.connect(self.conninfo) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
                row = cur.fetchone()
                return row[0] == 1

    def save(self, asset: AudioAsset) -> str:
        query = """
        INSERT INTO audio_assets (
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
            owner_user_id
        )
        VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
        )
        ON CONFLICT (asset_id) DO UPDATE SET
            original_filename = EXCLUDED.original_filename,
            stored_filename = EXCLUDED.stored_filename,
            format = EXCLUDED.format,
            source = EXCLUDED.source,
            size_bytes = EXCLUDED.size_bytes,
            sha256 = EXCLUDED.sha256,
            storage_path = EXCLUDED.storage_path,
            normalized_path = EXCLUDED.normalized_path,
            duration_seconds = EXCLUDED.duration_seconds,
            sample_rate = EXCLUDED.sample_rate,
            channels = EXCLUDED.channels,
            status = EXCLUDED.status,
            owner_user_id = COALESCE(audio_assets.owner_user_id, EXCLUDED.owner_user_id),
            updated_at = NOW()
        RETURNING asset_id;
        """

        with psycopg.connect(self.conninfo) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    query,
                    (
                        uuid.UUID(asset.asset_id),
                        asset.original_filename,
                        asset.stored_filename,
                        asset.format,
                        asset.source,
                        asset.size_bytes,
                        asset.sha256,
                        str(asset.storage_path),
                        str(asset.normalized_path) if asset.normalized_path else None,
                        asset.duration_seconds,
                        asset.sample_rate,
                        asset.channels,
                        asset.status,
                        asset.owner_user_id,
                    ),
                )
                row = cur.fetchone()
                return str(row[0])

    def get(self, asset_id: str) -> Optional[dict]:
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

        with psycopg.connect(self.conninfo, row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(query, (uuid.UUID(asset_id),))
                row = cur.fetchone()
                if row is None:
                    return None

                row["asset_id"] = str(row["asset_id"])
                row["created_at"] = row["created_at"].isoformat() if row["created_at"] else None
                row["updated_at"] = row["updated_at"].isoformat() if row["updated_at"] else None
                return dict(row)

    def list_all(self, owner_user_id: Optional[int] = None, is_admin: bool = False) -> list[dict]:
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
        {where_clause}
        ORDER BY created_at DESC;
        """
        params = ()
        where_clause = ""

        if owner_user_id is not None and not is_admin:
            where_clause = "WHERE owner_user_id = %s"
            params = (owner_user_id,)

        with psycopg.connect(self.conninfo, row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(query.format(where_clause=where_clause), params)
                rows = cur.fetchall()

        items = []
        for row in rows:
            item = dict(row)
            item["asset_id"] = str(item["asset_id"])
            item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
            item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
            items.append(item)

        return items
