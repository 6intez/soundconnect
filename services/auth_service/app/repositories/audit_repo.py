from __future__ import annotations

from typing import Optional

import psycopg


class AuditRepository:
    async def write_login(
        self,
        db: psycopg.Connection,
        success: bool,
        user_id: Optional[int] = None,
        email: Optional[str] = None,
        ip: Optional[str] = None,
        ua: Optional[str] = None,
    ) -> None:
        with db.cursor() as cur:
            cur.execute(
                """
                INSERT INTO login_audits (success, user_id, email, ip, user_agent)
                VALUES (%s, %s, %s, %s, %s);
                """,
                (success, user_id, email, ip, ua),
            )
