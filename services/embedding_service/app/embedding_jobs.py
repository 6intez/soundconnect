from datetime import datetime
import uuid

import psycopg
from psycopg.rows import dict_row

from services.embedding_service.app.db import build_conninfo


def create_embedding_job(asset_id: str) -> dict:
    job_id = uuid.uuid4()

    query = """
    INSERT INTO embedding_jobs (
        job_id,
        asset_id,
        status,
        error_message,
        started_at,
        finished_at
    )
    VALUES (%s, %s, %s, %s, %s, %s)
    RETURNING
        job_id,
        asset_id,
        status,
        error_message,
        started_at,
        finished_at,
        created_at,
        updated_at;
    """

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (
                    job_id,
                    uuid.UUID(asset_id),
                    "pending",
                    None,
                    None,
                    None,
                ),
            )
            row = cur.fetchone()
        conn.commit()

    item = dict(row)
    item["job_id"] = str(item["job_id"])
    item["asset_id"] = str(item["asset_id"])
    item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
    item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
    item["started_at"] = item["started_at"].isoformat() if item["started_at"] else None
    item["finished_at"] = item["finished_at"].isoformat() if item["finished_at"] else None
    return item


def mark_embedding_job_processing(job_id: str) -> dict:
    query = """
    UPDATE embedding_jobs
    SET
        status = %s,
        started_at = %s,
        updated_at = NOW()
    WHERE job_id = %s
    RETURNING
        job_id,
        asset_id,
        status,
        error_message,
        started_at,
        finished_at,
        created_at,
        updated_at;
    """

    started_at = datetime.utcnow()

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (
                    "processing",
                    started_at,
                    uuid.UUID(job_id),
                ),
            )
            row = cur.fetchone()
        conn.commit()

    item = dict(row)
    item["job_id"] = str(item["job_id"])
    item["asset_id"] = str(item["asset_id"])
    item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
    item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
    item["started_at"] = item["started_at"].isoformat() if item["started_at"] else None
    item["finished_at"] = item["finished_at"].isoformat() if item["finished_at"] else None
    return item


def mark_embedding_job_completed(job_id: str) -> dict:
    query = """
    UPDATE embedding_jobs
    SET
        status = %s,
        finished_at = %s,
        updated_at = NOW()
    WHERE job_id = %s
    RETURNING
        job_id,
        asset_id,
        status,
        error_message,
        started_at,
        finished_at,
        created_at,
        updated_at;
    """

    finished_at = datetime.utcnow()

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (
                    "completed",
                    finished_at,
                    uuid.UUID(job_id),
                ),
            )
            row = cur.fetchone()
        conn.commit()

    item = dict(row)
    item["job_id"] = str(item["job_id"])
    item["asset_id"] = str(item["asset_id"])
    item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
    item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
    item["started_at"] = item["started_at"].isoformat() if item["started_at"] else None
    item["finished_at"] = item["finished_at"].isoformat() if item["finished_at"] else None
    return item


def mark_embedding_job_failed(job_id: str, error_message: str) -> dict:
    query = """
    UPDATE embedding_jobs
    SET
        status = %s,
        error_message = %s,
        finished_at = %s,
        updated_at = NOW()
    WHERE job_id = %s
    RETURNING
        job_id,
        asset_id,
        status,
        error_message,
        started_at,
        finished_at,
        created_at,
        updated_at;
    """

    finished_at = datetime.utcnow()

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (
                    "failed",
                    error_message,
                    finished_at,
                    uuid.UUID(job_id),
                ),
            )
            row = cur.fetchone()
        conn.commit()

    item = dict(row)
    item["job_id"] = str(item["job_id"])
    item["asset_id"] = str(item["asset_id"])
    item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
    item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
    item["started_at"] = item["started_at"].isoformat() if item["started_at"] else None
    item["finished_at"] = item["finished_at"].isoformat() if item["finished_at"] else None
    return item