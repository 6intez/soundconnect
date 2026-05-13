from typing import Optional

from fastapi import HTTPException

from services.embedding_service.app.audio_features import (
    get_audio_feature_snapshot,
    save_audio_feature_snapshot,
)
from services.embedding_service.app.audio_processing import compute_chroma_snapshot


def save_chroma_snapshot(asset: dict) -> dict:
    payload = compute_chroma_snapshot(asset)

    item = save_audio_feature_snapshot(
        asset_id=asset["asset_id"],
        feature_type="chroma_stft",
        feature_version="v1",
        payload=payload,
    )
    item["payload_preview"] = {
        "sample_rate_loaded": payload["sample_rate_loaded"],
        "frames_count": payload["frames_count"],
        "chroma_mean_first_4": payload["chroma_mean"][:4],
        "chroma_std_first_4": payload["chroma_std"][:4],
    }

    return item


def get_chroma_snapshot(asset_id: str) -> Optional[dict]:
    return get_audio_feature_snapshot(
        asset_id=asset_id,
        feature_type="chroma_stft",
        feature_version="v1",
    )


def compare_chroma_snapshots(left_asset_id: str, right_asset_id: str) -> dict:
    left = get_chroma_snapshot(left_asset_id)
    right = get_chroma_snapshot(right_asset_id)

    if left is None:
        raise HTTPException(
            status_code=404,
            detail=f"chroma snapshot not found for asset_id: {left_asset_id}",
        )

    if right is None:
        raise HTTPException(
            status_code=404,
            detail=f"chroma snapshot not found for asset_id: {right_asset_id}",
        )

    left_payload = left["payload_json"]
    right_payload = right["payload_json"]

    left_mean = left_payload["chroma_mean"]
    right_mean = right_payload["chroma_mean"]

    if len(left_mean) != len(right_mean):
        raise HTTPException(status_code=400, detail="chroma vector size mismatch")

    abs_diff_sum = 0.0

    for left_value, right_value in zip(left_mean, right_mean):
        abs_diff_sum += abs(float(left_value) - float(right_value))

    mean_abs_diff = abs_diff_sum / len(left_mean)
    similarity_score = 1.0 / (1.0 + mean_abs_diff)

    return {
        "left_asset_id": left_asset_id,
        "right_asset_id": right_asset_id,
        "feature_type": "chroma_stft",
        "feature_version": "v1",
        "mean_abs_diff": mean_abs_diff,
        "similarity_score": similarity_score,
        "left_frames_count": left_payload["frames_count"],
        "right_frames_count": right_payload["frames_count"],
    }