from __future__ import annotations

from typing import Optional

from fastapi import Depends, Header, HTTPException, status
import psycopg

from app.db.session import get_db
from app.security.jwt import JwtModule
from app.security.password import PasswordHashingModule
from app.security.current_user import CurrentUser, get_current_user
from app.repositories.user_repo import UserRepository
from app.repositories.role_repo import RoleRepository
from app.repositories.token_repo import TokenRepository
from app.repositories.audit_repo import AuditRepository
from app.usecases.auth_uc import AuthUseCases
from app.usecases.user_uc import UserManagementUseCases


def get_jwt_module() -> JwtModule:
    return JwtModule()


def get_pwd_module() -> PasswordHashingModule:
    return PasswordHashingModule()


def get_user_repo() -> UserRepository:
    return UserRepository()


def get_role_repo() -> RoleRepository:
    return RoleRepository()


def get_token_repo() -> TokenRepository:
    return TokenRepository()


def get_audit_repo() -> AuditRepository:
    return AuditRepository()


def get_auth_uc(
    user_repo: UserRepository = Depends(get_user_repo),
    role_repo: RoleRepository = Depends(get_role_repo),
    token_repo: TokenRepository = Depends(get_token_repo),
    audit_repo: AuditRepository = Depends(get_audit_repo),
    jwtm: JwtModule = Depends(get_jwt_module),
    pwd: PasswordHashingModule = Depends(get_pwd_module),
) -> AuthUseCases:
    return AuthUseCases(
        user_repo=user_repo,
        role_repo=role_repo,
        token_repo=token_repo,
        audit_repo=audit_repo,
        jwtm=jwtm,
        pwd=pwd,
    )


def get_user_uc(
    user_repo: UserRepository = Depends(get_user_repo),
    role_repo: RoleRepository = Depends(get_role_repo),
    pwd: PasswordHashingModule = Depends(get_pwd_module),
) -> UserManagementUseCases:
    return UserManagementUseCases(user_repo=user_repo, role_repo=role_repo, pwd=pwd)


async def current_user_dep(
    db: psycopg.Connection = Depends(get_db),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    jwtm: JwtModule = Depends(get_jwt_module),
    user_repo: UserRepository = Depends(get_user_repo),
) -> CurrentUser:
    return await get_current_user(db=db, authorization=authorization, jwtm=jwtm, user_repo=user_repo)


def require_admin():
    async def _guard(cu: CurrentUser = Depends(current_user_dep)) -> CurrentUser:
        if "admin" not in cu.roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
        return cu
    return _guard
