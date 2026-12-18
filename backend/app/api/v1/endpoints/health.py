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
    """Return service health status, active graph counts, and explicit persistence mode."""
    source_status = service_instance.get_source_status()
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
    """Verify application and configured storage readiness without leaking secrets."""
    source_status = service_instance.get_source_status()
    if get_database_url():
        try:
            db_status = verify_database_connection()
            return {
                "status": "ready",
                "database_configured": True,
                "database_connected": db_status["connected"],
                "data_source": source_status["data_source"],
                "node_count": source_status["node_count"],
                "edge_count": source_status["edge_count"],
            }
        except (DatabaseConfigError, DatabaseConnectionError) as exc:
            return JSONResponse(
                status_code=503,
                content={
                    "status": "not_ready",
                    "database_configured": True,
                    "database_connected": False,
                    "data_source": source_status["data_source"],
                    "error_code": exc.code,
                    "error": exc.message,
                },
            )

    return {
        "status": "ready",
        "database_configured": False,
        "database_connected": False,
        "data_source": source_status["data_source"],
        "node_count": source_status["node_count"],
        "edge_count": source_status["edge_count"],
    }
