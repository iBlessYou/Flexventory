from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select

from app.db.session import current_session
from app.models.users import User, UserSession
from app.models.object_types import ObjectType
from app.models.records import Record


def find_user(username: str) -> User | None:
    return current_session.get().scalar(select(User).where(User.username_key == username.casefold()))


def list_users() -> list[User]:
    return list(current_session.get().scalars(select(User).order_by(User.username_key)))


def get_user(user_id: UUID) -> User | None:
    return current_session.get().get(User, user_id)


def save_user(user: User) -> User:
    user.username_key = user.username.casefold()
    current_session.get().add(user)
    current_session.get().flush()
    return user


def save_session(session: UserSession):
    current_session.get().add(session)


def get_session(token_hash: str) -> UserSession | None:
    return current_session.get().get(UserSession, token_hash)


def delete_session(token_hash: str):
    current_session.get().execute(delete(UserSession).where(UserSession.token_hash == token_hash))


def delete_user_sessions(user_id: UUID):
    current_session.get().execute(delete(UserSession).where(UserSession.user_id == user_id))


def delete_expired_sessions(now: datetime):
    current_session.get().execute(delete(UserSession).where(UserSession.expires_at <= now))


def list_object_types() -> list[ObjectType]:
    return list(current_session.get().scalars(select(ObjectType).order_by(ObjectType.name, ObjectType.id)))


def find_object_type(name: str) -> ObjectType | None:
    return current_session.get().scalar(select(ObjectType).where(ObjectType.name_key == name.casefold()))


def get_object_type(object_type_id: UUID) -> ObjectType | None:
    return current_session.get().get(ObjectType, object_type_id)


def save_object_type(object_type: ObjectType) -> ObjectType:
    object_type.name_key = object_type.name.casefold()
    current_session.get().add(object_type)
    current_session.get().flush()
    return object_type


def delete_object_type(object_type_id: UUID):
    session = current_session.get()
    session.delete(session.get(ObjectType, object_type_id))
    session.flush()


def list_records(object_type_id: UUID | None = None) -> list[Record]:
    query = select(Record).order_by(Record.name, Record.id)
    if object_type_id is not None:
        query = query.where(Record.object_type_id == object_type_id)
    return list(current_session.get().scalars(query))


def get_record(record_id: UUID) -> Record | None:
    return current_session.get().get(Record, record_id)


def save_record(record: Record) -> Record:
    current_session.get().add(record)
    current_session.get().flush()
    return record


def delete_record(record_id: UUID):
    session = current_session.get()
    session.delete(session.get(Record, record_id))
    session.flush()
