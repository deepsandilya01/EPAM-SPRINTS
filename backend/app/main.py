from __future__ import annotations

import importlib
import logging
import os
import pathlib
import re
import sys
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

BASE_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.api import api_router  # noqa: E402
from backend.app.core.exceptions import NodeNotFoundError, ReflowException  # noqa: E402
from backend.app.core.security import can_apply_graph_state_cookie  # noqa: E402
from backend.app.database.connection import (  # noqa: E402
    DatabaseConfigError,
    DatabaseConnectionError,
    DatabaseEmptyError,
    reset_engine,
)
from backend.app.database.repositories.exceptions import (  # noqa: E402
    DuplicateEntityError,
    EntityNotFoundError,
    ForeignKeyConstraintError,
    InvalidRepositoryInputError,
    RepositoryError,
)
from backend.app.services.graph_service import (  # noqa: E402
    STATE_COOKIE,
    GraphService,
    service_instance,
)

# Eagerly initialize simulation, import, and recovery services.
from backend.app.services.import_service import (  # noqa: E402, F401
    GraphRefreshAfterCommitError,
    import_service,
)
from backend.app.services.recovery_service import recovery_service  # noqa: E402, F401
from backend.app.services.simulation_service import simulation_service  # noqa: E402, F401

_log_level_name = os.getenv("LOG_LEVEL", "INFO").upper()
_log_level = getattr(logging, _log_level_name, logging.INFO)
logging.basicConfig(
    level=_log_level,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("reflow.app")


# Serve exported Next.js frontend when built into frontend/out/
FRONTEND_OUT_DIR = REPO_ROOT / "frontend" / "out"
FRONTEND_INDEX = FRONTEND_OUT_DIR / "index.html"

_default_dev_origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
_cors_env = os.getenv("CORS_ORIGINS", "")
_configured_origins = [o.strip().rstrip("/") for o in _cors_env.split(",") if o.strip()]
_frontend_host = os.getenv("FRONTEND_HOST", "").strip().rstrip("/")
if _frontend_host:
    if not _frontend_host.startswith(("http://", "https://")):
        _frontend_host = f"https://{_frontend_host}"
    if _frontend_host not in _configured_origins:
        _configured_origins.append(_frontend_host)

_is_production = os.getenv("ENVIRONMENT", os.getenv("FLASK_ENV", "development")).lower() == "production"
_allowed_origins = _configured_origins if _configured_origins else ([] if _is_production else _default_dev_origins)

_allowed_hosts_env = os.getenv("ALLOWED_HOSTS", "")
_allowed_hosts = [h.strip() for h in _allowed_hosts_env.split(",") if h.strip()]


def _attach_test_client(target_app: FastAPI) -> None:
    """Attach backwards-compatible app.test_client() helper for legacy test callers."""

    def _test_client():
        from fastapi.testclient import TestClient

        class _Wrapper:
            def __init__(self, client):
                self._client = client

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def get(self, *a, **kw):
                from tests.conftest import FastAPITestResponseWrapper

                return FastAPITestResponseWrapper(self._client.get(*a, **kw))

            def post(self, *a, **kw):
                from tests.conftest import FastAPITestResponseWrapper

                return FastAPITestResponseWrapper(self._client.post(*a, **kw))

            def delete(self, *a, **kw):
                from tests.conftest import FastAPITestResponseWrapper

                return FastAPITestResponseWrapper(self._client.delete(*a, **kw))

        return _Wrapper(TestClient(target_app))

    setattr(target_app, "test_client", _test_client)


_CREDENTIAL_URI_RE = re.compile(
    r"(postgres(?:ql)?(?:\+\w+)?://)([^/@\s]+@)?([^\s\"']+)",
    re.IGNORECASE,
)


def _sanitize_error_message(message: str) -> str:
    """Strip any database credentials or connection strings from error messages."""
    if not message:
        return "An error occurred."
    return _CREDENTIAL_URI_RE.sub("<redacted-database-url>", message)


def _safe_error_details(details: dict | None) -> dict | None:
    """Return a sanitized dictionary safe for API error responses."""
    if not details:
        return None
    sanitized: dict = {}
    for key, value in details.items():
        if any(tok in str(key).lower() for tok in ("password", "secret", "token", "url", "dsn")):
            continue
        sanitized[key] = _sanitize_error_message(value) if isinstance(value, str) else value
    return sanitized or None


def _build_app(target_gs: GraphService) -> FastAPI:
    """Construct a FastAPI application bound to the supplied GraphService."""

    @asynccontextmanager
    async def _app_lifespan(running_app: FastAPI):
        """Explicit startup verification, single GraphService initialization, and safe shutdown."""
        running_app.state.graph_service = target_gs
        running_app.state.owns_db_engine = bool(
            target_gs.use_database and getattr(target_gs, "_engine", None) is None
        )
        running_app.state.ready = False

        try:
            source_status = target_gs.initialize_from_startup()
            running_app.state.ready = True
            logger.info(
                "RE:Flow backend started (data_source=%s, nodes=%d, edges=%d)",
                source_status["data_source"],
                source_status["node_count"],
                source_status["edge_count"],
            )
        except (DatabaseConfigError, DatabaseConnectionError, DatabaseEmptyError) as exc:
            running_app.state.ready = False
            logger.error(
                "RE:Flow startup blocked (%s): %s",
                exc.code,
                exc.message,
            )
            raise
        except Exception as exc:
            running_app.state.ready = False
            logger.exception("RE:Flow startup failed unexpectedly: %s", type(exc).__name__)
            raise

        try:
            yield
        finally:
            running_app.state.ready = False
            if getattr(running_app.state, "owns_db_engine", False):
                reset_engine()
                logger.info("RE:Flow backend shutdown complete; application-owned database pool disposed.")
            else:
                logger.info("RE:Flow backend shutdown complete; external/fixture engine preserved.")

    fastapi_app = FastAPI(
        title="RE:Flow — Team PHOTON Decision Intelligence",
        description="Multi-Tier Supply Chain Graph & Disruption Simulation Engine",
        version="2.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=_app_lifespan,
    )

    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origins=_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "Accept"],
    )
    if _allowed_hosts:
        fastapi_app.add_middleware(TrustedHostMiddleware, allowed_hosts=_allowed_hosts)

    @fastapi_app.middleware("http")
    async def request_context_and_cookie_middleware(request: Request, call_next):
        """Attach X-Request-ID correlation header and synchronize what-if cookie state."""
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        request.state.request_id = request_id

        path = request.url.path
        cookie_val = request.cookies.get(STATE_COOKIE)
        allow_state_cookie = can_apply_graph_state_cookie(request)
        if (
            allow_state_cookie
            and cookie_val
            and path.startswith("/api/")
            and path not in ("/api/reset", "/api/health", "/api/v1/reset", "/api/v1/health")
        ):
            target_gs.sync_state_from_cookie(cookie_val)

        response = await call_next(request)
        if allow_state_cookie and (
            path.startswith(("/api/node", "/api/v1/node"))
            or path
            in (
                "/api/undo",
                "/api/reset",
                "/api/v1/undo",
                "/api/v1/reset",
            )
        ):
            target_gs.persist_state_cookie(response)
        response.headers.setdefault("X-Request-ID", request_id)
        return response

    fastapi_app.include_router(api_router)

    next_assets_dir = FRONTEND_OUT_DIR / "_next"
    if next_assets_dir.exists():
        fastapi_app.mount("/_next", StaticFiles(directory=str(next_assets_dir)), name="next-assets")

    @fastapi_app.get("/")
    def index():
        """Serve unified Next.js UI if built, otherwise return API service metadata."""
        if FRONTEND_INDEX.exists():
            return FileResponse(FRONTEND_INDEX)
        return {
            "status": "online",
            "service": "RE:Flow — Team PHOTON Decision Intelligence",
            "version": "2.0.0",
            "docs": "/docs",
            "health": "/api/health",
        }

    @fastapi_app.get("/dashboard")
    @fastapi_app.get("/simulation")
    @fastapi_app.get("/recovery")
    @fastapi_app.get("/import")
    @fastapi_app.get("/overview")
    @fastapi_app.get("/settings")
    @fastapi_app.get("/privacy")
    @fastapi_app.get("/login")
    @fastapi_app.get("/signup")
    def frontend_routes(request: Request):
        """Serve Next.js static route HTML (or fallback SPA shell) in unified deployment."""
        route_name = request.url.path.strip("/")
        route_html = FRONTEND_OUT_DIR / f"{route_name}.html"
        if route_html.exists():
            return FileResponse(route_html)
        if FRONTEND_INDEX.exists():
            return FileResponse(FRONTEND_INDEX)
        return JSONResponse(
            status_code=404,
            content={"error": "Frontend build not found. Build via Docker or start frontend separately.", "status": 404},
        )

    @fastapi_app.get("/index.txt")
    @fastapi_app.get("/dashboard.txt")
    @fastapi_app.get("/simulation.txt")
    @fastapi_app.get("/recovery.txt")
    @fastapi_app.get("/import.txt")
    @fastapi_app.get("/overview.txt")
    @fastapi_app.get("/settings.txt")
    @fastapi_app.get("/privacy.txt")
    @fastapi_app.get("/login.txt")
    @fastapi_app.get("/signup.txt")
    def frontend_rsc_payloads(request: Request):
        """Serve Next.js static export RSC payload (.txt) files for client-side Link transitions."""
        txt_path = FRONTEND_OUT_DIR / request.url.path.lstrip("/")
        if txt_path.exists():
            return FileResponse(txt_path, media_type="text/plain; charset=utf-8")
        return JSONResponse(
            status_code=404,
            content={"error": "Resource not found", "status": 404},
        )

    @fastapi_app.get("/icon.svg")
    def frontend_icon():
        """Serve Next.js static export favicon SVG in unified deployment."""
        icon_path = FRONTEND_OUT_DIR / "icon.svg"
        if icon_path.exists():
            return FileResponse(icon_path, media_type="image/svg+xml")
        return JSONResponse(
            status_code=404,
            content={"error": "Resource not found", "status": 404},
        )

    @fastapi_app.get("/health")
    def root_health():
        """Direct root liveness probe without triggering unnecessary full graph reloads."""
        source_status = target_gs.get_readiness_snapshot()
        return {
            "status": "healthy",
            "service": "RE:Flow — Supply Chain Graph",
            "framework": "FastAPI",
            "version": "2.0.0",
            "node_count": source_status["node_count"],
            "edge_count": source_status["edge_count"],
            "data_source": source_status["data_source"],
            "database_backed": source_status["database_backed"],
        }

    def _req_id(request: Request) -> str | None:
        return getattr(request.state, "request_id", None)

    @fastapi_app.exception_handler(GraphRefreshAfterCommitError)
    async def graph_refresh_after_commit_handler(
        request: Request, exc: GraphRefreshAfterCommitError
    ):
        """Report post-commit graph refresh failure distinctly without claiming DB rollback."""
        req_id = _req_id(request)
        logger.error(
            "Post-commit graph refresh failed on %s %s (import_id=%s, request_id=%s): %s",
            request.method,
            request.url.path,
            exc.import_id,
            req_id,
            type(exc.__cause__).__name__ if exc.__cause__ else type(exc).__name__,
        )
        return JSONResponse(
            status_code=503,
            content={
                "error": _sanitize_error_message(str(exc)),
                "error_code": "GRAPH_REFRESH_FAILED",
                "status": 503,
                "committed": True,
                "rolled_back": False,
                "graph_refreshed": False,
                "import_id": exc.import_id,
                "retry_available": True,
                "request_id": req_id,
            },
        )

    @fastapi_app.exception_handler(DatabaseConfigError)
    @fastapi_app.exception_handler(DatabaseConnectionError)
    @fastapi_app.exception_handler(DatabaseEmptyError)
    async def database_unavailable_handler(request: Request, exc: ReflowException):
        """Translate database configuration/connectivity/empty-state errors to 503 JSON."""
        req_id = _req_id(request)
        logger.error(
            "Database unavailable (%s) on %s %s (request_id=%s)",
            exc.code,
            request.method,
            request.url.path,
            req_id,
        )
        content: dict = {
            "error": _sanitize_error_message(exc.message),
            "error_code": exc.code,
            "status": 503,
            "request_id": req_id,
        }
        safe_details = _safe_error_details(exc.details)
        if safe_details:
            content["details"] = safe_details
        return JSONResponse(status_code=503, content=content)

    @fastapi_app.exception_handler(SQLAlchemyError)
    async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError):
        """Translate unhandled SQLAlchemy exceptions to sanitized 503 JSON responses."""
        req_id = _req_id(request)
        logger.exception(
            "SQLAlchemy error (%s) on %s %s (request_id=%s)",
            type(exc).__name__,
            request.method,
            request.url.path,
            req_id,
        )
        return JSONResponse(
            status_code=503,
            content={
                "error": "Database service error. Please verify PostgreSQL availability.",
                "error_code": "DATABASE_ERROR",
                "status": 503,
                "request_id": req_id,
            },
        )

    @fastapi_app.exception_handler(RepositoryError)
    async def repository_exception_handler(request: Request, exc: RepositoryError):
        """Translate typed repository errors consistently according to API semantics."""
        req_id = _req_id(request)
        if isinstance(exc, EntityNotFoundError):
            http_status = 404
        elif isinstance(exc, (DuplicateEntityError, ForeignKeyConstraintError)):
            http_status = 409
        elif isinstance(exc, InvalidRepositoryInputError):
            http_status = 422
        else:
            http_status = 422

        content: dict = {
            "error": _sanitize_error_message(exc.message),
            "error_code": exc.code,
            "status": http_status,
            "request_id": req_id,
        }
        safe_details = _safe_error_details(exc.details)
        if safe_details:
            content["details"] = safe_details
        return JSONResponse(status_code=http_status, content=content)

    @fastapi_app.exception_handler(ReflowException)
    async def reflow_domain_exception_handler(request: Request, exc: ReflowException):
        """Translate RE:Flow domain exceptions to structured HTTP responses."""
        http_status = 404 if isinstance(exc, NodeNotFoundError) else 422
        content: dict = {
            "error": _sanitize_error_message(exc.message),
            "error_code": exc.code,
            "status": http_status,
            "request_id": _req_id(request),
        }
        safe_details = _safe_error_details(exc.details)
        if safe_details:
            content["details"] = safe_details
        return JSONResponse(status_code=http_status, content=content)

    @fastapi_app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        """Return sanitized JSON 500 responses without exposing stack traces or credentials."""
        logger.exception(
            "Unhandled server error on %s %s (request_id=%s)",
            request.method,
            request.url.path,
            _req_id(request),
        )
        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error", "status": 500},
        )

    @fastapi_app.exception_handler(StarletteHTTPException)
    async def custom_http_exception_handler(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 404:
            return JSONResponse(
                status_code=404,
                content={"error": "Resource not found", "status": 404},
            )

        if exc.status_code == 405:
            return JSONResponse(
                status_code=405,
                content={"error": "Method not allowed", "status": 405},
            )

        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.detail or "Internal error", "status": exc.status_code},
        )

    _attach_test_client(fastapi_app)
    return fastapi_app


app = _build_app(service_instance)


def create_app(graph_service: GraphService | None = None) -> FastAPI:
    """Application factory for ASGI servers and isolated lifecycle tests."""
    if graph_service is None:
        return app
    return _build_app(graph_service)


if __name__ == "__main__":
    uvicorn = importlib.import_module("uvicorn")

    port = int(os.environ.get("PORT", 5001))
    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=port, reload=not _is_production)
