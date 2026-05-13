import asyncio
import io
import json
import wave

from services.ingestion_service.app.config import Settings
from services.ingestion_service.app.main import upload_audio_raw, get_asset_metadata, get_assets_list
from services.ingestion_service.app.postgres_audio_asset_repository import PostgresAudioAssetRepository


class FakeRequest:
    def __init__(self, payload: bytes):
        self._payload = payload

    async def body(self) -> bytes:
        return self._payload


def build_wav_bytes() -> bytes:
    buffer = io.BytesIO()

    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(2)
        wav_file.setsampwidth(2)
        wav_file.setframerate(44100)
        wav_file.writeframes(b"\x00\x00\x00\x00" * 44100)

    return buffer.getvalue()


async def main_async():
    print("ПРОВЕРКА ШАГА 16 — POSTGRES REPOSITORY")

    repository = PostgresAudioAssetRepository(Settings.postgres_conninfo())
    print(f"repository ping == True: {repository.ping() is True}")

    upload_result = await upload_audio_raw(
        request=FakeRequest(build_wav_bytes()),
        filename="step16_input.wav",
        source="upload",
    )

    asset_id = upload_result["asset_id"]
    print(f"uploaded asset_id: {asset_id}")
    print(f"persisted_asset_id matches: {upload_result['persisted_asset_id'] == asset_id}")

    item = get_asset_metadata(asset_id)
    print(f"get_asset_metadata asset_id matches: {item['asset_id'] == asset_id}")
    print(f"status == 'preprocessed': {item['status'] == 'preprocessed'}")
    print(f"sample_rate == {Settings.TARGET_SAMPLE_RATE}: {item['sample_rate'] == Settings.TARGET_SAMPLE_RATE}")
    print(f"channels == {Settings.TARGET_CHANNELS}: {item['channels'] == Settings.TARGET_CHANNELS}")

    items_result = get_assets_list()
    ids = [x["asset_id"] for x in items_result["items"]]
    print(f"asset_id in list: {asset_id in ids}")
    print(f"total >= 1: {items_result['total'] >= 1}")

    print("\nОДНА ЗАПИСЬ ИЗ POSTGRES")
    print(json.dumps(item, ensure_ascii=False, indent=2))

    print("\nПЕРВЫЕ 2 ЭЛЕМЕНТА СПИСКА")
    print(json.dumps(items_result["items"][:2], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main_async())