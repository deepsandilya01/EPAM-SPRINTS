from __future__ import annotations

import importlib
import os
import pathlib
import sys

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

BASE_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.api import api_router  # noqa: E402
from backend.app.services.graph_service import (  # noqa: E402
    STATE_COOKIE,
    service_instance,
)

# Sprint 2 & 3: Eagerly initialize simulation, import, and recovery services.
from backend.app.services.import_service import import_service  # noqa: E402, F401
from backend.app.services.recovery_service import recovery_service  # noqa: E402, F401
from backend.app.services.simulation_service import simulation_service  # noqa: E402, F401


def _init_database_if_available() -> None:
    """Safely initialize SQLAlchemy DB engine/metadata when Sprint 3 DB module is present."""
    try:
        db_session = importlib.import_module("backend.app.db.session")
        init_fn = getattr(db_session, "init_db", None)
        if callable(init_fn):
            init_fn()
    except ImportError:
        pass


_init_database_if_available()

# Initialize FastAPI application
app = FastAPI(
    title="RE:Flow — Team PHOTON Decision Intelligence",
    description="Multi-Tier Supply Chain Graph & Disruption Simulation Engine",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS Middleware — explicit origins for development and configured production hosts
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Accept"],
)


@app.middleware("http")
async def cookie_state_middleware(request: Request, call_next):
    """Synchronize graph state from client cookie on API calls and persist on mutations."""
    path = request.url.path
    cookie_val = request.cookies.get(STATE_COOKIE)
    if (
        cookie_val
        and path.startswith("/api/")
        and path not in ("/api/reset", "/api/health")
    ):
        service_instance.sync_state_from_cookie(cookie_val)

    response = await call_next(request)
    if path.startswith("/api/node") or path in ("/api/undo", "/api/reset"):
        service_instance.persist_state_cookie(response)
    return response


# Include unified API router (endpoints prefixed with /api)
app.include_router(api_router)

# Serve exported Next.js frontend when built into frontend/out/ (via ./build.sh on Render)
FRONTEND_OUT_DIR = REPO_ROOT / "frontend" / "out"
FRONTEND_INDEX = FRONTEND_OUT_DIR / "index.html"
_next_assets_dir = FRONTEND_OUT_DIR / "_next"
if _next_assets_dir.exists():
    app.mount("/_next", StaticFiles(directory=str(_next_assets_dir)), name="next-assets")


@app.get("/")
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


@app.get("/dashboard")
@app.get("/simulation")
@app.get("/recovery")
@app.get("/import")
@app.get("/overview")
@app.get("/settings")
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


@app.get("/index.txt")
@app.get("/dashboard.txt")
@app.get("/simulation.txt")
@app.get("/recovery.txt")
@app.get("/import.txt")
@app.get("/overview.txt")
@app.get("/settings.txt")
def frontend_rsc_payloads(request: Request):
    """Serve Next.js static export RSC payload (.txt) files for client-side Link transitions."""
    txt_path = FRONTEND_OUT_DIR / request.url.path.lstrip("/")
    if txt_path.exists():
        return FileResponse(txt_path, media_type="text/plain; charset=utf-8")
    return JSONResponse(
        status_code=404,
        content={"error": "Resource not found", "status": 404},
    )


@app.get("/health")
def root_health():
    """Direct root health check probe for cloud deployments (Render, Vercel, AWS)."""
    graph = service_instance.get_graph()
    return {
        "status": "healthy",
        "service": "RE:Flow — Supply Chain Graph",
        "framework": "FastAPI",
        "version": "2.0.0",
        "node_count": graph.number_of_nodes(),
        "edge_count": graph.number_of_edges(),
    }


# --- Production JSON Exception Handlers ---


@app.exception_handler(StarletteHTTPException)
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


def create_app() -> FastAPI:
    """Application factory for ASGI servers and pytest fixtures."""
    return app


# Backwards compatibility helper for tests expecting app.test_client()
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

    client = TestClient(app)
    return _Wrapper(client)


setattr(app, "test_client", _test_client)


if __name__ == "__main__":
    uvicorn = importlib.import_module("uvicorn")

    port = int(os.environ.get("PORT", 5001))
    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=port, reload=not _is_production)
