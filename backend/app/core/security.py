"""Supabase ES256 JWT verification and central RBAC policy enforcement."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Any, Literal, Optional

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import (
    InvalidTokenError,
    PyJWKClientConnectionError,
    PyJWKClientError,
)

from backend.app.core.config import get_supabase_url, is_auth_enabled

logger = logging.getLogger("reflow.security")

AppRole = Literal["viewer", "planner", "admin"]

ROLE_HIERARCHY: dict[AppRole, int] = {
    "viewer": 1,
    "planner": 2,
    "admin": 3,
}

_DENY_RULE = "__DENY__"
_WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Public routes (no token required even when AUTH_ENABLED=true)
PUBLIC_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/health"),
        ("GET", "/health/db"),
        ("GET", "/health/ready"),
    }
)

# Central RBAC table mapping (HTTP method, normalized route template) -> minimum required role.
# Covers both /api/v1/* and legacy /api/* aliases (including legacy disruptions router).
# Higher roles automatically satisfy lower roles (admin > planner > viewer).
ROUTE_ROLE_RULES: dict[tuple[str, str], AppRole] = {
    # --- Viewer: all read actions, including POST /traversal ---
    ("GET", "/auth/me"): "viewer",
    ("PATCH", "/auth/me"): "viewer",
    ("GET", "/graph"): "viewer",
    ("GET", "/downstream/{node_id}"): "viewer",
    ("GET", "/impact/{node_id}"): "viewer",
    ("POST", "/traversal"): "viewer",
    ("GET", "/validation"): "viewer",
    ("GET", "/benchmark/tracing"): "viewer",
    ("GET", "/benchmarks"): "viewer",
    ("GET", "/simulation/benchmark"): "viewer",
    ("GET", "/disruptions/benchmark"): "viewer",
    ("GET", "/recovery/{plan_id}"): "viewer",
    ("GET", "/recovery/{plan_id}/compare"): "viewer",
    ("GET", "/import/history"): "viewer",
    ("GET", "/import/{import_id}/preview"): "viewer",
    ("GET", "/import/{import_id}/errors"): "viewer",
    ("GET", "/warehouses"): "viewer",
    ("GET", "/warehouses/{warehouse_code}"): "viewer",
    # --- Planner: simulation, recovery generation, node mutation, undo, reset ---
    ("POST", "/simulation/disrupt"): "planner",
    ("POST", "/disruptions"): "planner",
    ("POST", "/recovery/recommend"): "planner",
    ("POST", "/recovery/generate"): "planner",
    ("DELETE", "/node/{node_id}"): "planner",
    ("POST", "/undo"): "planner",
    ("POST", "/reset"): "planner",
    # --- Admin: data imports, warehouse writes, graph refresh ---
    ("POST", "/import/upload"): "admin",
    ("POST", "/import/validate"): "admin",
    ("POST", "/import/{import_id}/execute"): "admin",
    ("POST", "/import/{import_id}/refresh"): "admin",
    ("POST", "/warehouses"): "admin",
    ("PUT", "/warehouses/{warehouse_code}"): "admin",
    ("DELETE", "/warehouses/{warehouse_code}"): "admin",
    ("POST", "/graph/refresh"): "admin",
}

_bearer_scheme = HTTPBearer(auto_error=False)
_jwk_clients_lock = threading.Lock()
_jwk_clients: dict[str, PyJWKClient] = {}


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified Supabase user identity extracted from an ES256 access token."""

    id: str
    email: str | None
    role: AppRole
    claims: dict[str, Any]


def _normalize_supabase_url(url: str) -> str:
    return url.strip().rstrip("/")


def _normalize_role(raw_role: Any) -> AppRole:
    if isinstance(raw_role, str):
        candidate = raw_role.strip().lower()
        if candidate in ROLE_HIERARCHY:
            return candidate  # type: ignore[return-value]
    return "viewer"


def role_satisfies(user_role: AppRole, required_role: AppRole) -> bool:
    """Return True when ``user_role`` meets or exceeds ``required_role``."""
    return ROLE_HIERARCHY.get(user_role, 0) >= ROLE_HIERARCHY.get(required_role, 999)


