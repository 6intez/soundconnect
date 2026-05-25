from services.embedding_service.app.audio_embeddings import (
    find_similar_embeddings,
    save_audio_embedding,
)
from services.embedding_service.app.audio_processing import (
    compute_baseline_embedding_vector,
)


def preview_baseline_embedding(asset: dict) -> dict:
    vector = compute_baseline_embedding_vector(asset)

    return {
        "asset_id": asset["asset_id"],
        "embedding_model": "librosa_mfcc_baseline",
        "embedding_version": "v1",
        "dimension": len(vector),
        "vector_preview": vector[:8],
    }


def save_baseline_embedding(asset: dict) -> dict:
    vector = compute_baseline_embedding_vector(asset)

    item = save_audio_embedding(
        asset_id=asset["asset_id"],
        vector=vector,
        embedding_model="librosa_mfcc_baseline",
        embedding_version="v1",
    )
    item["vector_preview"] = vector[:8]

    return item


def get_similar_embeddings(
    asset_id: str,
    limit: int = 5,
    visible_owner_user_id: int | None = None,
    include_all_private: bool = False,
) -> dict:
    items = find_similar_embeddings(
        asset_id,
        limit=limit,
        visible_owner_user_id=visible_owner_user_id,
        include_all_private=include_all_private,
    )

    return {
        "asset_id": asset_id,
        "embedding_model": "librosa_mfcc_baseline",
        "embedding_version": "v1",
        "limit": limit,
        "items": items,
    }
