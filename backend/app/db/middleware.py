from asyncio import to_thread

from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.db.session import current_session, engine


async def database_session(request, call_next):
    with Session(engine, expire_on_commit=False, autoflush=False) as session:
        token = current_session.set(session)
        try:
            if request.method in {"POST", "PATCH", "PUT", "DELETE"}:
                await to_thread(session.execute, text("SELECT pg_advisory_xact_lock(73619402)"))
            response = await call_next(request)
            if response.status_code < 400:
                session.commit()
            else:
                session.rollback()
            return response
        except IntegrityError:
            session.rollback()
            return JSONResponse(status_code=409, content={"detail": "Database constraint conflict"})
        except OperationalError:
            session.rollback()
            return JSONResponse(status_code=503, content={"detail": "Database is unavailable"})
        finally:
            current_session.reset(token)
