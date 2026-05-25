import time
import uuid
from typing import Optional
from fastapi import FastAPI, Header, HTTPException
import psycopg
from psycopg.rows import dict_row

from services.embedding_service.app.db import build_conninfo
from services.embedding_service.app.audio_assets import get_audio_asset
from services.embedding_service.app.matches_service import get_matches_for_asset

app = FastAPI(title="SoundConnect Report Service")


def ensure_owner_schema() -> None:
    query = """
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
    """
    with psycopg.connect(build_conninfo()) as conn:
        with conn.cursor() as cur:
            cur.execute(query)


@app.on_event("startup")
def on_startup() -> None:
    ensure_owner_schema()


def parse_user_id(x_user_id: Optional[str]) -> Optional[int]:
    if not x_user_id:
        return None
    try:
        return int(x_user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid X-User-Id")


def is_admin(x_user_roles: Optional[str]) -> bool:
    return "admin" in {item.strip() for item in (x_user_roles or "").split(",") if item.strip()}


def require_user(x_user_id: Optional[str]) -> int:
    user_id = parse_user_id(x_user_id)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Missing authenticated user")
    return user_id


def assert_asset_access(asset: dict, user_id: int, admin: bool) -> None:
    owner_user_id = asset.get("owner_user_id")
    if owner_user_id is not None and owner_user_id != user_id and not admin:
        raise HTTPException(status_code=403, detail="Forbidden")


def assert_report_access(report: dict, user_id: int, admin: bool) -> None:
    owner_user_id = report.get("owner_user_id")
    if owner_user_id is not None and owner_user_id != user_id and not admin:
        raise HTTPException(status_code=403, detail="Forbidden")


def ping_db() -> bool:
    try:
        with psycopg.connect(build_conninfo()) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
                row = cur.fetchone()
                return row is not None and row[0] == 1
    except Exception:
        return False


def create_match_report(
    source_asset_id: str,
    owner_user_id: int,
    top_k: int,
    analysis_duration_ms: int,
) -> dict:
    report_id = uuid.uuid4()

    query = """
    INSERT INTO match_reports (
        report_id,
        source_asset_id,
        owner_user_id,
        report_status,
        top_k,
        analysis_duration_ms
    )
    VALUES (%s, %s, %s, %s, %s, %s)
    RETURNING
        report_id,
        source_asset_id,
        owner_user_id,
        report_status,
        top_k,
        analysis_duration_ms,
        created_at,
        updated_at;
    """

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (
                    report_id,
                    uuid.UUID(source_asset_id),
                    owner_user_id,
                    "generated",
                    top_k,
                    analysis_duration_ms,
                ),
            )
            row = cur.fetchone()
        conn.commit()

    item = dict(row)
    item["report_id"] = str(item["report_id"])
    item["source_asset_id"] = str(item["source_asset_id"])
    item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
    item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
    return item


def create_match_report_item(
    report_id: str,
    matched_asset_id: str,
    rank_position: int,
    cosine_distance: float,
    vector_similarity_score: float,
    chroma_similarity_score: float,
    final_match_score: float,
) -> dict:
    item_id = uuid.uuid4()

    query = """
    INSERT INTO match_report_items (
        item_id,
        report_id,
        matched_asset_id,
        rank_position,
        cosine_distance,
        vector_similarity_score,
        chroma_similarity_score,
        final_match_score
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    RETURNING
        item_id,
        report_id,
        matched_asset_id,
        rank_position,
        cosine_distance,
        vector_similarity_score,
        chroma_similarity_score,
        final_match_score,
        created_at;
    """

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (
                    item_id,
                    uuid.UUID(report_id),
                    uuid.UUID(matched_asset_id),
                    rank_position,
                    cosine_distance,
                    vector_similarity_score,
                    chroma_similarity_score,
                    final_match_score,
                ),
            )
            row = cur.fetchone()
        conn.commit()

    item = dict(row)
    item["item_id"] = str(item["item_id"])
    item["report_id"] = str(item["report_id"])
    item["matched_asset_id"] = str(item["matched_asset_id"])
    item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
    return item


