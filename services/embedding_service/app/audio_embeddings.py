import uuid
from typing import List

import psycopg
from psycopg.rows import dict_row

from services.embedding_service.app.db import build_conninfo


def save_audio_embedding(
    asset_id: str,
    vector: list,
    embedding_model: str,
    embedding_version: str,
) -> dict:
    embedding_id = uuid.uuid4()
    vector_literal = "[" + ",".join(str(value) for value in vector) + "]"

    query = """
    INSERT INTO audio_embeddings (
        embedding_id,
        asset_id,
        embedding_model,
        embedding_version,
        dimension,
        embedding
    )
    VALUES (
        %s,
        %s,
        %s,
        %s,
        %s,
        CAST(%s AS vector)
    )
    ON CONFLICT (asset_id, embedding_model, embedding_version)
    DO UPDATE SET
        dimension = EXCLUDED.dimension,
        embedding = EXCLUDED.embedding,
        updated_at = NOW()
    RETURNING
        embedding_id,
        asset_id,
        embedding_model,
        embedding_version,
        dimension,
        created_at,
        updated_at;
    """

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (
                    embedding_id,
                    uuid.UUID(asset_id),
                    embedding_model,
                    embedding_version,
                    len(vector),
                    vector_literal,
                ),
            )
            row = cur.fetchone()
        conn.commit()

    item = dict(row)
    item["embedding_id"] = str(item["embedding_id"])
    item["asset_id"] = str(item["asset_id"])
    item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
    item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
    return item


def find_similar_embeddings(
    asset_id: str,
    embedding_model: str = "librosa_mfcc_baseline",
    embedding_version: str = "v1",
    limit: int = 5,
    visible_owner_user_id: int | None = None,
    include_all_private: bool = False,
) -> List[dict]:
    visibility_clause = ""
    params = [
        uuid.UUID(asset_id),
        embedding_model,
        embedding_version,
    ]

    if not include_all_private:
        visibility_clause = """
      AND (
            candidate_asset.owner_user_id IS NULL
            OR candidate_asset.owner_user_id = %s
      )
        """
        params.append(visible_owner_user_id)

    query = """
    SELECT
        ae.asset_id,
        ae.embedding_model,
        ae.embedding_version,
        ae.dimension,
        (ae.embedding <=> ref.embedding) AS cosine_distance
    FROM audio_embeddings AS ae
    JOIN audio_embeddings AS ref
      ON ref.asset_id = %s
     AND ref.embedding_model = %s
     AND ref.embedding_version = %s
    JOIN audio_assets AS candidate_asset
      ON candidate_asset.asset_id = ae.asset_id
    WHERE ae.asset_id <> ref.asset_id
      AND ae.embedding_model = ref.embedding_model
      AND ae.embedding_version = ref.embedding_version
      {visibility_clause}
    ORDER BY ae.embedding <=> ref.embedding
    LIMIT %s;
    """
    params.append(limit)

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(query.format(visibility_clause=visibility_clause), tuple(params))
            rows = cur.fetchall()

    result = []

    for row in rows:
        item = dict(row)
        item["asset_id"] = str(item["asset_id"])
        item["cosine_distance"] = float(item["cosine_distance"])
        result.append(item)

    return result
