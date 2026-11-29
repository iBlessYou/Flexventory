from contextvars import ContextVar

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args={"connect_timeout": 5})
current_session: ContextVar[Session] = ContextVar("current_session")
