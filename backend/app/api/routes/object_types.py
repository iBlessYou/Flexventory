from uuid import UUID

from fastapi import APIRouter, Response

from app.schemas.object_types import ObjectTypeCreate, ObjectTypeResponse, ObjectTypeUpdate
from app.services import object_types
from app.services.catalog_schemas import effective_schema
from app.storage.database import list_object_types

router = APIRouter(prefix="/object-types", tags=["Object types"])


def describe(catalog):
    return ObjectTypeResponse(
        id=catalog.id, name=catalog.name, parent_id=catalog.parent_id,
        instance_schema=catalog.instance_schema, inherit_parent_schema=catalog.inherit_parent_schema,
        effective_schema=effective_schema(catalog),
    )


@router.post("", response_model=ObjectTypeResponse, status_code=201)
async def create_object_type(data: ObjectTypeCreate):
    return describe(object_types.create_object_type(data))


@router.get("", response_model=list[ObjectTypeResponse])
async def get_object_types():
    return [describe(catalog) for catalog in list_object_types()]


@router.get("/{object_type_id}", response_model=ObjectTypeResponse)
async def get_object_type(object_type_id: UUID):
    return describe(object_types.get_object_type(object_type_id))


@router.patch("/{object_type_id}", response_model=ObjectTypeResponse)
async def update_object_type(object_type_id: UUID, data: ObjectTypeUpdate):
    return describe(object_types.update_object_type(object_type_id, data))


@router.delete("/{object_type_id}", status_code=204)
async def delete_object_type(object_type_id: UUID):
    object_types.delete_object_type(object_type_id)
    return Response(status_code=204)
