from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse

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


def read_upload_html() -> str:
    html_path = Path(__file__).resolve().parent / "static" / "upload.html"
    if not html_path.exists():
        raise FileNotFoundError(f"HTML file not found: {html_path}")
    return html_path.read_text(encoding="utf-8")


@app.on_event("startup")
def on_startup() -> None:
    Settings.ensure_directories()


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
def get_assets_list() -> dict:
    Settings.ensure_directories()

    items = build_repository().list_all()

    return {
        "total": len(items),
        "items": items,
    }


@app.get("/api/v1/assets/{asset_id}")
def get_asset_metadata(asset_id: str) -> dict:
    Settings.ensure_directories()

    item = build_repository().get(asset_id)

    if item is None:
        raise HTTPException(status_code=404, detail=f"asset_id not found: {asset_id}")

    return item


@app.post("/api/v1/assets/upload/raw")
async def upload_audio_raw(
    request: Request,
    filename: str = Query(..., min_length=1),
    source: str = Query("upload"),
) -> dict:
    body = await request.body()

    if not body:
        raise HTTPException(status_code=400, detail="Пустое тело запроса")

    extension = Path(filename).suffix.lower()
    if not extension:
        raise HTTPException(status_code=400, detail="У файла должно быть расширение")

    Settings.ensure_directories()

    temp_path = Settings.TMP_DIR / f"api_upload_{uuid4().hex}{extension}"
    temp_path.write_bytes(body)

    try:
        upload_service = build_upload_service()
        result = upload_service.upload_audio(
            source_path=temp_path,
            original_filename=filename,
            source=source,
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