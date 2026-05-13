from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import json

from services.ingestion_service.app.audio_asset import AudioAsset


class AudioAssetMetadataStorage:
    def __init__(self, metadata_dir: Path):
        self.metadata_dir = metadata_dir
        self.metadata_dir.mkdir(parents=True, exist_ok=True)

    def save(self, asset: AudioAsset) -> Path:
        metadata = asdict(asset)

        metadata["storage_path"] = str(asset.storage_path)
        metadata["normalized_path"] = (
            str(asset.normalized_path) if asset.normalized_path is not None else None
        )
        metadata["saved_at"] = datetime.utcnow().isoformat()

        target_path = self.metadata_dir / f"{asset.asset_id}.json"

        with target_path.open("w", encoding="utf-8") as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)

        return target_path

    def load(self, asset_id: str) -> dict:
        target_path = self.metadata_dir / f"{asset_id}.json"
        if not target_path.exists():
            raise FileNotFoundError(f"Metadata file not found for asset_id={asset_id}")

        with target_path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def exists(self, asset_id: str) -> bool:
        target_path = self.metadata_dir / f"{asset_id}.json"
        return target_path.exists()

    def list_all(self) -> list[dict]:
        items = []

        for json_file in self.metadata_dir.glob("*.json"):
            with json_file.open("r", encoding="utf-8") as f:
                item = json.load(f)
                items.append(item)

        items.sort(
            key=lambda x: x.get("saved_at", ""),
            reverse=True
        )

        return items