def normalize_api_path(path: str) -> str:
    """Strip /api/v1 or /api prefix and trailing slashes from a route template/path."""
    normalized = path.strip() or "/"
    if normalized.startswith("/api/v1/"):
        normalized = normalized[len("/api/v1") :]
    elif normalized == "/api/v1":
        normalized = "/"
    elif normalized.startswith("/api/"):
        normalized = normalized[len("/api") :]
    elif normalized == "/api":
        normalized = "/"
    if len(normalized) > 1:
        normalized = normalized.rstrip("/")
    return normalized or "/"


def resolve_required_role(method: str, route_path: str) -> str | None:
    """Return minimum role required for ``(method, route_path)``.

    Returns:
      - ``None`` when the route is public (no auth required).
      - ``"viewer" | "planner" | "admin"`` for mapped actions.
      - ``"__DENY__"`` for unlisted write actions (deny by default).
    """
    norm_method = method.strip().upper()
    norm_path = normalize_api_path(route_path)
    key = (norm_method, norm_path)

    if key in PUBLIC_ROUTES:
        return None
    if key in ROUTE_ROLE_RULES:
        return ROUTE_ROLE_RULES[key]
    if norm_method in _WRITE_METHODS:
        return _DENY_RULE
    return "viewer"


def _get_jwk_client(jwks_url: str) -> PyJWKClient:
    with _jwk_clients_lock:
        client = _jwk_clients.get(jwks_url)
        if client is None:
            client = PyJWKClient(jwks_url, cache_keys=True, lifespan=300)
            _jwk_clients[jwks_url] = client
        return client


def _get_required_supabase_url() -> str:
    supabase_url = _normalize_supabase_url(get_supabase_url())
    if not supabase_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is enabled but SUPABASE_URL is not configured.",
        )
    return supabase_url


def verify_supabase_token(token: str) -> AuthenticatedUser:
    """Verify a Supabase ES256 JWT using the project's JWKS endpoint."""
    supabase_url = _get_required_supabase_url()
    issuer = f"{supabase_url}/auth/v1"
    jwks_url = f"{issuer}/.well-known/jwks.json"

    try:
        jwk_client = _get_jwk_client(jwks_url)
        signing_key = jwk_client.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256"],
            issuer=issuer,
            audience="authenticated",
            options={"require": ["exp", "sub", "aud", "iss"]},
        )
    except PyJWKClientConnectionError as exc:
        logger.error("Failed to fetch Supabase JWKS from %s: %s", jwks_url, type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to reach authentication signing keys.",
        ) from exc
    except (PyJWKClientError, InvalidTokenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    subject = str(claims.get("sub") or "").strip()
    if not subject:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token is missing subject claim.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    raw_email = claims.get("email")
    email = str(raw_email).strip() if isinstance(raw_email, str) and raw_email.strip() else None
    user_role = _normalize_role(claims.get("user_role"))

    return AuthenticatedUser(
        id=subject,
        email=email,
        role=user_role,
        claims=claims,
    )


def _extract_bearer_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header:
        return None
    parts = auth_header.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> AuthenticatedUser:
    """FastAPI dependency that verifies the Bearer JWT and returns the current user."""
    if not is_auth_enabled():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is disabled.",
        )

    _get_required_supabase_url()

    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return verify_supabase_token(credentials.credentials)


def enforce_route_role(request: Request) -> AuthenticatedUser | None:
    """Router-level dependency enforcing ``ROUTE_ROLE_RULES`` when ``AUTH_ENABLED=true``."""
    if not is_auth_enabled():
        return None

    route = request.scope.get("route")
    route_path = getattr(route, "path", request.url.path)
    required_role = resolve_required_role(request.method, route_path)

    if required_role is None:
        return None

    _get_required_supabase_url()

    token = _extract_bearer_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = verify_supabase_token(token)

    if required_role == _DENY_RULE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This action is not permitted.",
        )

    if not role_satisfies(user.role, required_role):  # type: ignore[arg-type]
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Insufficient permissions. Required role: {required_role}.",
        )

    request.state.current_user = user
    return user


def can_apply_graph_state_cookie(request: Request) -> bool:
    """Allow graph-state cookie sync/persistence only for planner/admin when auth is enabled."""
    if not is_auth_enabled():
        return True

    token = _extract_bearer_token(request)
    if not token:
        return False

    try:
        user = verify_supabase_token(token)
    except HTTPException:
        return False

    return role_satisfies(user.role, "planner")
