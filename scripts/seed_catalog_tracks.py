import argparse
from pathlib import Path
from typing import Iterable, Optional


CATALOG_SOURCE = "catalog-seed"
ALLOWED_EXTENSIONS = {".mp3", ".wav", ".flac", ".ogg", ".m4a"}


def ensure_owner_schema() -> None:
    import psycopg

    from services.embedding_service.app.db import build_conninfo

    query = """
    ALTER TABLE audio_assets
        ADD COLUMN IF NOT EXISTS owner_user_id BIGINT NULL;

    CREATE INDEX IF NOT EXISTS idx_audio_assets_owner_user_id
        ON audio_assets(owner_user_id);

    ALTER TABLE match_reports
        ADD COLUMN IF NOT EXISTS owner_user_id BIGINT NULL;

    CREATE INDEX IF NOT EXISTS idx_match_reports_owner_user_id
        ON match_reports(owner_user_id);

    ALTER TABLE deletion_requests
        ADD COLUMN IF NOT EXISTS requester_user_id BIGINT NULL;

    CREATE INDEX IF NOT EXISTS idx_deletion_requests_requester_user_id
        ON deletion_requests(requester_user_id);
    """

    with psycopg.connect(build_conninfo()) as conn:
        with conn.cursor() as cur:
            cur.execute(query)


def iter_audio_files(paths: list[Path]) -> Iterable[Path]:
    for path in paths:
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.is_file() and child.suffix.lower() in ALLOWED_EXTENSIONS:
                    yield child
        elif path.is_file() and path.suffix.lower() in ALLOWED_EXTENSIONS:
            yield path


def find_catalog_asset_by_sha256(sha256: str) -> Optional[dict]:
    import psycopg
    from psycopg.rows import dict_row

    from services.embedding_service.app.audio_assets import get_audio_asset
    from services.embedding_service.app.db import build_conninfo

    query = """
    SELECT asset_id
    FROM audio_assets
    WHERE sha256 = %s
      AND owner_user_id IS NULL
    ORDER BY created_at DESC
    LIMIT 1;
    """

    with psycopg.connect(build_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(query, (sha256,))
            row = cur.fetchone()

    if row is None:
        return None

    return get_audio_asset(str(row["asset_id"]))


def build_upload_service():
    from services.ingestion_service.app.audio_preprocessing_service import AudioPreprocessingService
    from services.ingestion_service.app.config import Settings
    from services.ingestion_service.app.postgres_audio_asset_repository import PostgresAudioAssetRepository
    from services.ingestion_service.app.storage_service import LocalAudioStorage
    from services.ingestion_service.app.upload_service import UploadAudioService

    return UploadAudioService(
        audio_storage=LocalAudioStorage(Settings.RAW_DIR),
        preprocessing_service=AudioPreprocessingService(Settings.NORMALIZED_DIR),
        repository=PostgresAudioAssetRepository(Settings.postgres_conninfo()),
    )


def ensure_embeddings(asset: dict) -> None:
    from services.embedding_service.app.chroma_service import save_chroma_snapshot
    from services.embedding_service.app.embedding_service import save_baseline_embedding

    save_baseline_embedding(asset)
    save_chroma_snapshot(asset)


def seed_file(path: Path, force: bool) -> dict:
    from services.embedding_service.app.audio_assets import get_audio_asset
    from services.ingestion_service.app.storage_service import LocalAudioStorage

    sha256 = LocalAudioStorage._calculate_sha256(path)

    if not force:
        existing = find_catalog_asset_by_sha256(sha256)
        if existing is not None:
            ensure_embeddings(existing)
            return {
                "asset_id": existing["asset_id"],
                "filename": existing["original_filename"],
                "status": "already_exists",
            }

    result = build_upload_service().upload_audio(
        source_path=path,
        original_filename=path.name,
        source=CATALOG_SOURCE,
        owner_user_id=None,
    )
    asset = get_audio_asset(result.asset.asset_id)
    ensure_embeddings(asset)

    return {
        "asset_id": result.asset.asset_id,
        "filename": path.name,
        "status": "created",
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed public catalog audio tracks with preprocessing, embeddings, and chroma snapshots."
    )
    parser.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="Audio files or directories with mp3/wav/flac/ogg/m4a tracks.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Import files even if the same catalog sha256 already exists.",
    )
    args = parser.parse_args()

    from services.ingestion_service.app.config import Settings

    Settings.ensure_directories()
    ensure_owner_schema()

    files = list(iter_audio_files(args.paths))
    if not files:
        print("No supported audio files found.")
        return

    for file_path in files:
        try:
            item = seed_file(file_path, force=args.force)
            print(f"{item['status']}: {item['filename']} -> {item['asset_id']}")
        except Exception as exc:
            print(f"failed: {file_path} -> {exc}")


if __name__ == "__main__":
    main()
