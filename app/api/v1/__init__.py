"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1.analyses import router as analyses_router
from app.api.v1.approvals import router as approvals_router
from app.api.v1.catalog import router as catalog_router
from app.api.v1.copilot import router as copilot_router
from app.api.v1.finance import router as finance_router
from app.api.v1.health import router as health_router
from app.api.v1.inventory import router as inventory_router
from app.api.v1.sales import router as sales_router
from app.api.v1.shops import router as shops_router
from app.api.v1.simulations import router as simulations_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router, tags=["health"])
api_v1_router.include_router(shops_router)
api_v1_router.include_router(catalog_router)
api_v1_router.include_router(inventory_router)
api_v1_router.include_router(sales_router)
api_v1_router.include_router(finance_router)
api_v1_router.include_router(analyses_router)
api_v1_router.include_router(approvals_router)
api_v1_router.include_router(copilot_router)
api_v1_router.include_router(simulations_router)
