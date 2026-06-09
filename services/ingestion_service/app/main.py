from pathlib import Path
from uuid import uuid4

from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse
import psycopg

from services.ingestion_service.app.config import Settings
from services.ingestion_service.app.storage_service import LocalAudioStorage
from services.ingestion_service.app.audio_preprocessing_service import AudioPreprocessingService
from services.ingestion_service.app.postgres_audio_asset_repository import PostgresAudioAssetRepository
from services.ingestion_service.app.upload_service import UploadAudioService


app = FastAPI(title="SoundConnect Ingestion Service")


def build_repository() -> PostgresAudioAssetRepository:
    return PostgresAudioAssetRepository(Settings.postgres_conninfo())


def build_upload_service() -> UploadAudioService:
    return UploadAudioService(
        audio_storage=LocalAudioStorage(Settings.RAW_DIR),
        preprocessing_service=AudioPreprocessingService(Settings.NORMALIZED_DIR),
        repository=build_repository(),
    )


def ensure_owner_schema() -> None:
    query = """
    ALTER TABLE audio_assets
        ADD COLUMN IF NOT EXISTS owner_user_id BIGINT NULL;

    CREATE INDEX IF NOT EXISTS idx_audio_assets_owner_user_id
        ON audio_assets(owner_user_id);
    """
    with psycopg.connect(Settings.postgres_conninfo()) as conn:
        with conn.cursor() as cur:
            cur.execute(query)


def read_upload_html() -> str:
    html_path = Path(__file__).resolve().parent / "static" / "upload.html"
    if not html_path.exists():
        raise FileNotFoundError(f"HTML file not found: {html_path}")
    return html_path.read_text(encoding="utf-8")


def parse_user_id(x_user_id: Optional[str]) -> Optional[int]:
    if not x_user_id:
        return None
    try:
        return int(x_user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid X-User-Id")


def is_admin(x_user_roles: Optional[str]) -> bool:
    return "admin" in {item.strip() for item in (x_user_roles or "").split(",") if item.strip()}


def require_user(x_user_id: Optional[str]) -> int:
    user_id = parse_user_id(x_user_id)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Missing authenticated user")
    return user_id


@app.on_event("startup")
def on_startup() -> None:
    Settings.ensure_directories()
    ensure_owner_schema()


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "ingestion_service",
    }


@app.get("/ui/upload", response_class=HTMLResponse)
def upload_page() -> HTMLResponse:
    return HTMLResponse(content=read_upload_html())


@app.get("/ui/upload-test", response_class=HTMLResponse)
def upload_test_page() -> HTMLResponse:
    return HTMLResponse(content=read_upload_html())


@app.get("/api/v1/assets")
def get_assets_list(
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    Settings.ensure_directories()

    user_id = require_user(x_user_id)
    items = build_repository().list_all(owner_user_id=user_id, is_admin=is_admin(x_user_roles))

    return {
        "total": len(items),
        "items": items,
    }


@app.get("/api/v1/assets/{asset_id}")
def get_asset_metadata(
    asset_id: str,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> dict:
    Settings.ensure_directories()

    item = build_repository().get(asset_id)

    if item is None:
        raise HTTPException(status_code=404, detail=f"asset_id not found: {asset_id}")
    user_id = require_user(x_user_id)
    if item.get("owner_user_id") != user_id and not is_admin(x_user_roles):
        raise HTTPException(status_code=403, detail="Forbidden")

    return item


@app.get("/api/v1/assets/{asset_id}/audio")
def get_asset_audio(
    asset_id: str,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_roles: Optional[str] = Header(default=None, alias="X-User-Roles"),
) -> FileResponse:
    Settings.ensure_directories()

    item = build_repository().get(asset_id)

    if item is None:
        raise HTTPException(status_code=404, detail=f"asset_id not found: {asset_id}")
    user_id = require_user(x_user_id)
    if item.get("owner_user_id") != user_id and not is_admin(x_user_roles):
        raise HTTPException(status_code=403, detail="Forbidden")

    audio_path = Path(item.get("normalized_path") or item.get("storage_path") or "")
    if not audio_path.exists() or not audio_path.is_file():
        raise HTTPException(status_code=404, detail="audio file not found")

    return FileResponse(
        path=audio_path,
        media_type="audio/wav" if audio_path.suffix.lower() == ".wav" else "application/octet-stream",
        filename=item.get("original_filename") or audio_path.name,
    )


@app.post("/api/v1/assets/upload/raw")
async def upload_audio_raw(
    request: Request,
    filename: str = Query(..., min_length=1),
    source: str = Query("upload"),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
) -> dict:
    body = await request.body()

    if not body:
        raise HTTPException(status_code=400, detail="Пустое тело запроса")

    extension = Path(filename).suffix.lower()
    if not extension:
        raise HTTPException(status_code=400, detail="У файла должно быть расширение")

    Settings.ensure_directories()
    owner_user_id = require_user(x_user_id)

    temp_path = Settings.TMP_DIR / f"api_upload_{uuid4().hex}{extension}"
    temp_path.write_bytes(body)

    try:
        upload_service = build_upload_service()
        result = upload_service.upload_audio(
            source_path=temp_path,
            original_filename=filename,
            source=source,
            owner_user_id=owner_user_id,
        )

        asset = result.asset

        return {
            "asset_id": asset.asset_id,
            "original_filename": asset.original_filename,
            "stored_filename": asset.stored_filename,
            "format": asset.format,
            "source": asset.source,
            "status": asset.status,
            "size_bytes": asset.size_bytes,
            "sha256": asset.sha256,
            "storage_path": str(asset.storage_path),
            "normalized_path": str(asset.normalized_path) if asset.normalized_path else None,
            "duration_seconds": asset.duration_seconds,
            "sample_rate": asset.sample_rate,
            "channels": asset.channels,
            "persisted_asset_id": result.persisted_asset_id,
            "owner_user_id": asset.owner_user_id,
        }

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Ошибка обработки файла: {exc}") from exc
    finally:
        if temp_path.exists():
            temp_path.unlink()
