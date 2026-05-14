from __future__ import annotations

from typing import Optional

import psycopg
from psycopg.rows import dict_row

from app.models import User


class UserRepository:
    async def get_by_id(self, db: psycopg.Connection, user_id: int) -> Optional[User]:
        with db.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, email, password_hash, is_active, created_at
                FROM users
                WHERE id = %s;
                """,
                (user_id,),
            )
            row = cur.fetchone()
        return User(**row) if row else None

    async def get_by_email(self, db: psycopg.Connection, email: str) -> Optional[User]:
        with db.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, email, password_hash, is_active, created_at
                FROM users
                WHERE email = %s;
                """,
                (email,),
            )
            row = cur.fetchone()
        return User(**row) if row else None

    async def create(self, db: psycopg.Connection, email: str, password_hash: str) -> User:
        with db.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                INSERT INTO users (email, password_hash, is_active)
                VALUES (%s, %s, TRUE)
                RETURNING id, email, password_hash, is_active, created_at;
                """,
                (email, password_hash),
            )
            row = cur.fetchone()
        return User(**row)

    async def update(self, db: psycopg.Connection, user: User) -> User:
        with db.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                UPDATE users
                SET email = %s,
                    password_hash = %s,
                    is_active = %s
                WHERE id = %s
                RETURNING id, email, password_hash, is_active, created_at;
                """,
                (user.email, user.password_hash, user.is_active, user.id),
            )
            row = cur.fetchone()
        return User(**row)

    async def set_active(self, db: psycopg.Connection, user_id: int, is_active: bool) -> None:
        with db.cursor() as cur:
            cur.execute(
                """
                UPDATE users
                SET is_active = %s
                WHERE id = %s;
                """,
                (is_active, user_id),
            )

    async def list_all(self, db: psycopg.Connection) -> list[User]:
        with db.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, email, password_hash, is_active, created_at
                FROM users
                ORDER BY id;
                """
            )
            rows = cur.fetchall()
        return [User(**row) for row in rows]
