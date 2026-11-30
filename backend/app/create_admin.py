from getpass import getpass

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import current_session, engine, lock_writes
from app.models.users import User
from app.schemas.users import UserCreate, UserRole
from app.services.users import signup


def main():
    username = input("Имя первого администратора: ")
    password = getpass("Пароль: ")
    if password != getpass("Повторите пароль: "):
        raise SystemExit("Пароли различаются.")
    try:
        data = UserCreate(username=username, password=password, role=UserRole.admin)
    except ValidationError:
        raise SystemExit("Имя должно содержать 3–50 символов, пароль — 8–128.") from None
    with Session(engine) as session, session.begin():
        context = current_session.set(session)
        try:
            lock_writes(session)
            if session.scalar(select(User.id).where(User.role == UserRole.admin, User.is_active).limit(1)):
                raise SystemExit("В базе уже есть активный администратор.")
            signup(data)
        except HTTPException as error:
            raise SystemExit(error.detail) from None
        finally:
            current_session.reset(context)
    print("Администратор создан.")


if __name__ == "__main__":
    main()
