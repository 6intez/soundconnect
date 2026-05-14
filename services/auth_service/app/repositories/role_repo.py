from __future__ import annotations

from typing import Optional

import psycopg
from psycopg.rows import dict_row

from app.models import Role


class RoleRepository:
    async def get_by_name(self, db: psycopg.Connection, name: str) -> Optional[Role]:
        with db.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, name
                FROM roles
                WHERE name = %s;
                """,
                (name,),
            )
            row = cur.fetchone()
        return Role(**row) if row else None

    async def create(self, db: psycopg.Connection, name: str) -> Role:
        with db.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                INSERT INTO roles (name)
                VALUES (%s)
                RETURNING id, name;
                """,
                (name,),
            )
            row = cur.fetchone()
        return Role(**row)

    async def assign(self, db: psycopg.Connection, user_id: int, role_id: int) -> None:
        with db.cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_roles (user_id, role_id)
                VALUES (%s, %s)
                ON CONFLICT (user_id, role_id) DO NOTHING;
                """,
                (user_id, role_id),
            )

    async def revoke(self, db: psycopg.Connection, user_id: int, role_id: int) -> None:
        with db.cursor() as cur:
            cur.execute(
                """
                DELETE FROM user_roles
                WHERE user_id = %s
                  AND role_id = %s;
                """,
                (user_id, role_id),
            )

    async def list_role_names_for_user(self, db: psycopg.Connection, user_id: int) -> list[str]:
        with db.cursor() as cur:
            cur.execute(
                """
                SELECT r.name
                FROM roles r
                JOIN user_roles ur ON ur.role_id = r.id
                WHERE ur.user_id = %s
                ORDER BY r.name;
                """,
                (user_id,),
            )
            rows = cur.fetchall()
        return [row[0] for row in rows]
