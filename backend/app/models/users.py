from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, Enum, ForeignKey, String, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.schemas.users import UserRole


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50))
    password_hash: Mapped[bytes]
    salt: Mapped[bytes]
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, native_enum=False, create_constraint=True), default=UserRole.viewer)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    username_key: Mapped[str] = mapped_column(String(150), unique=True, init=False)



class UserSession(Base):
    __tablename__ = "user_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
