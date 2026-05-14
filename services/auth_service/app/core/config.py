from pathlib import Path
import os
from urllib.parse import urlparse


def load_env_file() -> None:
    env_path = Path(__file__).resolve().parents[4] / ".env"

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
    DATABASE_URL = os.getenv("DATABASE_URL")

    POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
    POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5433")
    POSTGRES_DB = os.getenv("POSTGRES_DB", "soundconnect")
    POSTGRES_USER = os.getenv("POSTGRES_USER", "soundconnect_user")
    POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "soundconnect_pass")

    JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
    JWT_ALG = os.getenv("JWT_ALG", "HS256")
    ACCESS_TTL_MIN = int(os.getenv("ACCESS_TTL_MIN", "15"))
    REFRESH_TTL_DAYS = int(os.getenv("REFRESH_TTL_DAYS", "30"))

    def postgres_conninfo(self) -> str:
        if self.DATABASE_URL:
            url = urlparse(self.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://"))
            return (
                f"host={url.hostname or self.POSTGRES_HOST} "
                f"port={url.port or self.POSTGRES_PORT} "
                f"dbname={url.path.lstrip('/') or self.POSTGRES_DB} "
                f"user={url.username or self.POSTGRES_USER} "
                f"password={url.password or self.POSTGRES_PASSWORD}"
            )

        return (
            f"host={self.POSTGRES_HOST} "
            f"port={self.POSTGRES_PORT} "
            f"dbname={self.POSTGRES_DB} "
            f"user={self.POSTGRES_USER} "
            f"password={self.POSTGRES_PASSWORD}"
        )


settings = Settings()
