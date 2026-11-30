from asyncio import to_thread

from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.db.session import current_session, engine, lock_writes


async def database_session(request, call_next):
    with Session(engine, expire_on_commit=False, autoflush=False) as session:
        token = current_session.set(session)
        try:
            if request.method in {"POST", "PATCH", "PUT", "DELETE"}:
                origin = request.headers.get("origin")
                same_origin = f"{request.url.scheme}://{request.url.netloc}"
                if (origin is not None and origin != same_origin) or request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
                    return JSONResponse(status_code=403, content={"detail": "Запрос с другого сайта отклонён."})
                await to_thread(lock_writes, session)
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
