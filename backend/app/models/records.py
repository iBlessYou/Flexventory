from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Record(Base):
    __tablename__ = "records"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    object_type_id: Mapped[UUID] = mapped_column(ForeignKey("object_types.id", ondelete="RESTRICT"), index=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
