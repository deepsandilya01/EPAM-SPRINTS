from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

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
    """Return service health status, active graph counts, and persistence source."""
    graph = service_instance.get_graph()
    source_status = service_instance.get_source_status()
    return {
        "status": "healthy",
        "service": "RE:Flow — Supply Chain Graph",
        "version": "1.0.0",
        "node_count": graph.number_of_nodes(),
        "edge_count": graph.number_of_edges(),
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
    except DatabaseConfigError as exc:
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
    except DatabaseConnectionError as exc:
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
