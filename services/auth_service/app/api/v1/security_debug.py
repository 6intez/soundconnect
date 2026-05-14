from fastapi import APIRouter, status

from app.security.password import PasswordHashingModule
from app.security.jwt import JwtModule

router = APIRouter(prefix="/api/debug/security", tags=["debug-security"])


@router.post("/hash", status_code=status.HTTP_200_OK)
async def hash_password(payload: dict):
    """
    Вход: {"password": "..."}
    Выход: {"password_hash": "..."}
    """
    password = payload.get("password") or ""
    pwd = PasswordHashingModule()
    return {"password_hash": pwd.hash_password(password)}


@router.post("/verify", status_code=status.HTTP_200_OK)
async def verify_password(payload: dict):
    """
    Вход: {"password":"...", "password_hash":"..."}
    Выход: {"ok": true/false}
    """
    password = payload.get("password") or ""
    password_hash = payload.get("password_hash") or ""
    pwd = PasswordHashingModule()
    return {"ok": pwd.verify_password(password, password_hash)}


@router.post("/issue", status_code=status.HTTP_200_OK)
async def issue_tokens(payload: dict):
    """
    Вход: {"user_id": 1, "roles": ["admin"]}
    Выход: {"access_token": "...", "refresh_token": "...", "expires_in": 900, "refresh_hash": "..."}
    """
    user_id = int(payload.get("user_id") or 0)
    roles = payload.get("roles") or []
    jwtm = JwtModule()

    access, expires_in = jwtm.issue_access_token(user_id=user_id, roles=list(roles))
    refresh, _exp = jwtm.issue_refresh_token(user_id=user_id)
    return {
        "access_token": access,
        "refresh_token": refresh,
        "expires_in": expires_in,
        "refresh_hash": jwtm.hash_refresh_token(refresh),
    }


@router.post("/verify-access", status_code=status.HTTP_200_OK)
async def verify_access(payload: dict):
    """
    Вход: {"token":"..."}
    Выход: payload JWT (dict)
    """
    token = payload.get("token") or ""
    jwtm = JwtModule()
    return jwtm.verify_access_token(token)


@router.post("/verify-refresh", status_code=status.HTTP_200_OK)
async def verify_refresh(payload: dict):
    """
    Вход: {"token":"..."}
    Выход: payload JWT (dict)
    """
    token = payload.get("token") or ""
    jwtm = JwtModule()
    return jwtm.verify_refresh_token(token)
