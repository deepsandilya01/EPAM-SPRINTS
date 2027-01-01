"""Versioned API router aggregation for FastAPI endpoints (/api/v1 and legacy /api aliases)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.app.api.v1.endpoints.auth import router as auth_router
from backend.app.api.v1.endpoints.benchmarks import router as benchmarks_router
from backend.app.api.v1.endpoints.disruptions import (
    legacy_router as disruptions_legacy_router,
)
from backend.app.api.v1.endpoints.disruptions import (
    router as disruptions_router,
)
from backend.app.api.v1.endpoints.graph import router as graph_router
from backend.app.api.v1.endpoints.health import router as health_router
from backend.app.api.v1.endpoints.imports import router as imports_router
from backend.app.api.v1.endpoints.recovery import router as recovery_router
from backend.app.api.v1.endpoints.traversal import router as traversal_router
from backend.app.api.v1.endpoints.validation import router as validation_router
from backend.app.api.v1.endpoints.warehouses import router as warehouses_router
from backend.app.core.security import enforce_route_role

v1_router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(enforce_route_role)],
)
v1_router.include_router(health_router, tags=["Health"])
v1_router.include_router(auth_router, tags=["Auth"])
v1_router.include_router(graph_router, tags=["Graph"])
v1_router.include_router(traversal_router, tags=["Traversal"])
v1_router.include_router(validation_router, tags=["Validation"])
v1_router.include_router(benchmarks_router, tags=["Benchmarks"])
v1_router.include_router(disruptions_router, tags=["Disruption Simulation"])
v1_router.include_router(recovery_router, tags=["Recovery Engine"])
v1_router.include_router(imports_router, tags=["Data Import"])
v1_router.include_router(warehouses_router, tags=["Warehouses"])

# Preserve existing unversioned /api/* endpoint paths for full backward compatibility.
legacy_api_router = APIRouter(
    prefix="/api",
    include_in_schema=False,
    dependencies=[Depends(enforce_route_role)],
)
legacy_api_router.include_router(health_router)
legacy_api_router.include_router(graph_router)
legacy_api_router.include_router(traversal_router)
legacy_api_router.include_router(validation_router)
legacy_api_router.include_router(benchmarks_router)
legacy_api_router.include_router(disruptions_legacy_router)
legacy_api_router.include_router(recovery_router)
legacy_api_router.include_router(imports_router)
legacy_api_router.include_router(warehouses_router)

api_router = APIRouter()
api_router.include_router(v1_router)
api_router.include_router(legacy_api_router)
api_bp = api_router

__all__ = ["api_router", "api_bp", "v1_router", "legacy_api_router"]
