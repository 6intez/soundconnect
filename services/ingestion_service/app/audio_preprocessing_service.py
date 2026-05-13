from pathlib import Path
import json
import subprocess

from services.ingestion_service.app.config import Settings


class AudioPreprocessingService:
    def __init__(self, normalized_dir: Path):
        self.normalized_dir = normalized_dir
        self.normalized_dir.mkdir(parents=True, exist_ok=True)

    def build_normalized_path(self, asset_id: str) -> Path:
        return self.normalized_dir / f"{asset_id}.wav"

    def convert_to_normalized_wav(self, input_path: Path, asset_id: str) -> Path:
        if not input_path.exists():
            raise FileNotFoundError(f"Файл не найден: {input_path}")

        output_path = self.build_normalized_path(asset_id)

        command = [
            "ffmpeg",
            "-y",
            "-i", str(input_path),
            "-ar", str(Settings.TARGET_SAMPLE_RATE),
            "-ac", str(Settings.TARGET_CHANNELS),
            "-vn",
            str(output_path),
        ]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True
        )

        if result.returncode != 0:
            raise RuntimeError(
                "FFmpeg завершился с ошибкой:\n"
                f"{result.stderr}"
            )

        if not output_path.exists():
            raise RuntimeError("Нормализованный файл не был создан")

        return output_path

    def probe_audio(self, file_path: Path) -> dict:
        if not file_path.exists():
            raise FileNotFoundError(f"Файл не найден: {file_path}")

        command = [
            "ffprobe",
            "-v", "quiet",
            "-print_format", "json",
            "-show_streams",
            "-show_format",
            str(file_path),
        ]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True
        )

        if result.returncode != 0:
            raise RuntimeError(
                "FFprobe завершился с ошибкой:\n"
                f"{result.stderr}"
            )

        data = json.loads(result.stdout)

        audio_stream = None
        for stream in data.get("streams", []):
            if stream.get("codec_type") == "audio":
                audio_stream = stream
                break

        if audio_stream is None:
            raise RuntimeError("Аудиопоток не найден")

        duration = data.get("format", {}).get("duration")

        return {
            "duration_seconds": float(duration) if duration else None,
            "sample_rate": int(audio_stream["sample_rate"]) if audio_stream.get("sample_rate") else None,
            "channels": int(audio_stream["channels"]) if audio_stream.get("channels") else None,
            "codec_name": audio_stream.get("codec_name"),
        }