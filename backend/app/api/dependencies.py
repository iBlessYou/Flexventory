from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyCookie

from app.models.users import User
from app.schemas.users import UserRole
from app.services import users

session_cookie = APIKeyCookie(name=users.COOKIE_NAME, auto_error=False)


async def optional_user(token: Annotated[str | None, Depends(session_cookie)]) -> User | None:
    return users.session_user(token)


async def require_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise HTTPException(401, "Войдите в приложение.")
    return user


CurrentUser = Annotated[User, Depends(require_user)]


async def require_admin(user: CurrentUser) -> User:
    if user.role != UserRole.admin:
        raise HTTPException(403, "Требуются права администратора.")
    return user


async def require_editor(user: CurrentUser):
    if user.role == UserRole.viewer:
        raise HTTPException(403, "Требуются права редактора.")


async def inventory_access(request: Request, user: CurrentUser):
    if request.method not in {"GET", "HEAD"}:
        await require_editor(user)
