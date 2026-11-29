from app.storage import database


def effective_schema(catalog):
    while catalog.inherit_parent_schema:
        catalog = database.get_object_type(catalog.parent_id)
    return catalog.instance_schema
