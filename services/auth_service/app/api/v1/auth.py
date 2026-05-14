from fastapi import APIRouter, Depends, Request, status
import psycopg

from app.db.session import get_db
from app.api.v1.deps import get_auth_uc, current_user_dep
from app.schemas.auth import SignupRequest, LoginRequest, RefreshRequest, LogoutRequest
from app.schemas.tokens import TokenPair
from app.usecases.auth_uc import AuthUseCases
from app.security.current_user import CurrentUser

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=TokenPair, status_code=status.HTTP_201_CREATED)
async def signup(
    req: SignupRequest,
    db: psycopg.Connection = Depends(get_db),
    uc: AuthUseCases = Depends(get_auth_uc),
):
    return await uc.signup(db, req)


@router.post("/login", response_model=TokenPair)
async def login(
    req: LoginRequest,
    request: Request,
    db: psycopg.Connection = Depends(get_db),
    uc: AuthUseCases = Depends(get_auth_uc),
):
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    return await uc.login(db, req, ip=ip, ua=ua)


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    req: RefreshRequest,
    db: psycopg.Connection = Depends(get_db),
    uc: AuthUseCases = Depends(get_auth_uc),
):
    return await uc.refresh(db, req)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    req: LogoutRequest,
    db: psycopg.Connection = Depends(get_db),
    uc: AuthUseCases = Depends(get_auth_uc),
    cu: CurrentUser = Depends(current_user_dep),
):
    await uc.logout(db, cu.user_id, req.refresh_token)
    return None
