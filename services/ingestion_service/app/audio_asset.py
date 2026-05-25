from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from services.ingestion_service.app.storage_service import StoredAudioFile


@dataclass
class AudioAsset:
    asset_id: str
    original_filename: str
    stored_filename: str
    format: str
    source: str
    size_bytes: int
    sha256: str
    storage_path: Path
    normalized_path: Optional[Path] = None
    duration_seconds: Optional[float] = None
    sample_rate: Optional[int] = None
    channels: Optional[int] = None
    status: str = "uploaded"
    owner_user_id: Optional[int] = None

    @classmethod
    def from_stored_file(
        cls,
        stored_file: StoredAudioFile,
        source: str = "upload",
        owner_user_id: Optional[int] = None,
    ) -> "AudioAsset":
        return cls(
            asset_id=stored_file.asset_id,
            original_filename=stored_file.original_filename,
            stored_filename=stored_file.stored_filename,
            format=stored_file.extension,
            source=source,
            size_bytes=stored_file.size_bytes,
            sha256=stored_file.sha256,
            storage_path=stored_file.storage_path,
            normalized_path=None,
            duration_seconds=None,
            sample_rate=None,
            channels=None,
            status="uploaded",
            owner_user_id=owner_user_id,
        )

    def apply_preprocessing_result(
        self,
        normalized_path: Path,
        duration_seconds: Optional[float],
        sample_rate: Optional[int],
        channels: Optional[int],
    ) -> None:
        self.normalized_path = normalized_path
        self.duration_seconds = duration_seconds
        self.sample_rate = sample_rate
        self.channels = channels
        self.status = "preprocessed"
