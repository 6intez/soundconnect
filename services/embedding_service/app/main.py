import uuid
from typing import Optional

from fastapi import FastAPI, Header, HTTPException

from services.embedding_service.app.db import ping_db
from services.embedding_service.app.db import build_conninfo
from services.embedding_service.app.audio_assets import get_audio_asset
from services.embedding_service.app.embedding_jobs import (
    create_embedding_job,
    mark_embedding_job_completed,
    mark_embedding_job_failed,
    mark_embedding_job_processing,
)
from services.embedding_service.app.audio_processing import inspect_normalized_audio
from services.embedding_service.app.embedding_service import (
    get_similar_embeddings as get_similar_embeddings_result,
    preview_baseline_embedding,
    save_baseline_embedding,
)
from services.embedding_service.app.chroma_service import (
    compare_chroma_snapshots,
    save_chroma_snapshot,
)
from services.embedding_service.app.asset_validation import validate_preprocessed_asset

from services.embedding_service.app.matches_service import get_matches_for_asset
app = FastAPI(title="SoundConnect Embedding Service")


def ensure_owner_schema() -> None:
    import psycopg

    query = """
    ALTER TABLE audio_assets
        ADD COLUMN IF NOT EXISTS owner_user_id BIGINT NULL;

    CREATE INDEX IF NOT EXISTS idx_audio_assets_owner_user_id
        ON audio_assets(owner_user_id);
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


def validate_accessible_preprocessed_asset(
    asset_id: str,
    x_user_id: Optional[str],
    x_user_roles: Optional[str],
) -> dict:
    asset = validate_preprocessed_asset(asset_id)
    assert_asset_access(asset, require_user(x_user_id), is_admin(x_user_roles))
    return asset


def rerank_similar_embeddings_with_chroma(
    asset_id: str,
    limit: int = 5,
    visible_owner_user_id: int | None = None,
    include_all_private: bool = False,
) -> dict:
    similar_result = get_similar_embeddings_result(
        asset_id,
        limit=limit,
        visible_owner_user_id=visible_owner_user_id,
        include_all_private=include_all_private,
    )
    candidates = similar_result["items"]

    reranked_items = []

    for candidate in candidates:
        candidate_asset_id = candidate["asset_id"]

        chroma_result = compare_chroma_snapshots(
            left_asset_id=asset_id,
            right_asset_id=candidate_asset_id,
        )

        reranked_items.append(
            {
                "asset_id": candidate_asset_id,
                "embedding_model": candidate["embedding_model"],
                "embedding_version": candidate["embedding_version"],
                "dimension": candidate["dimension"],
                "cosine_distance": candidate["cosine_distance"],
                "chroma_mean_abs_diff": chroma_result["mean_abs_diff"],
                "chroma_similarity_score": chroma_result["similarity_score"],
            }
        )

    reranked_items.sort(
        key=lambda item: (
            -item["chroma_similarity_score"],
            item["cosine_distance"],
        )
    )

    return {
        "asset_id": asset_id,
        "embedding_model": "librosa_mfcc_baseline",
        "embedding_version": "v1",
        "limit": limit,
        "items": reranked_items,
    }


@app.get("/health")
def health() -> dict:
    db_ok = ping_db()

    return {
        "status": "ok" if db_ok else "degraded",
        "service": "embedding_service",
        "db": "ok" if db_ok else "unavailable",
    }


@app.get("/api/v1/embeddings/source-assets/{asset_id}")
def read_source_asset(
    asset_id: str,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    try:
        item = get_audio_asset(asset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid asset_id")

    if item is None:
        raise HTTPException(status_code=404, detail=f"asset_id not found: {asset_id}")
    assert_asset_access(item, require_user(x_user_id), is_admin(x_user_roles))

    return item


@app.post("/api/v1/embeddings/build/{asset_id}")
def build_embedding(
    asset_id: str,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    asset = validate_accessible_preprocessed_asset(asset_id, x_user_id, x_user_roles)
    job = create_embedding_job(asset_id)

    try:
        mark_embedding_job_processing(job["job_id"])
        embedding_result = save_baseline_embedding(asset)
        chroma_result = save_chroma_snapshot(asset)
        completed_job = mark_embedding_job_completed(job["job_id"])

        return {
            "message": "embedding build completed",
            "job": completed_job,
            "embedding": embedding_result,
            "chroma": chroma_result,
        }
    except Exception as exc:
        failed_job = mark_embedding_job_failed(job["job_id"], str(exc))

        raise HTTPException(
            status_code=500,
            detail={
                "message": "embedding build failed",
                "job": failed_job,
            },
        ) from exc


@app.get("/api/v1/embeddings/inspect/{asset_id}")
def inspect_asset_for_embedding(
    asset_id: str,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    asset = validate_accessible_preprocessed_asset(asset_id, x_user_id, x_user_roles)
    return inspect_normalized_audio(asset)


@app.get("/api/v1/embeddings/preview-vector/{asset_id}")
def preview_embedding_vector(
    asset_id: str,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    asset = validate_accessible_preprocessed_asset(asset_id, x_user_id, x_user_roles)
    return preview_baseline_embedding(asset)


@app.post("/api/v1/embeddings/store-vector/{asset_id}")
def store_embedding_vector(
    asset_id: str,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    asset = validate_accessible_preprocessed_asset(asset_id, x_user_id, x_user_roles)
    return save_baseline_embedding(asset)


@app.get("/api/v1/embeddings/similar/{asset_id}")
def get_similar_embeddings_endpoint(
    asset_id: str,
    limit: int = 5,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    try:
        uuid.UUID(asset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid asset_id")

    user_id = require_user(x_user_id)
    admin = is_admin(x_user_roles)
    asset = get_audio_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail=f"asset_id not found: {asset_id}")
    assert_asset_access(asset, user_id, admin)
    return get_similar_embeddings_result(
        asset_id,
        limit=limit,
        visible_owner_user_id=user_id,
        include_all_private=admin,
    )


@app.post("/api/v1/features/store-chroma/{asset_id}")
def store_chroma_snapshot_endpoint(
    asset_id: str,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    asset = validate_accessible_preprocessed_asset(asset_id, x_user_id, x_user_roles)
    return save_chroma_snapshot(asset)


@app.get("/api/v1/features/compare-chroma")
def compare_chroma_endpoint(
    left_asset_id: str,
    right_asset_id: str,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    try:
        uuid.UUID(left_asset_id)
        uuid.UUID(right_asset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid asset_id")
    left_asset = get_audio_asset(left_asset_id)
    if left_asset is None:
        raise HTTPException(status_code=404, detail=f"asset_id not found: {left_asset_id}")
    assert_asset_access(left_asset, require_user(x_user_id), is_admin(x_user_roles))
    return compare_chroma_snapshots(left_asset_id, right_asset_id)


@app.get("/api/v1/embeddings/rerank/{asset_id}")
def rerank_similar_embeddings_endpoint(
    asset_id: str,
    limit: int = 5,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    try:
        uuid.UUID(asset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid asset_id")
    user_id = require_user(x_user_id)
    admin = is_admin(x_user_roles)
    asset = get_audio_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail=f"asset_id not found: {asset_id}")
    assert_asset_access(asset, user_id, admin)
    return rerank_similar_embeddings_with_chroma(
        asset_id,
        limit=limit,
        visible_owner_user_id=user_id,
        include_all_private=admin,
    )

@app.get("/api/v1/matches/{asset_id}")
def get_matches_endpoint(
    asset_id: str,
    limit: int = 5,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    try:
        uuid.UUID(asset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid asset_id")
    user_id = require_user(x_user_id)
    admin = is_admin(x_user_roles)
    asset = get_audio_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail=f"asset_id not found: {asset_id}")
    assert_asset_access(asset, user_id, admin)
    return get_matches_for_asset(
        asset_id,
        limit=limit,
        visible_owner_user_id=user_id,
        include_all_private=admin,
    )
