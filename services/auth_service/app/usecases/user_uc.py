from fastapi import HTTPException, status
import psycopg

from app.schemas.users import UserResponse, UserUpdateRequest
from app.schemas.roles import RoleCreateRequest, RoleResponse
from app.repositories.user_repo import UserRepository
from app.repositories.role_repo import RoleRepository
from app.security.password import PasswordHashingModule


class UserManagementUseCases:
    def __init__(self, user_repo: UserRepository, role_repo: RoleRepository, pwd: PasswordHashingModule):
        self.user_repo = user_repo
        self.role_repo = role_repo
        self.pwd = pwd

    async def get_me(self, db: psycopg.Connection, user_id: int) -> UserResponse:
        user = await self.user_repo.get_by_id(db, user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        roles = await self.role_repo.list_role_names_for_user(db, user_id)
        return UserResponse(id=user.id, email=user.email, is_active=user.is_active, roles=roles)

    async def update_me(self, db: psycopg.Connection, user_id: int, req: UserUpdateRequest) -> UserResponse:
        user = await self.user_repo.get_by_id(db, user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        if req.email and req.email != user.email:
            existing = await self.user_repo.get_by_email(db, req.email)
            if existing:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already exists")
            user.email = req.email

        if req.password:
            user.password_hash = self.pwd.hash_password(req.password)

        await self.user_repo.update(db, user)
        db.commit()
        return await self.get_me(db, user_id)

    async def set_active(self, db: psycopg.Connection, user_id: int, is_active: bool) -> None:
        await self.user_repo.set_active(db, user_id, is_active)
        db.commit()

    async def create_role(self, db: psycopg.Connection, req: RoleCreateRequest) -> RoleResponse:
        existing = await self.role_repo.get_by_name(db, req.name)
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Role already exists")

        role = await self.role_repo.create(db, req.name)
        db.commit()
        return RoleResponse(id=role.id, name=role.name)

    async def assign_role(self, db: psycopg.Connection, user_id: int, role_name: str) -> None:
        user = await self.user_repo.get_by_id(db, user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        role = await self.role_repo.get_by_name(db, role_name)
        if not role:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")

        await self.role_repo.assign(db, user_id, role.id)
        db.commit()

    async def revoke_role(self, db: psycopg.Connection, user_id: int, role_name: str) -> None:
        role = await self.role_repo.get_by_name(db, role_name)
        if not role:
            return
        await self.role_repo.revoke(db, user_id, role.id)
        db.commit()
