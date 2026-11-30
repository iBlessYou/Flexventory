from datetime import datetime, timedelta, timezone
from hashlib import scrypt, sha256
from hmac import compare_digest
from secrets import token_bytes, token_urlsafe
from uuid import UUID, uuid4

from fastapi import HTTPException

from app.models.users import User, UserSession
from app.schemas.users import UserCreate, UserRole, UserSignIn
from app.storage import database

COOKIE_NAME = "flexventory_session"
SESSION_TTL = timedelta(hours=12)


def hash_password(password: str, salt: bytes) -> bytes:
    return scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)


def signup(data: UserCreate) -> User:
    if database.find_user(data.username):
        raise HTTPException(409, "Имя пользователя уже занято.")
    salt = token_bytes(16)
    return database.save_user(User(uuid4(), data.username, hash_password(data.password, salt), salt, data.role))


def verify_password(user: User, password: str) -> bool:
    return len(password) <= 128 and compare_digest(hash_password(password, user.salt), user.password_hash)


def signin(data: UserSignIn) -> User:
    user = database.find_user(data.username)
    if user is None or not user.is_active or not verify_password(user, data.password):
        raise HTTPException(401, "Неверное имя пользователя или пароль.")
    return user


def get_user(user_id: UUID) -> User:
    user = database.get_user(user_id)
    if user is None:
        raise HTTPException(404, "Пользователь не найден.")
    return user


def session_key(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def start_session(user: User) -> str:
    token = token_urlsafe(32)
    now = datetime.now(timezone.utc)
    database.delete_expired_sessions(now)
    database.save_session(UserSession(session_key(token), user.id, now + SESSION_TTL))
    return token


def end_session(token: str | None):
    if token:
        database.delete_session(session_key(token))


def session_user(token: str | None) -> User | None:
    if not token:
        return None
    session = database.get_session(session_key(token))
    if session is None or session.expires_at <= datetime.now(timezone.utc):
        return None
    user = database.get_user(session.user_id)
    return user if user and user.is_active else None


def update_role(user_id: UUID, role: UserRole, admin: User) -> User:
    user = get_user(user_id)
    if user.id == admin.id and role != UserRole.admin:
        raise HTTPException(409, "Нельзя изменить собственную роль администратора.")
    user.role = role
    return database.save_user(user)


def update_status(user_id: UUID, is_active: bool, admin: User) -> User:
    user = get_user(user_id)
    if user.id == admin.id and not is_active:
        raise HTTPException(409, "Нельзя отключить собственную учётную запись.")
    user.is_active = is_active
    if not is_active:
        database.delete_user_sessions(user.id)
    return database.save_user(user)


def change_password(user: User, password: str):
    user.salt = token_bytes(16)
    user.password_hash = hash_password(password, user.salt)
    database.save_user(user)
    database.delete_user_sessions(user.id)