@app.get("/health")
def health() -> dict:
    db_ok = ping_db()

    return {
        "status": "ok" if db_ok else "degraded",
        "service": "report_service",
        "db": "ok" if db_ok else "unavailable",
    }


@app.post("/api/v1/reports")
def create_report(
    asset_id: str,
    top_k: int = 5,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    try:
        uuid.UUID(asset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid asset_id")

    source_asset = get_audio_asset(asset_id)
    if source_asset is None:
        raise HTTPException(status_code=404, detail=f"asset_id not found: {asset_id}")
    user_id = require_user(x_user_id)
    admin = is_admin(x_user_roles)
    assert_asset_access(source_asset, user_id, admin)

    started = time.perf_counter()
    matches_result = get_matches_for_asset(
        asset_id,
        limit=top_k,
        visible_owner_user_id=user_id,
        include_all_private=admin,
    )
    elapsed_ms = int((time.perf_counter() - started) * 1000)

    report = create_match_report(
        source_asset_id=asset_id,
        owner_user_id=user_id,
        top_k=top_k,
        analysis_duration_ms=elapsed_ms,
    )

    saved_items = []

    for index, match in enumerate(matches_result["items"], start=1):
        saved_item = create_match_report_item(
            report_id=report["report_id"],
            matched_asset_id=match["asset_id"],
            rank_position=index,
            cosine_distance=float(match["cosine_distance"]),
            vector_similarity_score=float(match["vector_similarity_score"]),
            chroma_similarity_score=float(match["chroma_similarity_score"]),
            final_match_score=float(match["final_match_score"]),
        )
        saved_items.append(enrich_report_item_with_asset_info(saved_item))

    return {
        "report": report,
        "source_asset": {
            "asset_id": source_asset["asset_id"],
            "original_filename": source_asset["original_filename"],
            "duration_seconds": source_asset["duration_seconds"],
            "sample_rate": source_asset["sample_rate"],
            "channels": source_asset["channels"],
            "status": source_asset["status"],
            "owner_user_id": source_asset.get("owner_user_id"),
        },
        "items_count": len(saved_items),
        "items": saved_items,
    }


def list_match_reports(owner_user_id: int, admin: bool = False) -> list[dict]:
    where_clause = ""
    params = ()
    if not admin:
        where_clause = "WHERE mr.owner_user_id = %s"
        params = (owner_user_id,)

    query = f"""
    SELECT
        mr.report_id,
        mr.source_asset_id,
        mr.owner_user_id,
        mr.report_status,
        mr.top_k,
        mr.analysis_duration_ms,
        mr.created_at,
        mr.updated_at,
        src.original_filename AS source_original_filename,
        src.duration_seconds AS source_duration_seconds,
        src.sample_rate AS source_sample_rate,
        src.channels AS source_channels,
        COUNT(mri.item_id) AS items_count
    FROM match_reports mr
    LEFT JOIN audio_assets src
      ON src.asset_id = mr.source_asset_id
    LEFT JOIN match_report_items mri
      ON mri.report_id = mr.report_id
    {where_clause}
    GROUP BY
        mr.report_id,
        src.original_filename,
        src.duration_seconds,
        src.sample_rate,
        src.channels
    ORDER BY mr.created_at DESC;
    """

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()

    items = []
    for row in rows:
        item = dict(row)
        item["report_id"] = str(item["report_id"])
        item["source_asset_id"] = str(item["source_asset_id"])
        item["items_count"] = int(item["items_count"])
        item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
        item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
        items.append(item)

    return items


@app.get("/api/v1/reports")
def get_reports(
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    user_id = require_user(x_user_id)
    items = list_match_reports(owner_user_id=user_id, admin=is_admin(x_user_roles))
    return {
        "items_count": len(items),
        "items": items,
    }

def get_match_report(report_id: str) -> Optional[dict]:
    query = """
    SELECT
        report_id,
        source_asset_id,
        owner_user_id,
        report_status,
        top_k,
        analysis_duration_ms,
        created_at,
        updated_at
    FROM match_reports
    WHERE report_id = %s;
    """

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(query, (uuid.UUID(report_id),))
            row = cur.fetchone()

    if row is None:
        return None

    item = dict(row)
    item["report_id"] = str(item["report_id"])
    item["source_asset_id"] = str(item["source_asset_id"])
    item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
    item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
    return item

def create_deletion_request(
    report_id: str,
    report_item_id: str,
    request_reason: Optional[str],
    requester_subject: Optional[str],
    requester_user_id: int,
) -> dict:
    deletion_request_id = uuid.uuid4()

    query = """
    INSERT INTO deletion_requests (
        deletion_request_id,
        report_id,
        report_item_id,
        request_reason,
        requester_subject,
        requester_user_id,
        status
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (report_item_id) DO UPDATE SET
        updated_at = deletion_requests.updated_at
    RETURNING
        deletion_request_id,
        report_id,
        report_item_id,
        request_reason,
        requester_subject,
        requester_user_id,
        status,
        admin_comment,
        reviewed_at,
        reviewer_subject,
        created_at,
        updated_at;
    """

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (
                    deletion_request_id,
                    uuid.UUID(report_id),
                    uuid.UUID(report_item_id),
                    request_reason,
                    requester_subject,
                    requester_user_id,
                    "pending_review",
                ),
            )
            row = cur.fetchone()
        conn.commit()

    item = dict(row)
    item["deletion_request_id"] = str(item["deletion_request_id"])
    item["report_id"] = str(item["report_id"])
    item["report_item_id"] = str(item["report_item_id"])
    item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
    item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
    item["reviewed_at"] = item["reviewed_at"].isoformat() if item["reviewed_at"] else None
    return item

def list_deletion_requests(
    status: Optional[str] = None,
    requester_user_id: Optional[int] = None,
    admin: bool = False,
) -> list[dict]:
    filters = []
    params = []
    if status:
        filters.append("dr.status = %s")
        params.append(status)
    if requester_user_id is not None and not admin:
        filters.append("dr.requester_user_id = %s")
        params.append(requester_user_id)

    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""

    if status:
        query = """
        SELECT
            dr.deletion_request_id,
            dr.report_id,
            dr.report_item_id,
            dr.request_reason,
            dr.requester_subject,
            dr.status,
            dr.admin_comment,
            dr.reviewed_at,
            dr.reviewer_subject,
            dr.created_at,
            dr.updated_at,

            mr.source_asset_id,
            src.original_filename AS source_original_filename,

            mri.matched_asset_id,
            mri.rank_position,
            mri.final_match_score,
            matched.original_filename AS matched_original_filename
        FROM deletion_requests dr
        JOIN match_reports mr
          ON mr.report_id = dr.report_id
        JOIN match_report_items mri
          ON mri.item_id = dr.report_item_id
        LEFT JOIN audio_assets src
          ON src.asset_id = mr.source_asset_id
        LEFT JOIN audio_assets matched
          ON matched.asset_id = mri.matched_asset_id
        {where_clause}
        ORDER BY dr.created_at DESC;
        """
    else:
        query = """
        SELECT
            dr.deletion_request_id,
            dr.report_id,
            dr.report_item_id,
            dr.request_reason,
            dr.requester_subject,
            dr.status,
            dr.admin_comment,
            dr.reviewed_at,
            dr.reviewer_subject,
            dr.created_at,
            dr.updated_at,

            mr.source_asset_id,
            src.original_filename AS source_original_filename,

            mri.matched_asset_id,
            mri.rank_position,
            mri.final_match_score,
            matched.original_filename AS matched_original_filename
        FROM deletion_requests dr
        JOIN match_reports mr
          ON mr.report_id = dr.report_id
        JOIN match_report_items mri
          ON mri.item_id = dr.report_item_id
        LEFT JOIN audio_assets src
          ON src.asset_id = mr.source_asset_id
        LEFT JOIN audio_assets matched
          ON matched.asset_id = mri.matched_asset_id
        {where_clause}
        ORDER BY dr.created_at DESC;
        """
    query = query.format(where_clause=where_clause)

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(query, tuple(params))
            rows = cur.fetchall()

    items = []

    for row in rows:
        item = dict(row)
        item["deletion_request_id"] = str(item["deletion_request_id"])
        item["report_id"] = str(item["report_id"])
        item["report_item_id"] = str(item["report_item_id"])
        item["source_asset_id"] = str(item["source_asset_id"])
        item["matched_asset_id"] = str(item["matched_asset_id"])
        item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
        item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
        item["reviewed_at"] = item["reviewed_at"].isoformat() if item["reviewed_at"] else None
        items.append(item)

    return items


def update_deletion_request_status(
    deletion_request_id: str,
    new_status: str,
    admin_comment: Optional[str],
    reviewer_subject: Optional[str],
) -> Optional[dict]:
    query = """
    UPDATE deletion_requests
    SET
        status = %s,
        admin_comment = %s,
        reviewer_subject = %s,
        reviewed_at = NOW(),
        updated_at = NOW()
    WHERE deletion_request_id = %s
    RETURNING
        deletion_request_id,
        report_id,
        report_item_id,
        request_reason,
        requester_subject,
        status,
        admin_comment,
        reviewed_at,
        reviewer_subject,
        created_at,
        updated_at;
    """

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (
                    new_status,
                    admin_comment,
                    reviewer_subject,
                    uuid.UUID(deletion_request_id),
                ),
            )
            row = cur.fetchone()
        conn.commit()

    if row is None:
        return None

    item = dict(row)
    item["deletion_request_id"] = str(item["deletion_request_id"])
    item["report_id"] = str(item["report_id"])
    item["report_item_id"] = str(item["report_item_id"])
    item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
    item["updated_at"] = item["updated_at"].isoformat() if item["updated_at"] else None
    item["reviewed_at"] = item["reviewed_at"].isoformat() if item["reviewed_at"] else None
    return item

def list_match_report_items(report_id: str) -> list[dict]:
    query = """
    SELECT
        item_id,
        report_id,
        matched_asset_id,
        rank_position,
        cosine_distance,
        vector_similarity_score,
        chroma_similarity_score,
        final_match_score,
        created_at
    FROM match_report_items
    WHERE report_id = %s
    ORDER BY rank_position ASC;
    """

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(query, (uuid.UUID(report_id),))
            rows = cur.fetchall()

    items = []

    for row in rows:
        item = dict(row)
        item["item_id"] = str(item["item_id"])
        item["report_id"] = str(item["report_id"])
        item["matched_asset_id"] = str(item["matched_asset_id"])
        item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
        items.append(item)

    return items

@app.get("/api/v1/reports/{report_id}")
def get_report(
    report_id: str,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    try:
        uuid.UUID(report_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid report_id")

    report = get_match_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"report_id not found: {report_id}")
    user_id = require_user(x_user_id)
    admin = is_admin(x_user_roles)
    assert_report_access(report, user_id, admin)

    source_asset = get_audio_asset(report["source_asset_id"])
    items = list_match_report_items(report_id)
    enriched_items = [enrich_report_item_with_asset_info(item) for item in items]

    return {
        "report": report,
        "source_asset": {
            "asset_id": source_asset["asset_id"],
            "original_filename": source_asset["original_filename"],
            "duration_seconds": source_asset["duration_seconds"],
            "sample_rate": source_asset["sample_rate"],
            "channels": source_asset["channels"],
            "status": source_asset["status"],
            "owner_user_id": source_asset.get("owner_user_id"),
        } if source_asset else None,
        "items_count": len(enriched_items),
        "items": enriched_items,
    }

def get_match_report_item(report_item_id: str) -> Optional[dict]:
    query = """
    SELECT
        item_id,
        report_id,
        matched_asset_id,
        rank_position,
        cosine_distance,
        vector_similarity_score,
        chroma_similarity_score,
        final_match_score,
        created_at
    FROM match_report_items
    WHERE item_id = %s;
    """

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(query, (uuid.UUID(report_item_id),))
            row = cur.fetchone()

    if row is None:
        return None

    item = dict(row)
    item["item_id"] = str(item["item_id"])
    item["report_id"] = str(item["report_id"])
    item["matched_asset_id"] = str(item["matched_asset_id"])
    item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
    return item


@app.post("/api/v1/deletion-requests")
def create_deletion_request_endpoint(
    report_id: str,
    report_item_id: str,
    request_reason: Optional[str] = None,
    requester_subject: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    try:
        uuid.UUID(report_id)
        uuid.UUID(report_item_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid report_id or report_item_id")

    report = get_match_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"report_id not found: {report_id}")
    user_id = require_user(x_user_id)
    assert_report_access(report, user_id, is_admin(x_user_roles))

    report_item = get_match_report_item(report_item_id)
    if report_item is None:
        raise HTTPException(status_code=404, detail=f"report_item_id not found: {report_item_id}")

    if report_item["report_id"] != report_id:
        raise HTTPException(
            status_code=400,
            detail="report_item_id does not belong to report_id",
        )

    deletion_request = create_deletion_request(
        report_id=report_id,
        report_item_id=report_item_id,
        request_reason=request_reason,
        requester_subject=requester_subject,
        requester_user_id=user_id,
    )

    return {
        "deletion_request": deletion_request,
        "report": {
            "report_id": report["report_id"],
            "source_asset_id": report["source_asset_id"],
            "report_status": report["report_status"],
        },
        "report_item": {
            "item_id": report_item["item_id"],
            "matched_asset_id": report_item["matched_asset_id"],
            "rank_position": report_item["rank_position"],
            "final_match_score": report_item["final_match_score"],
        },
    }

def enrich_report_item_with_asset_info(report_item: dict) -> dict:
    matched_asset = get_audio_asset(report_item["matched_asset_id"])

    return {
        "item_id": report_item["item_id"],
        "report_id": report_item["report_id"],
        "matched_asset_id": report_item["matched_asset_id"],
        "rank_position": report_item["rank_position"],
        "cosine_distance": report_item["cosine_distance"],
        "vector_similarity_score": report_item["vector_similarity_score"],
        "chroma_similarity_score": report_item["chroma_similarity_score"],
        "final_match_score": report_item["final_match_score"],
        "created_at": report_item["created_at"],
        "matched_asset": {
            "asset_id": matched_asset["asset_id"],
            "original_filename": matched_asset["original_filename"],
            "duration_seconds": matched_asset["duration_seconds"],
            "sample_rate": matched_asset["sample_rate"],
            "channels": matched_asset["channels"],
            "status": matched_asset["status"],
        } if matched_asset else None,
    }

@app.get("/api/v1/deletion-requests")
def get_deletion_requests(
    status: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    user_id = require_user(x_user_id)
    admin = is_admin(x_user_roles)
    items = list_deletion_requests(status=status, requester_user_id=user_id, admin=admin)

    return {
        "status_filter": status,
        "items_count": len(items),
        "items": items,
    }

@app.post("/api/v1/admin/deletion-requests/review")
def review_deletion_request(
    deletion_request_id: str,
    new_status: str,
    admin_comment: Optional[str] = None,
    reviewer_subject: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    require_user(x_user_id)
    if not is_admin(x_user_roles):
        raise HTTPException(status_code=403, detail="Forbidden")

    try:
        uuid.UUID(deletion_request_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid deletion_request_id")

    if new_status not in ("approved", "rejected"):
        raise HTTPException(
            status_code=400,
            detail="new_status must be 'approved' or 'rejected'",
        )

    updated_item = update_deletion_request_status(
        deletion_request_id=deletion_request_id,
        new_status=new_status,
        admin_comment=admin_comment,
        reviewer_subject=reviewer_subject,
    )

    if updated_item is None:
        raise HTTPException(
            status_code=404,
            detail=f"deletion_request_id not found: {deletion_request_id}",
        )

    return {
        "deletion_request": updated_item,
    }
