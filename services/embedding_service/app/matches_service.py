from services.embedding_service.app.embedding_service import (
    get_similar_embeddings,
)
from services.embedding_service.app.chroma_service import (
    compare_chroma_snapshots,
)


def get_matches_for_asset(
    asset_id: str,
    limit: int = 5,
    visible_owner_user_id: int | None = None,
    include_all_private: bool = False,
) -> dict:
    similar_result = get_similar_embeddings(
        asset_id,
        limit=limit,
        visible_owner_user_id=visible_owner_user_id,
        include_all_private=include_all_private,
    )
    candidates = similar_result["items"]

    matches = []

    for candidate in candidates:
        candidate_asset_id = candidate["asset_id"]
        cosine_distance = float(candidate["cosine_distance"])

        vector_similarity_score = 1.0 - cosine_distance
        if vector_similarity_score < 0.0:
            vector_similarity_score = 0.0
        if vector_similarity_score > 1.0:
            vector_similarity_score = 1.0

        chroma_result = compare_chroma_snapshots(
            left_asset_id=asset_id,
            right_asset_id=candidate_asset_id,
        )
        chroma_similarity_score = float(chroma_result["similarity_score"])

        final_match_score = (vector_similarity_score + chroma_similarity_score) / 2.0

        matches.append(
            {
                "asset_id": candidate_asset_id,
                "embedding_model": candidate["embedding_model"],
                "embedding_version": candidate["embedding_version"],
                "dimension": candidate["dimension"],
                "cosine_distance": cosine_distance,
                "vector_similarity_score": vector_similarity_score,
                "chroma_similarity_score": chroma_similarity_score,
                "final_match_score": final_match_score,
            }
        )

    matches.sort(
        key=lambda item: (
            -item["final_match_score"],
            item["cosine_distance"],
        )
    )

    return {
        "asset_id": asset_id,
        "limit": limit,
        "items": matches,
    }
