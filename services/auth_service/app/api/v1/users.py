from fastapi import APIRouter, Depends, status
import psycopg

from app.db.session import get_db
from app.api.v1.deps import current_user_dep, require_admin, get_user_uc
from app.repositories.user_repo import UserRepository
from app.security.current_user import CurrentUser
from app.schemas.users import UserResponse, UserUpdateRequest
from app.schemas.roles import RoleCreateRequest, RoleResponse
from app.usecases.user_uc import UserManagementUseCases

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me", response_model=UserResponse)
async def me(
    db: psycopg.Connection = Depends(get_db),
    cu: CurrentUser = Depends(current_user_dep),
    uc: UserManagementUseCases = Depends(get_user_uc),
):
    return await uc.get_me(db, cu.user_id)


@router.patch("/me", response_model=UserResponse)
async def update_me(
    req: UserUpdateRequest,
    db: psycopg.Connection = Depends(get_db),
    cu: CurrentUser = Depends(current_user_dep),
    uc: UserManagementUseCases = Depends(get_user_uc),
):
    return await uc.update_me(db, cu.user_id, req)


@router.get("", dependencies=[Depends(require_admin())])
async def list_users(db: psycopg.Connection = Depends(get_db)):
    users = await UserRepository().list_all(db)
    return [{"id": u.id, "email": u.email, "is_active": u.is_active, "created_at": u.created_at.isoformat()} for u in users]


@router.put("/{user_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_admin())])
async def set_active(
    user_id: int,
    req: UserUpdateRequest,
    db: psycopg.Connection = Depends(get_db),
    uc: UserManagementUseCases = Depends(get_user_uc),
):
    if req.is_active is None:
        return None
    await uc.set_active(db, user_id, req.is_active)
    return None


@router.post("/roles", response_model=RoleResponse, dependencies=[Depends(require_admin())])
async def create_role(
    req: RoleCreateRequest,
    db: psycopg.Connection = Depends(get_db),
    uc: UserManagementUseCases = Depends(get_user_uc),
):
    return await uc.create_role(db, req)


@router.post("/roles/{user_id}/assign/{role_name}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_admin())])
async def assign_role(
    user_id: int,
    role_name: str,
    db: psycopg.Connection = Depends(get_db),
    uc: UserManagementUseCases = Depends(get_user_uc),
):
    await uc.assign_role(db, user_id, role_name)
    return None


@router.post("/roles/{user_id}/revoke/{role_name}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_admin())])
async def revoke_role(
    user_id: int,
    role_name: str,
    db: psycopg.Connection = Depends(get_db),
    uc: UserManagementUseCases = Depends(get_user_uc),
):
    await uc.revoke_role(db, user_id, role_name)
    return None
