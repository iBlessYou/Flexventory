from contextvars import ContextVar

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args={"connect_timeout": 5})
current_session: ContextVar[Session] = ContextVar("current_session")


def lock_writes(session: Session):
    session.execute(text("SELECT pg_advisory_xact_lock(73619402)"))
