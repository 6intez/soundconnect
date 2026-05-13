from pathlib import Path
import os

import psycopg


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


def build_conninfo() -> str:
    load_env_file()

    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5433")
    dbname = os.getenv("POSTGRES_DB", "soundconnect")
    user = os.getenv("POSTGRES_USER", "soundconnect_user")
    password = os.getenv("POSTGRES_PASSWORD", "soundconnect_pass")

    return (
        f"host={host} "
        f"port={port} "
        f"dbname={dbname} "
        f"user={user} "
        f"password={password}"
    )


def ping_db() -> bool:
    try:
        with psycopg.connect(build_conninfo()) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
                row = cur.fetchone()
                return row is not None and row[0] == 1
    except Exception:
        return False