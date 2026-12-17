from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from backend.app.core.config import get_database_url
from backend.app.database import (
    DatabaseConfigError,
    DatabaseConnectionError,
    verify_database_connection,
)
from backend.app.services.graph_service import service_instance

router = APIRouter()
health_bp = router


@router.get("/health")
def api_health():
    """Return service liveness, active graph counts, and storage mode without reloading DB."""
    source_status = service_instance.get_readiness_snapshot()
    return {
        "status": "healthy",
        "service": "RE:Flow — Supply Chain Graph",
        "version": "2.0.0",
        "node_count": source_status["node_count"],
        "edge_count": source_status["edge_count"],
        "data_source": source_status["data_source"],
        "database_backed": source_status["database_backed"],
    }


@router.get("/health/db")
def api_database_health():
    """Verify PostgreSQL connectivity without exposing sensitive credentials."""
    try:
        db_status = verify_database_connection()
        return {
            "status": "healthy",
            "database": db_status["dialect"],
            "driver": db_status["driver"],
            "connected": db_status["connected"],
        }
    except (DatabaseConfigError, DatabaseConnectionError) as exc:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "database": "postgresql",
                "connected": False,
                "error_code": exc.code,
                "error": exc.message,
            },
        )


@router.get("/health/ready")
def api_readiness_health():
    """Verify database connectivity and graph readiness without triggering a full reload."""
    snapshot = service_instance.get_readiness_snapshot()
    uses_db = snapshot["use_database"]
    has_db_url = bool(get_database_url())
    injected_engine = getattr(service_instance, "_engine", None)

    if uses_db or has_db_url:
        try:
            db_status = verify_database_connection(engine=injected_engine)
        except (DatabaseConfigError, DatabaseConnectionError) as exc:
            return JSONResponse(
                status_code=503,
                content={
                    "status": "not_ready",
                    "database_configured": has_db_url or (injected_engine is not None),
                    "database_connected": False,
                    "graph_initialized": snapshot["initialized"],
                    "data_source": snapshot["data_source"],
                    "error_code": exc.code,
                    "error": exc.message,
                },
            )

        if uses_db and not snapshot["graph_ready"]:
            return JSONResponse(
                status_code=503,
                content={
                    "status": "not_ready",
                    "database_configured": True,
                    "database_connected": db_status["connected"],
                    "graph_initialized": snapshot["initialized"],
                    "data_source": snapshot["data_source"],
                    "node_count": snapshot["node_count"],
                    "edge_count": snapshot["edge_count"],
                    "error_code": "GRAPH_NOT_READY",
                    "error": "GraphService has not completed PostgreSQL initialization.",
                },
            )

        return {
            "status": "ready",
            "database_configured": True,
            "database_connected": db_status["connected"],
            "data_source": snapshot["data_source"],
            "node_count": snapshot["node_count"],
            "edge_count": snapshot["edge_count"],
        }

    if not snapshot["graph_ready"]:
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "database_configured": False,
                "database_connected": False,
                "graph_initialized": snapshot["initialized"],
                "data_source": snapshot["data_source"],
                "error_code": "GRAPH_NOT_READY",
                "error": "Fixture graph has not initialized.",
            },
        )

    return {
        "status": "ready",
        "database_configured": False,
        "database_connected": False,
        "data_source": snapshot["data_source"],
        "node_count": snapshot["node_count"],
        "edge_count": snapshot["edge_count"],
    }
