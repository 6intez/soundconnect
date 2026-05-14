from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from fastapi import HTTPException, status
import psycopg

from app.security.jwt import JwtModule
from app.repositories.user_repo import UserRepository


@dataclass(frozen=True)
class CurrentUser:
    user_id: int
    roles: list[str]


async def get_current_user(
    db: psycopg.Connection,
    authorization: Optional[str],
    jwtm: JwtModule,
    user_repo: UserRepository,
) -> CurrentUser:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")

    token = authorization.removeprefix("Bearer ").strip()

    try:
        payload = jwtm.verify_access_token(token)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid access token")

    try:
        user_id = int(payload.get("sub"))
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")

    user = await user_repo.get_by_id(db, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found")

    roles = list(payload.get("roles", []))
    return CurrentUser(user_id=user_id, roles=roles)
