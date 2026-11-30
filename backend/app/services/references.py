from uuid import UUID

from fastapi import HTTPException

from app.services.catalog_schemas import effective_schema
from app.storage import database


def reference_rules(schema):
    for key, field in schema.get("properties", {}).items():
        if not isinstance(field, dict):
            continue
        if "x-reference" in field:
            yield key, field, field["x-reference"], False
        elif field.get("type") == "array":
            items = field.get("items")
            if isinstance(items, dict) and "x-reference" in items:
                yield key, items, items["x-reference"], True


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
    rules = list(reference_rules(schema))
    reference_keys = {key for key, _, _, _ in rules}
    for key, field, rule, many in rules:
        target = target_catalog(rule)
        field_type = field.get("type")
        nullable_item = many and isinstance(field_type, list) and set(field_type) == {"string", "null"}
        if (field_type != "string" and not nullable_item) or target is None or database.get_object_type(target) is None:
            raise HTTPException(422, {"path": [key], "message": "Укажите UUID существующего каталога и строковый тип ссылки. Элементы массива также могут допускать null."})
        if "exclusive" in rule and not isinstance(rule["exclusive"], bool):
            raise HTTPException(422, {"path": [key], "message": "exclusive должен быть логическим значением."})
        for setting in ("reverse_title", "reverse_empty"):
            if setting in rule and (not isinstance(rule[setting], str) or not rule[setting].strip()):
                raise HTTPException(422, {"path": [key], "message": f"{setting} должен быть непустой строкой."})
        fallback = rule.get("fallback", {})
        if many and fallback:
            raise HTTPException(422, {"path": [key], "message": "fallback доступен для одиночной ссылки."})
        if not isinstance(fallback, dict) or any(
            local in fallback_fields
            or local not in schema["properties"]
            or not isinstance(schema["properties"][local], dict)
            or local in reference_keys
            or not isinstance(remote, str)
            for local, remote in fallback.items()
        ):
            raise HTTPException(422, {"path": [key], "message": "fallback должен однозначно связывать обычные поля записи с полями модели."})
        fallback_fields.update(fallback)


def reference_values(data, key, many):
    value = data.get(key)
    if many:
        return enumerate(value) if isinstance(value, list) else ()
    return ((None, value),) if key in data else ()


def incoming_references(target_catalogs, schema_overrides=None):
    overrides = schema_overrides or {}
    for catalog in database.list_object_types():
        schema = overrides[catalog.id] if catalog.id in overrides else effective_schema(catalog)
        for key, _, rule, many in reference_rules(schema):
            if target_catalog(rule) in target_catalogs:
                yield catalog.id, key, rule, many


def matching_records(catalog_id, key, many, targets):
    for record in database.list_records(catalog_id):
        if any(isinstance(value, str) and value in targets for _, value in reference_values(record.data, key, many)):
            yield record


def check_references(data, schema, status_code, record_id, schema_overrides=None):
    exclusive = {}
    for key, _, rule, many in reference_rules(schema):
        catalog_id = target_catalog(rule)
        if catalog_id is None:
            continue
        for index, value in reference_values(data, key, many):
            if many and value is None:
                continue
            path = [key, index] if many else [key]
            target_id = reference_uuid(value)
            target = database.get_record(target_id) if target_id is not None else None
            if target is None or target.object_type_id != catalog_id or target.id == record_id:
                raise HTTPException(status_code, {"path": path, "message": "Выберите другую существующую запись из указанного каталога."})
            if rule.get("exclusive") is True:
                if value in exclusive:
                    raise HTTPException(409, {"path": path, "message": "Запись уже выбрана в другой позиции."})
                exclusive[value] = (catalog_id, path)

    if not exclusive:
        return
    target_catalogs = {catalog_id for catalog_id, _ in exclusive.values()}
    for catalog_id, key, rule, many in incoming_references(target_catalogs, schema_overrides):
        if rule.get("exclusive") is not True:
            continue
        for source in matching_records(catalog_id, key, many, exclusive):
            if source.id != record_id:
                for _, value in reference_values(source.data, key, many):
                    if isinstance(value, str) and value in exclusive:
                        raise HTTPException(409, {
                            "path": exclusive[value][1],
                            "message": f"Запись уже используется в «{source.name}».",
                        })


def check_target_change(record):
    targets = {str(record.id)}
    for catalog_id, key, _, many in incoming_references({record.object_type_id}):
        if any(source.id != record.id for source in matching_records(catalog_id, key, many, targets)):
            raise HTTPException(409, "Сначала измените или удалите ссылки на эту запись.")


def reverse_references(record):
    links = {}
    targets = {str(record.id)}
    for catalog_id, key, rule, many in incoming_references({record.object_type_id}):
        title = rule.get("reverse_title")
        if not isinstance(title, str) or not title.strip():
            continue
        empty, sources = links.setdefault(title, (rule.get("reverse_empty", "Нет связанных записей"), {}))
        for source in matching_records(catalog_id, key, many, targets):
            sources[source.id] = source.name
    return links


def check_catalog_removal(catalog_id):
    for catalog in database.list_object_types():
        if catalog.id != catalog_id and any(
            target_catalog(rule) == catalog_id for _, _, rule, _ in reference_rules(catalog.instance_schema)
        ):
            raise HTTPException(409, "На этот каталог ссылается схема другого каталога.")
