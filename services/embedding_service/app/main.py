import uuid

from fastapi import FastAPI, HTTPException

from services.embedding_service.app.db import ping_db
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


def rerank_similar_embeddings_with_chroma(asset_id: str, limit: int = 5) -> dict:
    similar_result = get_similar_embeddings_result(asset_id, limit=limit)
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
def read_source_asset(asset_id: str) -> dict:
    try:
        item = get_audio_asset(asset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid asset_id")

    if item is None:
        raise HTTPException(status_code=404, detail=f"asset_id not found: {asset_id}")

    return item


@app.post("/api/v1/embeddings/build/{asset_id}")
def build_embedding(asset_id: str) -> dict:
    asset = validate_preprocessed_asset(asset_id)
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
def inspect_asset_for_embedding(asset_id: str) -> dict:
    asset = validate_preprocessed_asset(asset_id)
    return inspect_normalized_audio(asset)


@app.get("/api/v1/embeddings/preview-vector/{asset_id}")
def preview_embedding_vector(asset_id: str) -> dict:
    asset = validate_preprocessed_asset(asset_id)
    return preview_baseline_embedding(asset)


@app.post("/api/v1/embeddings/store-vector/{asset_id}")
def store_embedding_vector(asset_id: str) -> dict:
    asset = validate_preprocessed_asset(asset_id)
    return save_baseline_embedding(asset)


@app.get("/api/v1/embeddings/similar/{asset_id}")
def get_similar_embeddings_endpoint(asset_id: str, limit: int = 5) -> dict:
    try:
        uuid.UUID(asset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid asset_id")

    return get_similar_embeddings_result(asset_id, limit=limit)


@app.post("/api/v1/features/store-chroma/{asset_id}")
def store_chroma_snapshot_endpoint(asset_id: str) -> dict:
    asset = validate_preprocessed_asset(asset_id)
    return save_chroma_snapshot(asset)


@app.get("/api/v1/features/compare-chroma")
def compare_chroma_endpoint(left_asset_id: str, right_asset_id: str) -> dict:
    try:
        uuid.UUID(left_asset_id)
        uuid.UUID(right_asset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid asset_id")

    return compare_chroma_snapshots(left_asset_id, right_asset_id)


@app.get("/api/v1/embeddings/rerank/{asset_id}")
def rerank_similar_embeddings_endpoint(asset_id: str, limit: int = 5) -> dict:
    try:
        uuid.UUID(asset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid asset_id")

    return rerank_similar_embeddings_with_chroma(asset_id, limit=limit)

@app.get("/api/v1/matches/{asset_id}")
def get_matches_endpoint(asset_id: str, limit: int = 5) -> dict:
    try:
        uuid.UUID(asset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid asset_id")

    return get_matches_for_asset(asset_id, limit=limit)