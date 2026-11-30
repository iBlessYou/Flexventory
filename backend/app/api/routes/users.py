from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.api.dependencies import CurrentUser, require_admin
from app.models.users import User
from app.schemas.users import OwnPasswordUpdate, UserCreate, UserPasswordUpdate, UserResponse, UserRoleUpdate, UserSignIn, UserStatusUpdate
from app.services import users
from app.storage import database

router = APIRouter(prefix="/users", tags=["Users"])
Admin = Annotated[User, Depends(require_admin)]


@router.post("/signup", response_model=UserResponse, status_code=201)
async def signup(data: UserCreate, admin: Admin):
    return users.signup(data)


@router.post("/signin", response_model=UserResponse)
async def signin(data: UserSignIn, request: Request, response: Response):
    user = users.signin(data)
    users.end_session(request.cookies.get(users.COOKIE_NAME))
    response.set_cookie(
        users.COOKIE_NAME, users.start_session(user),
        max_age=int(users.SESSION_TTL.total_seconds()), httponly=True,
        secure=request.url.scheme == "https", samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"
    return user


@router.post("/logout", status_code=204)
async def logout(request: Request):
    users.end_session(request.cookies.get(users.COOKIE_NAME))
    response = Response(status_code=204)
    response.delete_cookie(users.COOKIE_NAME)
    return response


@router.get("/me", response_model=UserResponse)
async def me(user: CurrentUser):
    return user


@router.patch("/me/password", status_code=204)
async def change_own_password(data: OwnPasswordUpdate, user: CurrentUser):
    if not users.verify_password(user, data.current_password):
        raise HTTPException(400, "Текущий пароль указан неверно.")
    users.change_password(user, data.password)
    response = Response(status_code=204)
    response.delete_cookie(users.COOKIE_NAME)
    return response


@router.get("", response_model=list[UserResponse])
async def list_users(admin: Admin):
    return database.list_users()


@router.patch("/{user_id}/role", response_model=UserResponse)
async def update_role(user_id: UUID, data: UserRoleUpdate, admin: Admin):
    return users.update_role(user_id, data.role, admin)


@router.patch("/{user_id}/status", response_model=UserResponse)
async def update_status(user_id: UUID, data: UserStatusUpdate, admin: Admin):
    return users.update_status(user_id, data.is_active, admin)


@router.patch("/{user_id}/password", status_code=204)
async def reset_password(user_id: UUID, data: UserPasswordUpdate, admin: Admin):
    if user_id == admin.id:
        raise HTTPException(409, "Используйте страницу личных настроек для смены своего пароля.")
    users.change_password(users.get_user(user_id), data.password)
    return Response(status_code=204)
