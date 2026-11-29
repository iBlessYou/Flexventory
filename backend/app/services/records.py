from uuid import UUID, uuid4

from fastapi import HTTPException

from app.models.records import Record
from app.schemas.records import RecordCreate, RecordUpdate
from app.services.catalog_schemas import effective_schema
from app.services.object_types import get_object_type
from app.services.references import check_target_change
from app.services.validation import validate_record_data
from app.storage import database


def get_record(record_id: UUID) -> Record:
    record = database.get_record(record_id)
    if record is None:
        raise HTTPException(404, "Record not found")
    return record


def list_records(object_type_id: UUID | None = None) -> list[Record]:
    if object_type_id is not None:
        get_object_type(object_type_id)
    return database.list_records(object_type_id)


def create_record(data: RecordCreate) -> Record:
    object_type = get_object_type(data.object_type_id)
    validate_record_data(data.data, effective_schema(object_type))
    return database.save_record(Record(uuid4(), data.name, data.object_type_id, data.data))


def update_record(record_id: UUID, data: RecordUpdate) -> Record:
    record = get_record(record_id)
    changes = data.model_dump(exclude_unset=True)
    object_type = get_object_type(changes.get("object_type_id", record.object_type_id))
    validate_record_data(changes.get("data", record.data), effective_schema(object_type), record_id=record.id)
    if object_type.id != record.object_type_id:
        check_target_change(record)
    for field, value in changes.items():
        setattr(record, field, value)
    return database.save_record(record)


def delete_record(record_id: UUID):
    check_target_change(get_record(record_id))
    database.delete_record(record_id)
