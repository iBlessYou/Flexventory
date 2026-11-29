from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, String, false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ObjectType(Base):
    __tablename__ = "object_types"
    __table_args__ = (
        CheckConstraint("parent_id <> id", name="object_types_parent_check"),
        CheckConstraint("NOT inherit_parent_schema OR parent_id IS NOT NULL", name="object_types_inheritance_check"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    instance_schema: Mapped[dict[str, Any]] = mapped_column(JSONB)
    parent_id: Mapped[UUID | None] = mapped_column(ForeignKey("object_types.id", ondelete="RESTRICT"), default=None, index=True)
    inherit_parent_schema: Mapped[bool] = mapped_column(default=False, server_default=false())
    name_key: Mapped[str] = mapped_column(String(300), unique=True, init=False)
