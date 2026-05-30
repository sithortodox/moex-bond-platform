from fastapi import APIRouter

from backend.api.bonds import router as bonds_router
from backend.api.aggregates import router as aggregates_router
from backend.api.export import router as export_router
from backend.api.collector_routes import router as collector_router

router = APIRouter()

router.include_router(bonds_router)
router.include_router(aggregates_router)
router.include_router(export_router)
router.include_router(collector_router)
