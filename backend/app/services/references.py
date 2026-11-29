from uuid import UUID

from fastapi import HTTPException

from app.services.catalog_schemas import effective_schema
from app.storage import database


def reference_rules(schema):
    for key, field in schema.get("properties", {}).items():
        if isinstance(field, dict) and "x-reference" in field:
            yield key, field, field["x-reference"]


def reference_uuid(value):
    try:
        parsed = UUID(value)
    except (TypeError, ValueError, AttributeError):
        return None
    return parsed if str(parsed) == value else None


def target_catalog(rule):
    return reference_uuid(rule.get("object_type_id")) if isinstance(rule, dict) else None


def check_reference_schema(schema):
    fallback_fields = set()
    for key, field, rule in reference_rules(schema):
        target = target_catalog(rule)
        if field.get("type") != "string" or target is None or database.get_object_type(target) is None:
            raise HTTPException(422, {"path": [key], "message": "Для ссылки укажите type: string и UUID существующего каталога в x-reference.object_type_id."})
        fallback = rule.get("fallback", {})
        if not isinstance(fallback, dict) or any(
            local in fallback_fields
            or local not in schema["properties"]
            or not isinstance(schema["properties"][local], dict)
            or "x-reference" in schema["properties"][local]
            or not isinstance(remote, str)
            for local, remote in fallback.items()
        ):
            raise HTTPException(422, {"path": [key], "message": "fallback должен однозначно связывать обычные поля записи с полями модели."})
        fallback_fields.update(fallback)


def check_references(data, schema, status_code, record_id):
    for key, _, rule in reference_rules(schema):
        catalog_id = target_catalog(rule)
        if key not in data or catalog_id is None:
            continue
        target_id = reference_uuid(data[key])
        target = database.get_record(target_id) if target_id is not None else None
        if target is None or target.object_type_id != catalog_id or target.id == record_id:
            raise HTTPException(status_code, {"path": [key], "message": "Выберите другую существующую запись из указанного каталога."})


def check_target_change(record):
    for catalog in database.list_object_types():
        fields = [
            key for key, _, rule in reference_rules(effective_schema(catalog))
            if target_catalog(rule) == record.object_type_id
        ]
        if fields and any(
            source.id != record.id and any(source.data.get(key) == str(record.id) for key in fields)
            for source in database.list_records(catalog.id)
        ):
            raise HTTPException(409, "Сначала измените или удалите ссылки на эту запись.")


def check_catalog_removal(catalog_id):
    for catalog in database.list_object_types():
        if catalog.id != catalog_id and any(
            target_catalog(rule) == catalog_id for _, _, rule in reference_rules(catalog.instance_schema)
        ):
            raise HTTPException(409, "На этот каталог ссылается схема другого каталога.")
