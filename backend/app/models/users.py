from uuid import UUID

from sqlalchemy import Enum, String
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
    username_key: Mapped[str] = mapped_column(String(150), unique=True, init=False)
