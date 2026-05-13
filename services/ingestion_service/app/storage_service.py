from dataclasses import dataclass
from pathlib import Path
import hashlib
import shutil
import uuid

from services.ingestion_service.app.config import Settings


@dataclass
class StoredAudioFile:
    asset_id: str
    original_filename: str
    stored_filename: str
    extension: str
    size_bytes: int
    sha256: str
    storage_path: Path


class LocalAudioStorage:
    def __init__(self, raw_dir: Path):
        self.raw_dir = raw_dir
        self.raw_dir.mkdir(parents=True, exist_ok=True)

    def save_raw_file(self, source_path: Path, original_filename: str) -> StoredAudioFile:
        if not source_path.exists():
            raise FileNotFoundError(f"Файл не найден: {source_path}")

        extension = Path(original_filename).suffix.lower()
        if extension not in Settings.ALLOWED_EXTENSIONS:
            raise ValueError(f"Недопустимое расширение файла: {extension}")

        source_size_bytes = source_path.stat().st_size
        max_size_bytes = Settings.MAX_FILE_SIZE_MB * 1024 * 1024

        if source_size_bytes > max_size_bytes:
            raise ValueError(
                f"Файл превышает допустимый размер {Settings.MAX_FILE_SIZE_MB} МБ"
            )

        asset_id = str(uuid.uuid4())
        stored_filename = f"{asset_id}{extension}"
        target_path = self.raw_dir / stored_filename

        shutil.copy2(source_path, target_path)

        size_bytes = target_path.stat().st_size
        sha256 = self._calculate_sha256(target_path)

        return StoredAudioFile(
            asset_id=asset_id,
            original_filename=original_filename,
            stored_filename=stored_filename,
            extension=extension,
            size_bytes=size_bytes,
            sha256=sha256,
            storage_path=target_path,
        )

    @staticmethod
    def _calculate_sha256(file_path: Path) -> str:
        digest = hashlib.sha256()
        with file_path.open("rb") as f:
            while True:
                chunk = f.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
        return digest.hexdigest()