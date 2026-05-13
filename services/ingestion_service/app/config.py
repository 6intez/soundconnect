from pathlib import Path
import os


def load_env_file() -> None:
    env_path = Path(__file__).resolve().parents[3] / ".env"

    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_env_file()


class Settings:
    BASE_DIR = Path(__file__).resolve().parents[3]

    STORAGE_DIR = BASE_DIR / "storage"
    RAW_DIR = STORAGE_DIR / "raw"
    NORMALIZED_DIR = STORAGE_DIR / "normalized"
    METADATA_DIR = STORAGE_DIR / "metadata"
    TMP_DIR = STORAGE_DIR / "tmp"

    ALLOWED_EXTENSIONS = {".mp3", ".wav", ".flac", ".ogg", ".m4a"}
    MAX_FILE_SIZE_MB = 15

    TARGET_SAMPLE_RATE = 22050
    TARGET_CHANNELS = 1

    POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
    POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5433")
    POSTGRES_DB = os.getenv("POSTGRES_DB", "soundconnect")
    POSTGRES_USER = os.getenv("POSTGRES_USER", "soundconnect_user")
    POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "soundconnect_pass")

    @classmethod
    def postgres_conninfo(cls) -> str:
        return (
            f"host={cls.POSTGRES_HOST} "
            f"port={cls.POSTGRES_PORT} "
            f"dbname={cls.POSTGRES_DB} "
            f"user={cls.POSTGRES_USER} "
            f"password={cls.POSTGRES_PASSWORD}"
        )

    @classmethod
    def ensure_directories(cls) -> None:
        cls.STORAGE_DIR.mkdir(exist_ok=True)
        cls.RAW_DIR.mkdir(exist_ok=True)
        cls.NORMALIZED_DIR.mkdir(exist_ok=True)
        cls.METADATA_DIR.mkdir(exist_ok=True)
        cls.TMP_DIR.mkdir(exist_ok=True)