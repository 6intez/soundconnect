from fastapi import APIRouter, Depends
import psycopg

from app.db.session import get_db
from app.repositories.user_repo import UserRepository
from app.security.jwt import JwtModule
from app.security.password import PasswordHashingModule

router = APIRouter(prefix="/api/debug/users", tags=["debug-users"])


@router.post("/seed")
async def seed_user(payload: dict, db: psycopg.Connection = Depends(get_db)):
    email = payload.get("email") or "u1@test.com"
    password = payload.get("password") or "Password123"

    repo = UserRepository()
    user = await repo.get_by_email(db, email)

    if not user:
        pwd = PasswordHashingModule()
        user = await repo.create(db, email=email, password_hash=pwd.hash_password(password))

    db.commit()

    jwtm = JwtModule()
    access, expires_in = jwtm.issue_access_token(user.id, roles=[])
    return {"user_id": user.id, "access_token": access, "expires_in": expires_in}
