from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
import psycopg

from app.schemas.auth import SignupRequest, LoginRequest, RefreshRequest
from app.schemas.tokens import TokenPair
from app.repositories.user_repo import UserRepository
from app.repositories.role_repo import RoleRepository
from app.repositories.token_repo import TokenRepository
from app.repositories.audit_repo import AuditRepository
from app.security.jwt import JwtModule
from app.security.password import PasswordHashingModule


class AuthUseCases:
    def __init__(
        self,
        user_repo: UserRepository,
        role_repo: RoleRepository,
        token_repo: TokenRepository,
        audit_repo: AuditRepository,
        jwtm: JwtModule,
        pwd: PasswordHashingModule,
    ):
        self.user_repo = user_repo
        self.role_repo = role_repo
        self.token_repo = token_repo
        self.audit_repo = audit_repo
        self.jwtm = jwtm
        self.pwd = pwd

    async def signup(self, db: psycopg.Connection, req: SignupRequest) -> TokenPair:
        existing = await self.user_repo.get_by_email(db, req.email)
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already exists")

        password_hash = self.pwd.hash_password(req.password)
        user = await self.user_repo.create(db, email=req.email, password_hash=password_hash)

        roles = await self.role_repo.list_role_names_for_user(db, user.id)
        access, expires_in = self.jwtm.issue_access_token(user.id, roles=roles)

        refresh, refresh_exp = self.jwtm.issue_refresh_token(user.id)
        await self.token_repo.store_refresh(db, user.id, self.jwtm.hash_refresh_token(refresh), refresh_exp)

        db.commit()
        return TokenPair(access_token=access, refresh_token=refresh, expires_in=expires_in)

    async def login(
        self,
        db: psycopg.Connection,
        req: LoginRequest,
        ip: Optional[str],
        ua: Optional[str],
    ) -> TokenPair:
        user = await self.user_repo.get_by_email(db, req.email)

        if not user or not user.is_active:
            await self.audit_repo.write_login(db, success=False, user_id=None, email=req.email, ip=ip, ua=ua)
            db.commit()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

        if not self.pwd.verify_password(req.password, user.password_hash):
            await self.audit_repo.write_login(db, success=False, user_id=user.id, email=req.email, ip=ip, ua=ua)
            db.commit()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

        roles = await self.role_repo.list_role_names_for_user(db, user.id)
        access, expires_in = self.jwtm.issue_access_token(user.id, roles=roles)

        refresh, refresh_exp = self.jwtm.issue_refresh_token(user.id)
        await self.token_repo.store_refresh(db, user.id, self.jwtm.hash_refresh_token(refresh), refresh_exp)

        await self.audit_repo.write_login(db, success=True, user_id=user.id, email=req.email, ip=ip, ua=ua)
        db.commit()

        return TokenPair(access_token=access, refresh_token=refresh, expires_in=expires_in)

    async def refresh(self, db: psycopg.Connection, req: RefreshRequest) -> TokenPair:
        try:
            payload = self.jwtm.verify_refresh_token(req.refresh_token)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

        user_id = int(payload["sub"])
        token_hash = self.jwtm.hash_refresh_token(req.refresh_token)

        stored = await self.token_repo.get_refresh(db, token_hash)
        if not stored:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token not found")

        now = datetime.now(timezone.utc)
        expires_at = stored.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if stored.revoked_at is not None or expires_at <= now:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired or revoked")

        user = await self.user_repo.get_by_id(db, user_id)
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found")

        await self.token_repo.revoke(db, token_hash)

        roles = await self.role_repo.list_role_names_for_user(db, user_id)
        access, expires_in = self.jwtm.issue_access_token(user_id, roles=roles)

        new_refresh, new_refresh_exp = self.jwtm.issue_refresh_token(user_id)
        await self.token_repo.store_refresh(db, user_id, self.jwtm.hash_refresh_token(new_refresh), new_refresh_exp)

        db.commit()
        return TokenPair(access_token=access, refresh_token=new_refresh, expires_in=expires_in)

    async def logout(self, db: psycopg.Connection, user_id: int, refresh_token: str) -> None:
        token_hash = self.jwtm.hash_refresh_token(refresh_token)
        stored = await self.token_repo.get_refresh(db, token_hash)

        if stored and stored.user_id == user_id:
            await self.token_repo.revoke(db, token_hash)

        db.commit()
