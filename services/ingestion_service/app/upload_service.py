from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from services.ingestion_service.app.audio_asset import AudioAsset
from services.ingestion_service.app.audio_preprocessing_service import AudioPreprocessingService
from services.ingestion_service.app.postgres_audio_asset_repository import PostgresAudioAssetRepository
from services.ingestion_service.app.storage_service import LocalAudioStorage


@dataclass
class UploadAudioResult:
    asset: AudioAsset
    persisted_asset_id: str


class UploadAudioService:
    def __init__(
        self,
        audio_storage: LocalAudioStorage,
        preprocessing_service: AudioPreprocessingService,
        repository: PostgresAudioAssetRepository,
    ):
        self.audio_storage = audio_storage
        self.preprocessing_service = preprocessing_service
        self.repository = repository

    def upload_audio(
        self,
        source_path: Path,
        original_filename: str,
        source: str = "upload",
        owner_user_id: Optional[int] = None,
    ) -> UploadAudioResult:
        stored_file = self.audio_storage.save_raw_file(
            source_path=source_path,
            original_filename=original_filename,
        )

        asset = AudioAsset.from_stored_file(
            stored_file=stored_file,
            source=source,
            owner_user_id=owner_user_id,
        )

        normalized_path = self.preprocessing_service.convert_to_normalized_wav(
            input_path=asset.storage_path,
            asset_id=asset.asset_id,
        )

        probe = self.preprocessing_service.probe_audio(normalized_path)

        asset.apply_preprocessing_result(
            normalized_path=normalized_path,
            duration_seconds=probe["duration_seconds"],
            sample_rate=probe["sample_rate"],
            channels=probe["channels"],
        )

        persisted_asset_id = self.repository.save(asset)

        return UploadAudioResult(
            asset=asset,
            persisted_asset_id=persisted_asset_id,
        )
