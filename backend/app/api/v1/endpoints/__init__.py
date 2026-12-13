from __future__ import annotations

from backend.app.api.v1.endpoints.benchmarks import router as benchmarks_router
from backend.app.api.v1.endpoints.disruptions import router as disruptions_router
from backend.app.api.v1.endpoints.graph import router as graph_router
from backend.app.api.v1.endpoints.health import router as health_router
from backend.app.api.v1.endpoints.imports import router as imports_router
from backend.app.api.v1.endpoints.recovery import router as recovery_router
from backend.app.api.v1.endpoints.traversal import router as traversal_router
from backend.app.api.v1.endpoints.validation import router as validation_router
from backend.app.api.v1.endpoints.warehouses import router as warehouses_router

# Compatibility aliases
benchmarks_bp = benchmarks_router
disruptions_bp = disruptions_router
graph_bp = graph_router
health_bp = health_router
imports_bp = imports_router
recovery_bp = recovery_router
traversal_bp = traversal_router
validation_bp = validation_router
warehouses_bp = warehouses_router

__all__ = [
    "graph_router",
    "traversal_router",
    "validation_router",
    "benchmarks_router",
    "disruptions_router",
    "health_router",
    "imports_router",
    "recovery_router",
    "warehouses_router",
    "graph_bp",
    "traversal_bp",
    "validation_bp",
    "benchmarks_bp",
    "disruptions_bp",
    "health_bp",
    "imports_bp",
    "recovery_bp",
    "warehouses_bp",
]
