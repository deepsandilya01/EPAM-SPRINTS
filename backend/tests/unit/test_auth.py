"""Unit tests for Supabase JWT verification, RBAC roles, and profile endpoints."""

from __future__ import annotations

import time
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.requests import Request

from backend.app.api.v1.endpoints.auth import router as auth_router
from backend.app.core.security import (
    _DENY_RULE,
    AuthenticatedUser,
    can_apply_graph_state_cookie,
    enforce_route_role,
    get_current_user,
    normalize_api_path,
    resolve_required_role,
    role_satisfies,
    verify_supabase_token,
)
from backend.app.database.session import get_db
from backend.app.main import create_app
from backend.app.schemas.auth import (
    ALLOWED_JOB_TITLES,
    ProfileResponse,
    ProfileUpdateRequest,
)

SUPABASE_URL = "https://example-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
TEST_USER_ID = str(uuid.uuid4())


@pytest.fixture(scope="module")
def es256_keys():
    """Generate an ES256 key pair for offline JWT signing tests."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key = private_key.public_key()
    return private_key, public_key


def _make_token(
    private_key,
    *,
    sub: str | None = TEST_USER_ID,
    email: str | None = "preetam@example.com",
    user_role: str | None = "viewer",
    user_metadata: dict | None = None,
    iss: str = ISSUER,
    aud: str = "authenticated",
    exp_offset_seconds: int = 300,
    algorithm: str = "ES256",
) -> str:
    payload: dict = {
        "iss": iss,
        "aud": aud,
        "exp": int(time.time()) + exp_offset_seconds,
    }
    if sub is not None:
        payload["sub"] = sub
    if email is not None:
        payload["email"] = email
    if user_role is not None:
        payload["user_role"] = user_role
    if user_metadata is not None:
        payload["user_metadata"] = user_metadata
    return jwt.encode(payload, private_key, algorithm=algorithm)


def _mock_jwk_client(public_key):
    client = MagicMock()
    signing_key = SimpleNamespace(key=public_key)
    client.get_signing_key_from_jwt.return_value = signing_key
    return client


def _make_request(
    method: str,
    path: str,
    *,
    authorization: str | None = None,
) -> Request:
    headers: list[tuple[bytes, bytes]] = []
    if authorization is not None:
        headers.append((b"authorization", authorization.encode("latin-1")))
    scope = {
        "type": "http",
        "method": method,
        "path": path,
        "headers": headers,
        "route": SimpleNamespace(path=path),
    }
    return Request(scope)


class _FakeResult:
    def __init__(self, row):
        self._row = row

    def first(self):
        return self._row


class _FakeSession:
    def __init__(self, row=None):
        self.row = row
        self.committed = False
        self.rolled_back = False
        self.last_sql = ""
        self.last_params: dict = {}

    def execute(self, statement, params=None):
        self.last_sql = str(statement)
        self.last_params = dict(params or {})
        if self.row is not None and "UPDATE public.profiles" in self.last_sql:
            self.row = SimpleNamespace(
                full_name=self.last_params.get("full_name", self.row.full_name),
                organisation=self.last_params.get("organisation", self.row.organisation),
                job_title=self.last_params.get("job_title", self.row.job_title),
            )
        return _FakeResult(self.row)

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


# ---------------------------------------------------------------------------
# Token verification tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_verify_valid_es256_token(es256_keys):
    private_key, public_key = es256_keys
    token = _make_token(private_key, user_role="planner")

    with (
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
    ):
        user = verify_supabase_token(token)

    assert user.id == TEST_USER_ID
    assert user.email == "preetam@example.com"
    assert user.role == "planner"


@pytest.mark.unit
def test_verify_token_ignores_user_metadata_role(es256_keys):
    private_key, public_key = es256_keys
    token = _make_token(
        private_key,
        user_role=None,
        user_metadata={"role": "admin"},
    )

    with (
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
    ):
        user = verify_supabase_token(token)

    assert user.role == "viewer"


@pytest.mark.unit
def test_verify_expired_token_returns_401(es256_keys):
    private_key, public_key = es256_keys
    token = _make_token(private_key, exp_offset_seconds=-60)

    with (
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        verify_supabase_token(token)

    assert exc_info.value.status_code == 401


@pytest.mark.unit
def test_verify_wrong_issuer_returns_401(es256_keys):
    private_key, public_key = es256_keys
    token = _make_token(private_key, iss="https://evil.example.com/auth/v1")

    with (
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        verify_supabase_token(token)

    assert exc_info.value.status_code == 401


@pytest.mark.unit
def test_verify_wrong_audience_returns_401(es256_keys):
    private_key, public_key = es256_keys
    token = _make_token(private_key, aud="wrong-audience")

    with (
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        verify_supabase_token(token)

    assert exc_info.value.status_code == 401


@pytest.mark.unit
def test_verify_wrong_signature_key_returns_401(es256_keys):
    private_key, _ = es256_keys
    other_public_key = ec.generate_private_key(ec.SECP256R1()).public_key()
    token = _make_token(private_key)

    with (
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(other_public_key),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        verify_supabase_token(token)

    assert exc_info.value.status_code == 401


@pytest.mark.unit
def test_verify_missing_sub_claim_returns_401(es256_keys):
    private_key, public_key = es256_keys
    token = _make_token(private_key, sub=None)

    with (
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        verify_supabase_token(token)

    assert exc_info.value.status_code == 401


@pytest.mark.unit
def test_verify_hs256_token_rejected_with_401(es256_keys):
    _, public_key = es256_keys
    token = _make_token(
        "super-secret-symmetric-key-for-test-only",
        algorithm="HS256",
    )

    with (
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        verify_supabase_token(token)

    assert exc_info.value.status_code == 401


@pytest.mark.unit
def test_verify_missing_supabase_url_returns_503(es256_keys):
    private_key, _ = es256_keys
    token = _make_token(private_key)

    with (
        patch("backend.app.core.security.get_supabase_url", return_value=""),
        pytest.raises(HTTPException) as exc_info,
    ):
        verify_supabase_token(token)

    assert exc_info.value.status_code == 503


# ---------------------------------------------------------------------------
# Role & RBAC enforcement tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(
    ("user_role", "required_role", "expected"),
    [
        ("viewer", "viewer", True),
        ("viewer", "planner", False),
        ("viewer", "admin", False),
        ("planner", "viewer", True),
        ("planner", "planner", True),
        ("planner", "admin", False),
        ("admin", "viewer", True),
        ("admin", "planner", True),
        ("admin", "admin", True),
    ],
)
def test_role_hierarchy_matrix(user_role, required_role, expected):
    assert role_satisfies(user_role, required_role) is expected


@pytest.mark.unit
@pytest.mark.parametrize(
    ("method", "path", "expected_role"),
    [
        ("GET", "/api/v1/health", None),
        ("GET", "/api/v1/auth/me", "viewer"),
        ("PATCH", "/api/v1/auth/me", "viewer"),
        ("GET", "/api/v1/graph", "viewer"),
        ("POST", "/api/v1/traversal", "viewer"),
        ("GET", "/api/warehouses", "viewer"),
        ("POST", "/api/v1/simulation/disrupt", "planner"),
        ("POST", "/api/disruptions", "planner"),
        ("POST", "/api/v1/recovery/generate", "planner"),
        ("DELETE", "/api/v1/node/{node_id}", "planner"),
        ("POST", "/api/v1/undo", "planner"),
        ("POST", "/api/v1/reset", "planner"),
        ("POST", "/api/v1/import/upload", "admin"),
        ("POST", "/api/v1/warehouses", "admin"),
        ("PUT", "/api/v1/warehouses/{warehouse_code}", "admin"),
        ("DELETE", "/api/v1/warehouses/{warehouse_code}", "admin"),
        ("POST", "/api/v1/graph/refresh", "admin"),
        ("POST", "/api/v1/unknown-write", "__DENY__"),
    ],
)
def test_resolve_required_role(method, path, expected_role):
    assert resolve_required_role(method, path) == expected_role


@pytest.mark.unit
def test_enforce_route_role_public_route_allows_no_token():
    request = _make_request("GET", "/api/v1/health")
    with patch("backend.app.core.security.is_auth_enabled", return_value=True):
        assert enforce_route_role(request) is None


@pytest.mark.unit
def test_enforce_route_role_missing_token_returns_401():
    request = _make_request("GET", "/api/v1/graph")
    with (
        patch("backend.app.core.security.is_auth_enabled", return_value=True),
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        pytest.raises(HTTPException) as exc_info,
    ):
        enforce_route_role(request)

    assert exc_info.value.status_code == 401


@pytest.mark.unit
@pytest.mark.parametrize(
    ("role", "method", "path", "allowed"),
    [
        ("viewer", "GET", "/api/v1/graph", True),
        ("viewer", "POST", "/api/v1/simulation/disrupt", False),
        ("viewer", "POST", "/api/v1/import/upload", False),
        ("planner", "GET", "/api/v1/graph", True),
        ("planner", "POST", "/api/v1/simulation/disrupt", True),
        ("planner", "POST", "/api/v1/import/upload", False),
        ("admin", "GET", "/api/v1/graph", True),
        ("admin", "POST", "/api/v1/simulation/disrupt", True),
        ("admin", "POST", "/api/v1/import/upload", True),
        ("admin", "POST", "/api/v1/warehouses", True),
    ],
)
def test_enforce_route_role_matrix(es256_keys, role, method, path, allowed):
    private_key, public_key = es256_keys
    token = _make_token(private_key, user_role=role)
    request = _make_request(method, path, authorization=f"Bearer {token}")

    with (
        patch("backend.app.core.security.is_auth_enabled", return_value=True),
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
    ):
        if allowed:
            user = enforce_route_role(request)
            assert user is not None
            assert user.role == role
        else:
            with pytest.raises(HTTPException) as exc_info:
                enforce_route_role(request)
            assert exc_info.value.status_code == 403


@pytest.mark.unit
def test_enforce_route_role_disabled_allows_request():
    request = _make_request("POST", "/api/v1/warehouses")
    with patch("backend.app.core.security.is_auth_enabled", return_value=False):
        assert enforce_route_role(request) is None


# ---------------------------------------------------------------------------
# Profile schema validation tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("job_title", ALLOWED_JOB_TITLES)
def test_profile_update_accepts_all_allowed_job_titles(job_title):
    payload = ProfileUpdateRequest(
        full_name="  Preetam Sharma  ",
        organisation="  Team PHOTON  ",
        job_title=job_title,
    )
    assert payload.full_name == "Preetam Sharma"
    assert payload.organisation == "Team PHOTON"
    assert payload.job_title == job_title


@pytest.mark.unit
@pytest.mark.parametrize(
    "bad_payload",
    [
        {"full_name": "A"},
        {"full_name": "   "},
        {"full_name": "x" * 81},
        {"full_name": None},
        {"organisation": "A"},
        {"organisation": "x" * 121},
        {"organisation": None},
        {"job_title": "CEO"},
        {"job_title": None},
        {"role": "admin"},
        {"id": TEST_USER_ID},
        {"email": "hacker@example.com"},
    ],
)
def test_profile_update_rejects_invalid_inputs(bad_payload):
    with pytest.raises(ValidationError):
        ProfileUpdateRequest.model_validate(bad_payload)


@pytest.mark.unit
def test_profile_response_contains_agreed_fields():
    resp = ProfileResponse(
        id=TEST_USER_ID,
        email="preetam@example.com",
        role="viewer",
        full_name="Preetam Sharma",
        organisation="Team PHOTON",
        job_title="Operations",
    )
    assert set(resp.model_dump().keys()) == {
        "id",
        "email",
        "role",
        "full_name",
        "organisation",
        "job_title",
    }


# ---------------------------------------------------------------------------
# /api/v1/auth/me endpoint tests
# ---------------------------------------------------------------------------


def _build_auth_test_client(fake_user: AuthenticatedUser, fake_db: _FakeSession) -> TestClient:
    test_app = FastAPI()
    test_app.include_router(auth_router, prefix="/api/v1")
    test_app.dependency_overrides[get_current_user] = lambda: fake_user
    test_app.dependency_overrides[get_db] = lambda: fake_db
    return TestClient(test_app)


@pytest.mark.unit
def test_get_me_returns_profile_and_jwt_role():
    fake_user = AuthenticatedUser(
        id=TEST_USER_ID,
        email="preetam@example.com",
        role="planner",
        claims={"sub": TEST_USER_ID, "user_role": "planner"},
    )
    fake_db = _FakeSession(
        row=SimpleNamespace(
            full_name="Preetam Sharma",
            organisation="Team PHOTON",
            job_title="Planner",
        )
    )
    client = _build_auth_test_client(fake_user, fake_db)

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 200
    assert response.json() == {
        "id": TEST_USER_ID,
        "email": "preetam@example.com",
        "role": "planner",
        "full_name": "Preetam Sharma",
        "organisation": "Team PHOTON",
        "job_title": "Planner",
    }


@pytest.mark.unit
def test_get_me_returns_404_when_profile_missing():
    fake_user = AuthenticatedUser(
        id=TEST_USER_ID,
        email="preetam@example.com",
        role="viewer",
        claims={"sub": TEST_USER_ID},
    )
    client = _build_auth_test_client(fake_user, _FakeSession(row=None))

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 404


@pytest.mark.unit
def test_get_me_returns_401_for_invalid_uuid():
    fake_user = AuthenticatedUser(
        id="not-a-uuid",
        email="preetam@example.com",
        role="viewer",
        claims={"sub": "not-a-uuid"},
    )
    client = _build_auth_test_client(fake_user, _FakeSession())

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


@pytest.mark.unit
def test_patch_me_updates_allowed_fields_only():
    fake_user = AuthenticatedUser(
        id=TEST_USER_ID,
        email="preetam@example.com",
        role="viewer",
        claims={"sub": TEST_USER_ID},
    )
    fake_db = _FakeSession(
        row=SimpleNamespace(
            full_name="Old Name",
            organisation="Old Org",
            job_title="Other",
        )
    )
    client = _build_auth_test_client(fake_user, fake_db)

    response = client.patch(
        "/api/v1/auth/me",
        json={"full_name": "  Preetam Updated  ", "job_title": "Warehouse"},
    )

    assert response.status_code == 200
    assert fake_db.committed is True
    assert response.json() == {
        "id": TEST_USER_ID,
        "email": "preetam@example.com",
        "role": "viewer",
        "full_name": "Preetam Updated",
        "organisation": "Old Org",
        "job_title": "Warehouse",
    }


@pytest.mark.unit
def test_patch_me_empty_body_returns_400():
    fake_user = AuthenticatedUser(
        id=TEST_USER_ID,
        email="preetam@example.com",
        role="viewer",
        claims={"sub": TEST_USER_ID},
    )
    client = _build_auth_test_client(fake_user, _FakeSession())

    response = client.patch("/api/v1/auth/me", json={})

    assert response.status_code == 400


@pytest.mark.unit
def test_patch_me_rejects_role_field_with_422():
    fake_user = AuthenticatedUser(
        id=TEST_USER_ID,
        email="preetam@example.com",
        role="viewer",
        claims={"sub": TEST_USER_ID},
    )
    client = _build_auth_test_client(fake_user, _FakeSession())

    response = client.patch("/api/v1/auth/me", json={"role": "admin"})

    assert response.status_code == 422


@pytest.mark.unit
def test_patch_me_returns_404_when_profile_missing():
    fake_user = AuthenticatedUser(
        id=TEST_USER_ID,
        email="preetam@example.com",
        role="viewer",
        claims={"sub": TEST_USER_ID},
    )
    fake_db = _FakeSession(row=None)
    client = _build_auth_test_client(fake_user, fake_db)

    response = client.patch("/api/v1/auth/me", json={"full_name": "Preetam"})

    assert response.status_code == 404
    assert fake_db.rolled_back is True


# ---------------------------------------------------------------------------
# App-level route tests against create_app()
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_create_app_exposes_auth_me_routes():
    app = create_app()
    paths = app.openapi()["paths"]
    assert "/api/v1/auth/me" in paths
    assert "get" in paths["/api/v1/auth/me"]
    assert "patch" in paths["/api/v1/auth/me"]


@pytest.mark.unit
def test_create_app_get_me_without_token_returns_401():
    app = create_app()
    client = TestClient(app)

    with (
        patch("backend.app.core.security.is_auth_enabled", return_value=True),
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
    ):
        response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


@pytest.mark.unit
def test_create_app_get_and_patch_me_with_valid_token(es256_keys):
    private_key, public_key = es256_keys
    token = _make_token(private_key, user_role="viewer")
    fake_db = _FakeSession(
        row=SimpleNamespace(
            full_name="Preetam Sharma",
            organisation="Team PHOTON",
            job_title="Operations",
        )
    )

    app = create_app()
    previous_get_db = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        client = TestClient(app)
        headers = {"Authorization": f"Bearer {token}"}
        with (
            patch("backend.app.core.security.is_auth_enabled", return_value=True),
            patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
            patch(
                "backend.app.core.security._get_jwk_client",
                return_value=_mock_jwk_client(public_key),
            ),
        ):
            get_resp = client.get("/api/v1/auth/me", headers=headers)
            patch_resp = client.patch(
                "/api/v1/auth/me",
                headers=headers,
                json={"full_name": "Preetam Kumar", "job_title": "Planner"},
            )
    finally:
        if previous_get_db is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_get_db

    assert get_resp.status_code == 200
    assert get_resp.json() == {
        "id": TEST_USER_ID,
        "email": "preetam@example.com",
        "role": "viewer",
        "full_name": "Preetam Sharma",
        "organisation": "Team PHOTON",
        "job_title": "Operations",
    }
    assert patch_resp.status_code == 200
    assert fake_db.committed is True
    assert patch_resp.json() == {
        "id": TEST_USER_ID,
        "email": "preetam@example.com",
        "role": "viewer",
        "full_name": "Preetam Kumar",
        "organisation": "Team PHOTON",
        "job_title": "Planner",
    }


@pytest.mark.unit
def test_can_apply_graph_state_cookie_role_gate(es256_keys):
    """Graph state cookies only apply when auth is disabled or user is planner/admin."""
    private_key, public_key = es256_keys
    viewer_tok = _make_token(private_key, user_role="viewer")
    planner_tok = _make_token(private_key, user_role="planner")
    admin_tok = _make_token(private_key, user_role="admin")

    with patch("backend.app.core.security.is_auth_enabled", return_value=False):
        assert can_apply_graph_state_cookie(_make_request("GET", "/api/v1/graph")) is True

    with (
        patch("backend.app.core.security.is_auth_enabled", return_value=True),
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
    ):
        assert can_apply_graph_state_cookie(_make_request("GET", "/api/v1/graph")) is False
        assert (
            can_apply_graph_state_cookie(
                _make_request("GET", "/api/v1/graph", authorization="Bearer invalid.jwt.here")
            )
            is False
        )
        assert (
            can_apply_graph_state_cookie(
                _make_request("GET", "/api/v1/graph", authorization=f"Bearer {viewer_tok}")
            )
            is False
        )
        assert (
            can_apply_graph_state_cookie(
                _make_request("GET", "/api/v1/graph", authorization=f"Bearer {planner_tok}")
            )
            is True
        )
        assert (
            can_apply_graph_state_cookie(
                _make_request("GET", "/api/v1/graph", authorization=f"Bearer {admin_tok}")
            )
            is True
        )


@pytest.mark.unit
def test_resolve_required_role_auth_me_trailing_slash_and_unlisted_writes():
    """Verify /auth/me rules, trailing slash normalization, and deny-by-default unlisted writes."""
    assert normalize_api_path("/api/v1/auth/me/") == "/auth/me"
    assert normalize_api_path("/api/graph/") == "/graph"
    assert resolve_required_role("GET", "/api/v1/auth/me") == "viewer"
    assert resolve_required_role("PATCH", "/api/v1/auth/me") == "viewer"
    assert resolve_required_role("POST", "/api/v1/unknown-write") == _DENY_RULE
    assert resolve_required_role("DELETE", "/api/unknown-write/") == _DENY_RULE
    assert resolve_required_role("GET", "/api/v1/unknown-read") == "viewer"


@pytest.mark.unit
def test_verify_supabase_token_jwks_connection_error_and_role_fallback(es256_keys):
    """JWKS connection errors return 503 safely; unknown roles fall back to viewer; blank sub returns 401."""
    private_key, public_key = es256_keys
    valid_unknown_role = _make_token(private_key, user_role="superadmin")
    blank_sub_token = _make_token(private_key, sub="   ", user_role="admin")

    failing_jwk = MagicMock()
    failing_jwk.get_signing_key_from_jwt.side_effect = jwt.exceptions.PyJWKClientConnectionError(
        "timeout connecting to jwks"
    )

    with (
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch("backend.app.core.security._get_jwk_client", return_value=failing_jwk),
    ):
        with pytest.raises(HTTPException) as exc_info:
            verify_supabase_token(valid_unknown_role)
        assert exc_info.value.status_code == 503
        assert SUPABASE_URL not in str(exc_info.value.detail)

    with (
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
    ):
        user = verify_supabase_token(valid_unknown_role)
        assert user.role == "viewer"

        with pytest.raises(HTTPException) as blank_exc:
            verify_supabase_token(blank_sub_token)
        assert blank_exc.value.status_code == 401

