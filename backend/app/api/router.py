from fastapi import APIRouter, Depends

from app.api.dependencies import inventory_access

from app.api.routes.records import router as records_router

from app.api.routes.health import router as health_router
from app.api.routes.users import router as users_router
from app.api.routes.object_types import router as object_types_router

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(health_router)
api_router.include_router(users_router)

api_router.include_router(object_types_router, dependencies=[Depends(inventory_access)])

api_router.include_router(records_router, dependencies=[Depends(inventory_access)])
