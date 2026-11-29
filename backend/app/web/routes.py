from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

from app.services import object_types, records
from app.services.catalog_schemas import effective_schema
from app.storage import database
from app.web.inventory import field_title, inventory_columns, record_values, reference_options

frontend = Path(__file__).resolve().parents[3] / "frontend"
templates = Jinja2Templates(directory=frontend / "template")
templates.env.policies["json.dumps_kwargs"] = {"ensure_ascii": False, "sort_keys": False}
router = APIRouter(include_in_schema=False)


def page(request: Request, template: str, **context):
    if template in {"record_form.html", "object_type_form.html"}:
        context["schemas"] = {str(catalog.id): effective_schema(catalog) for catalog in context["types"]}
    context["forms_version"] = (frontend / "js" / "forms.js").stat().st_mtime_ns
    return templates.TemplateResponse(request=request, name=template, context=context)


@router.get("/")
async def inventory(request: Request, object_type_id: UUID | None = None):
    selected = object_types.get_object_type(object_type_id) if object_type_id else None
    types = database.list_object_types()
    columns, rows = inventory_columns(types, selected, database.list_records(object_type_id))
    parent = database.get_object_type(selected.parent_id) if selected and selected.parent_id else None
    return page(request, "inventory.html", types=types, selected=selected, parent=parent, columns=columns, rows=rows)


@router.get("/types/new")
async def new_type(request: Request):
    return page(request, "object_type_form.html", item=None, types=database.list_object_types())


@router.get("/types/{item_id}/edit")
async def edit_type(request: Request, item_id: UUID):
    item = object_types.get_object_type(item_id)
    return page(request, "object_type_form.html", item=item, types=database.list_object_types())


@router.get("/records/new")
async def new_record(request: Request, object_type_id: UUID | None = None):
    if object_type_id:
        object_types.get_object_type(object_type_id)
    types = database.list_object_types()
    return page(request, "record_form.html", item=None, selected_id=object_type_id, types=types, options=reference_options(types, None))


@router.get("/records/{item_id}")
async def record_detail(request: Request, item_id: UUID):
    item = records.get_record(item_id)
    catalogs = {catalog.id: catalog for catalog in database.list_object_types()}
    catalog = catalogs[item.object_type_id]
    values, linked = record_values(item, catalog, catalogs)
    fields = [(field_title(catalog, key), cell) for key, cell in values.items()]
    shown = set(values)
    for target, target_catalog in linked.values():
        for key, value in target.data.items():
            if key not in shown:
                fields.append((field_title(target_catalog, key), (value, None, None)))
                shown.add(key)
    return page(request, "record_detail.html", item=item, object_type=catalog, fields=fields)


@router.get("/records/{item_id}/edit")
async def edit_record(request: Request, item_id: UUID):
    item = records.get_record(item_id)
    types = database.list_object_types()
    return page(request, "record_form.html", item=item, selected_id=item.object_type_id, types=types, options=reference_options(types, item))
