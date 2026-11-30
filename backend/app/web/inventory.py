from json import dumps

from app.services.catalog_schemas import effective_schema
from app.services.references import reference_rules, reference_uuid, reference_values, target_catalog
from app.storage import database


def field_title(catalog, key):
    field = effective_schema(catalog).get("properties", {}).get(key)
    return field.get("title", key) if isinstance(field, dict) else key


def linked_records(record, catalog, catalogs):
    for key, _, rule, many in reference_rules(effective_schema(catalog)):
        if many:
            continue
        target_type = target_catalog(rule)
        target_id = reference_uuid(record.data.get(key))
        if target_type not in catalogs or target_id is None:
            continue
        target = database.get_record(target_id)
        if target is not None and target.object_type_id == target_type:
            yield key, target, catalogs[target_type], rule.get("fallback", {})


def record_values(record, catalog, catalogs):
    own = {key: (value, None, None) for key, value in record.data.items()}
    linked = {}
    for key, _, rule, many in reference_rules(effective_schema(catalog)):
        if not many or key not in record.data:
            continue
        target_type = target_catalog(rule)
        links = []
        for _, value in reference_values(record.data, key, many):
            target_id = reference_uuid(value)
            target = database.get_record(target_id) if target_id is not None else None
            if target is not None and target.object_type_id == target_type:
                links.append((target.name, target.id))
            else:
                links.append(("Не установлено" if value is None else value, None))
        own[key] = (None, links, None)
    for key, target, target_type, fallback in linked_records(record, catalog, catalogs):
        own[key] = (target.name, target.id, None)
        linked[key] = (target, target_type)
        if isinstance(fallback, dict):
            for local, remote in fallback.items():
                if local not in own and isinstance(remote, str) and remote in target.data:
                    own[local] = (target.data[remote], None, target.name)
    return own, linked


def display_fields(record, catalog, catalogs, *, for_table=False):
    values, linked = record_values(record, catalog, catalogs)
    fields = {key: (field_title(catalog, key), cell) for key, cell in values.items()}
    declared = effective_schema(catalog).get("properties", {})
    for target, target_type in linked.values():
        target_values, _ = record_values(target, target_type, catalogs)
        keys = target.data
        if for_table:
            references = {key for key, _, _, many in reference_rules(effective_schema(target_type)) if not many}
            keys = (key for key in keys if key in declared or key in references)
        for key in keys:
            if key not in fields and key in target_values:
                fields[key] = (field_title(target_type, key), target_values[key])
    return fields


def inventory_columns(types, selected, records):
    catalogs = {catalog.id: catalog for catalog in types}
    if selected is None:
        return {}, [(record, catalogs[record.object_type_id], {}) for record in records]

    columns = {
        dumps([key]): field_title(selected, key)
        for key in effective_schema(selected).get("properties", {})
    }
    rows = []
    for record in records:
        catalog = catalogs[record.object_type_id]
        fields = display_fields(record, catalog, catalogs, for_table=True)
        cells = {}
        for key, (title, cell) in fields.items():
            column = dumps([key])
            columns.setdefault(column, title)
            cells[column] = cell
        rows.append((record, catalog, cells))
    return columns, rows


def reference_options(types, item):
    targets = {}
    for catalog in types:
        for _, _, rule, _ in reference_rules(effective_schema(catalog)):
            target = target_catalog(rule)
            if target is not None:
                fallback = rule.get("fallback", {})
                fields = targets.setdefault(target, set())
                if isinstance(fallback, dict):
                    fields.update(key for key in fallback.values() if isinstance(key, str))
    return {
        str(target): [
            (str(record.id), record.name, {key: record.data[key] for key in fields if key in record.data})
            for record in database.list_records(target)
            if item is None or record.id != item.id
        ]
        for target, fields in targets.items()
    }
