from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

import psycopg
from psycopg.rows import dict_row

from app.models import RefreshToken


class TokenRepository:
    async def store_refresh(
        self,
        db: psycopg.Connection,
        user_id: int,
        token_hash: str,
        expires_at: datetime,
    ) -> RefreshToken:
        with db.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                INSERT INTO refresh_tokens (user_id, token_hash, expires_at)
                VALUES (%s, %s, %s)
                RETURNING id, user_id, token_hash, expires_at, revoked_at, created_at;
                """,
                (user_id, token_hash, expires_at),
            )
            row = cur.fetchone()
        return RefreshToken(**row)

    async def get_refresh(self, db: psycopg.Connection, token_hash: str) -> Optional[RefreshToken]:
        with db.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, user_id, token_hash, expires_at, revoked_at, created_at
                FROM refresh_tokens
                WHERE token_hash = %s;
                """,
                (token_hash,),
            )
            row = cur.fetchone()
        return RefreshToken(**row) if row else None

    async def revoke(self, db: psycopg.Connection, token_hash: str) -> None:
        now = datetime.now(timezone.utc)
        with db.cursor() as cur:
            cur.execute(
                """
                UPDATE refresh_tokens
                SET revoked_at = %s
                WHERE token_hash = %s
                  AND revoked_at IS NULL;
                """,
                (now, token_hash),
            )
