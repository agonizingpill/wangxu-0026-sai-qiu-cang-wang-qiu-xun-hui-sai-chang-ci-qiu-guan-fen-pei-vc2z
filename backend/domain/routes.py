"""Mount stock, court and consumption APIs."""
from fastapi import APIRouter

from domain import courtside_routes, event_routes, recheck_routes, warehouse_routes

router = APIRouter()
for module in (warehouse_routes, event_routes, recheck_routes, courtside_routes):
    router.include_router(module.router)
