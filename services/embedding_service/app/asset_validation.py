from pathlib import Path

from fastapi import HTTPException

from services.embedding_service.app.audio_assets import get_audio_asset


def validate_preprocessed_asset(asset_id: str) -> dict:
    try:
        asset = get_audio_asset(asset_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid asset_id")

    if asset is None:
        raise HTTPException(status_code=404, detail=f"asset_id not found: {asset_id}")

    if asset["status"] != "preprocessed":
        raise HTTPException(
            status_code=400,
            detail=f"asset is not ready. expected status='preprocessed', got '{asset['status']}'",
        )

    if not asset["normalized_path"]:
        raise HTTPException(status_code=400, detail="normalized_path is empty")

    normalized_file = Path(asset["normalized_path"])

    if not normalized_file.exists():
        raise HTTPException(
            status_code=404,
            detail=f"normalized file not found: {asset['normalized_path']}",
        )

    return asset