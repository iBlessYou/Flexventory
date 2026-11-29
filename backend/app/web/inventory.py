from json import dumps

from app.services.catalog_schemas import effective_schema
from app.services.references import reference_rules, reference_uuid, target_catalog
from app.storage import database


def field_title(catalog, key):
    field = effective_schema(catalog).get("properties", {}).get(key)
    return field.get("title", key) if isinstance(field, dict) else key


def linked_records(record, catalog, catalogs):
    for key, _, rule in reference_rules(effective_schema(catalog)):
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
    for key, target, target_type, fallback in linked_records(record, catalog, catalogs):
        own[key] = (target.name, target.id, None)
        linked[key] = (target, target_type)
        if isinstance(fallback, dict):
            for local, remote in fallback.items():
                if local not in own and isinstance(remote, str) and remote in target.data:
                    own[local] = (target.data[remote], None, target.name)
    return own, linked


def inventory_columns(types, selected, records):
    catalogs = {catalog.id: catalog for catalog in types}
    columns = {}
    for catalog in ([selected] if selected else types):
        for key in effective_schema(catalog).get("properties", {}):
            columns.setdefault(dumps([key]), field_title(catalog, key))
    rows = []
    for record in records:
        catalog = catalogs[record.object_type_id]
        own, _ = record_values(record, catalog, catalogs)
        cells = {}
        for key, cell in own.items():
            column = dumps([key])
            columns.setdefault(column, field_title(catalog, key))
            cells[column] = cell
        rows.append((record, catalog, cells))
    return columns, rows


def reference_options(types, item):
    targets = {}
    for catalog in types:
        for _, _, rule in reference_rules(effective_schema(catalog)):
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
