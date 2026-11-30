from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.api.dependencies import optional_user, require_admin, require_editor
from app.models.users import User
from app.schemas.users import UserRole
from app.services import object_types, records
from app.services.catalog_schemas import effective_schema
from app.services.references import reverse_references
from app.storage import database
from app.web.inventory import display_fields, inventory_columns, reference_options

frontend = Path(__file__).resolve().parents[3] / "frontend"
templates = Jinja2Templates(directory=frontend / "template")
templates.env.policies["json.dumps_kwargs"] = {"ensure_ascii": False, "sort_keys": False}
router = APIRouter(include_in_schema=False)
OptionalUser = Annotated[User | None, Depends(optional_user)]


async def web_user(request: Request, user: OptionalUser):
    if user is None:
        raise HTTPException(303, headers={"Location": "/login"})
    request.state.user = user


private = APIRouter(dependencies=[Depends(web_user)])


def page(request: Request, template: str, **context):
    if template in {"record_form.html", "object_type_form.html"}:
        context["schemas"] = {str(catalog.id): effective_schema(catalog) for catalog in context["types"]}
    context["forms_version"] = (frontend / "js" / "forms.js").stat().st_mtime_ns
    context["styles_version"] = (frontend / "css" / "styles.css").stat().st_mtime_ns
    context["user"] = getattr(request.state, "user", None)
    context["can_edit"] = context["user"] is not None and context["user"].role != UserRole.viewer
    return templates.TemplateResponse(
        request=request, name=template, context=context, headers={"Cache-Control": "no-store"}
    )


@router.get("/login")
async def login(request: Request, user: OptionalUser):
    if user:
        return RedirectResponse("/", status_code=303)
    return page(request, "login.html")


@private.get("/account")
async def account(request: Request):
    return page(request, "account.html")


@private.get("/users", dependencies=[Depends(require_admin)])
async def manage_users(request: Request):
    return page(request, "users.html", accounts=database.list_users(), roles=list(UserRole))


@private.get("/")
async def inventory(request: Request, object_type_id: UUID | None = None):
    selected = object_types.get_object_type(object_type_id) if object_type_id else None
    types = database.list_object_types()
    columns, rows = inventory_columns(types, selected, database.list_records(object_type_id))
    parent = database.get_object_type(selected.parent_id) if selected and selected.parent_id else None
    return page(request, "inventory.html", types=types, selected=selected, parent=parent, columns=columns, rows=rows)


@private.get("/types/new", dependencies=[Depends(require_editor)])
async def new_type(request: Request):
    return page(request, "object_type_form.html", item=None, types=database.list_object_types())


@private.get("/types/{item_id}/edit", dependencies=[Depends(require_editor)])
async def edit_type(request: Request, item_id: UUID):
    item = object_types.get_object_type(item_id)
    return page(request, "object_type_form.html", item=item, types=database.list_object_types())


@private.get("/records/new", dependencies=[Depends(require_editor)])
async def new_record(request: Request, object_type_id: UUID | None = None):
    if object_type_id:
        object_types.get_object_type(object_type_id)
    types = database.list_object_types()
    return page(request, "record_form.html", item=None, selected_id=object_type_id, types=types, options=reference_options(types, None))


@private.get("/records/{item_id}")
async def record_detail(request: Request, item_id: UUID):
    item = records.get_record(item_id)
    catalogs = {catalog.id: catalog for catalog in database.list_object_types()}
    catalog = catalogs[item.object_type_id]
    fields = list(display_fields(item, catalog, catalogs).values())
    for title, (empty, sources) in reverse_references(item).items():
        links = [(name, id) for id, name in sources.items()]
        fields.append((title, (empty, links, None)))
    return page(request, "record_detail.html", item=item, object_type=catalog, fields=fields)


@private.get("/records/{item_id}/edit", dependencies=[Depends(require_editor)])
async def edit_record(request: Request, item_id: UUID):
    item = records.get_record(item_id)
    types = database.list_object_types()
    return page(request, "record_form.html", item=item, selected_id=item.object_type_id, types=types, options=reference_options(types, item))


router.include_router(private)
