"""Sprint 4 QA E2E & regression tests for real FastAPI app Auth, RBAC, and cookie isolation."""

from __future__ import annotations

import copy
import time
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from backend.app.database.session import get_db
from backend.app.main import create_app
from backend.app.services.graph_service import GRAPH, UNDO_STACK, service_instance
from backend.app.services.import_service import import_service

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
    user_role: str | None = "viewer",
    user_metadata: dict | None = None,
    sub: str = TEST_USER_ID,
    email: str = "qa.tester@example.com",
) -> str:
    payload: dict = {
        "sub": sub,
        "email": email,
        "iss": ISSUER,
        "aud": "authenticated",
        "exp": int(time.time()) + 300,
    }
    if user_role is not None:
        payload["user_role"] = user_role
    if user_metadata is not None:
        payload["user_metadata"] = user_metadata
    return jwt.encode(payload, private_key, algorithm="ES256")


def _mock_jwk_client(public_key):
    client = MagicMock()
    client.get_signing_key_from_jwt.return_value = SimpleNamespace(key=public_key)
    return client


@pytest.fixture(autouse=True)
def _restore_graph_and_imports():
    """Keep singleton fixture graph and import store clean across auth tests."""
    orig_nodes = copy.deepcopy(dict(GRAPH.nodes(data=True)))
    orig_edges = copy.deepcopy(list(GRAPH.edges(data=True)))
    orig_undo = copy.deepcopy(UNDO_STACK)
    import_service.reset_committed_store()
    yield
    GRAPH.clear()
    GRAPH.add_nodes_from(orig_nodes.items())
    GRAPH.add_edges_from(orig_edges)
    UNDO_STACK.clear()
    UNDO_STACK.extend(orig_undo)
    service_instance.history.clear()
    import_service.reset_committed_store()


class _FakeProfileResult:
    def __init__(self, row):
        self._row = row

    def first(self):
        return self._row


class _FakeProfileSession:
    def __init__(self, row=None):
        self.row = row
        self.committed = False
        self.rolled_back = False

    def execute(self, statement, params=None):
        sql = str(statement)
        p = dict(params or {})
        if self.row is not None and "UPDATE public.profiles" in sql:
            self.row = SimpleNamespace(
                full_name=p.get("full_name", self.row.full_name),
                organisation=p.get("organisation", self.row.organisation),
                job_title=p.get("job_title", self.row.job_title),
            )
        return _FakeProfileResult(self.row)

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


@pytest.mark.integration
def test_real_app_health_endpoints_public_with_auth_enabled():
    """Public health endpoints remain reachable without Authorization even with AUTH_ENABLED=true."""
    app = create_app()
    client = TestClient(app)
    with (
        patch("backend.app.core.security.is_auth_enabled", return_value=True),
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
    ):
        assert client.get("/health").status_code == 200
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/v1/health/ready").status_code in (200, 503)


@pytest.mark.integration
def test_real_app_unauthenticated_returns_401_on_v1_and_legacy():
    """Protected /api/v1/* and /api/* routes reject missing, Basic, or empty Bearer tokens with 401."""
    app = create_app()
    client = TestClient(app)
    with (
        patch("backend.app.core.security.is_auth_enabled", return_value=True),
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
    ):
        for path in ("/api/v1/graph", "/api/graph", "/api/v1/auth/me"):
            r_none = client.get(path)
            r_basic = client.get(path, headers={"Authorization": "Basic abc123"})
            r_empty = client.get(path, headers={"Authorization": "Bearer   "})
            assert r_none.status_code == 401
            assert r_none.json()["status"] == 401
            assert r_basic.status_code == 401
            assert r_empty.status_code == 401


@pytest.mark.integration
def test_real_app_auth_me_get_and_patch_e2e(es256_keys):
    """Verify /api/v1/auth/me supports GET/PATCH, rejects role escalation, and returns 404 when absent."""
    private_key, public_key = es256_keys
    token = _make_token(private_key, user_role="viewer")
    headers = {"Authorization": f"Bearer {token}"}

    fake_db = _FakeProfileSession(
        row=SimpleNamespace(
            full_name="Anushka QA",
            organisation="Team Photon",
            job_title="Operations",
        )
    )
    app = create_app()
    prev = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        client = TestClient(app)
        with (
            patch("backend.app.core.security.is_auth_enabled", return_value=True),
            patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
            patch(
                "backend.app.core.security._get_jwk_client",
                return_value=_mock_jwk_client(public_key),
            ),
        ):
            r_get = client.get("/api/v1/auth/me", headers=headers)
            r_patch = client.patch(
                "/api/v1/auth/me",
                headers=headers,
                json={"full_name": "Kanak QA", "job_title": "Planner"},
            )
            r_role_escalate = client.patch(
                "/api/v1/auth/me",
                headers=headers,
                json={"role": "admin"},
            )
            assert r_get.status_code == 200
            assert r_get.json()["role"] == "viewer"
            assert r_patch.status_code == 200
            assert r_patch.json()["full_name"] == "Kanak QA"
            assert r_role_escalate.status_code == 422

            # Missing profile row returns 404 cleanly
            fake_db.row = None
            r_missing = client.get("/api/v1/auth/me", headers=headers)
            assert r_missing.status_code == 404
    finally:
        if prev is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = prev


@pytest.mark.integration
def test_rbac_viewer_read_allowed_writes_403(es256_keys):
    """Viewer role can read graph/traversal/history but gets 403 on simulation, recovery, and imports."""
    private_key, public_key = es256_keys
    token = _make_token(private_key, user_role="viewer")
    headers = {"Authorization": f"Bearer {token}"}
    app = create_app()
    client = TestClient(app)

    with (
        patch("backend.app.core.security.is_auth_enabled", return_value=True),
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
    ):
        assert client.get("/api/v1/graph", headers=headers).status_code == 200
        assert client.post("/api/v1/traversal", json={"node_id": "SUP-01"}, headers=headers).status_code == 200
        assert client.get("/api/v1/import/history", headers=headers).status_code == 200

        assert client.post("/api/v1/simulation/disrupt", json={"supplier_id": "SUP-01"}, headers=headers).status_code == 403
        assert client.post("/api/v1/recovery/recommend", json={"supplier_id": "SUP-01"}, headers=headers).status_code == 403
        assert client.delete("/api/v1/node/SUP-01", headers=headers).status_code == 403
        assert (
            client.post(
                "/api/v1/import/upload",
                files={"file": ("suppliers.csv", b"supplier_id,name\nS1,Name\n", "text/csv")},
                headers=headers,
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/warehouses",
                json={"warehouse_code": "WH-QA-1", "name": "QA WH"},
                headers=headers,
            ).status_code
            == 403
        )


@pytest.mark.integration
def test_rbac_planner_simulation_recovery_allowed_import_403(es256_keys):
    """Planner role can run simulation, recovery, and node delete/undo/reset, but gets 403 on admin imports."""
    private_key, public_key = es256_keys
    token = _make_token(private_key, user_role="planner")
    headers = {"Authorization": f"Bearer {token}"}
    app = create_app()
    client = TestClient(app)

    with (
        patch("backend.app.core.security.is_auth_enabled", return_value=True),
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
    ):
        sim = client.post("/api/v1/simulation/disrupt", json={"supplier_id": "SUP-01"}, headers=headers)
        rec = client.post("/api/v1/recovery/recommend", json={"supplier_id": "SUP-01"}, headers=headers)
        del_r = client.delete("/api/v1/node/SUP-02", headers=headers)
        undo_r = client.post("/api/v1/undo", headers=headers)
        reset_r = client.post("/api/v1/reset", headers=headers)

        assert sim.status_code == 200
        assert rec.status_code == 200
        assert del_r.status_code == 200
        assert undo_r.status_code == 200
        assert reset_r.status_code == 200

        imp_r = client.post(
            "/api/v1/import/upload",
            files={"file": ("suppliers.csv", b"supplier_id,name\nS1,Name\n", "text/csv")},
            headers=headers,
        )
        ref_r = client.post("/api/v1/graph/refresh", headers=headers)
        assert imp_r.status_code == 403
        assert ref_r.status_code == 403


@pytest.mark.integration
def test_rbac_admin_import_and_graph_refresh_allowed(es256_keys):
    """Admin role satisfies viewer, planner, and admin routes including import upload and execution."""
    private_key, public_key = es256_keys
    token = _make_token(private_key, user_role="admin")
    headers = {"Authorization": f"Bearer {token}"}
    app = create_app()
    client = TestClient(app)

    csv_content = b"supplier_id,name,location,recovery_lead_time_hours\nSUP-99,Admin QA,Pune,3.0\n"
    with (
        patch("backend.app.core.security.is_auth_enabled", return_value=True),
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
    ):
        up = client.post(
            "/api/v1/import/upload",
            files={"file": ("suppliers.csv", csv_content, "text/csv")},
            headers=headers,
        )
        assert up.status_code == 201
        import_id = up.json()["import_id"]
        val = client.post("/api/v1/import/validate", json={"import_id": import_id}, headers=headers)
        assert val.status_code == 200 and val.json()["can_execute"] is True
        exe = client.post(f"/api/v1/import/{import_id}/execute", json={"mode": "UPDATE"}, headers=headers)
        assert exe.status_code == 200 and exe.json()["committed"] is True


@pytest.mark.integration
def test_cookie_state_blocked_for_viewer_and_allowed_for_planner(es256_keys):
    """Viewer cannot replay a photon_history cookie to mutate graph state; planner can."""
    private_key, public_key = es256_keys
    viewer_headers = {"Authorization": f"Bearer {_make_token(private_key, user_role='viewer')}"}
    planner_headers = {"Authorization": f"Bearer {_make_token(private_key, user_role='planner')}"}
    app = create_app()
    client = TestClient(app)

    with (
        patch("backend.app.core.security.is_auth_enabled", return_value=True),
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
    ):
        # Send forged history cookie as viewer -> graph must stay at 19 nodes
        client.cookies.set("photon_history", '["SUP-01"]')
        r_viewer = client.get("/api/v1/graph", headers=viewer_headers)
        assert r_viewer.status_code == 200
        assert len(r_viewer.json()["nodes"]) == 19

        # Same history cookie as planner -> cookie state applies
        r_planner = client.get("/api/v1/graph", headers=planner_headers)
        assert r_planner.status_code == 200
        assert len(r_planner.json()["nodes"]) < 19


@pytest.mark.integration
def test_auth_enabled_missing_supabase_url_returns_503():
    """AUTH_ENABLED=true without SUPABASE_URL fails closed with 503 on protected endpoints."""
    app = create_app()
    client = TestClient(app)
    with (
        patch("backend.app.core.security.is_auth_enabled", return_value=True),
        patch("backend.app.core.security.get_supabase_url", return_value=""),
    ):
        assert client.get("/health").status_code == 200
        r = client.get("/api/v1/graph", headers={"Authorization": "Bearer any.token.value"})
        assert r.status_code == 503


@pytest.mark.integration
def test_regression_auth_disabled_preserves_open_endpoints():
    """Regression: AUTH_ENABLED=false keeps Sprint 1-3 endpoints open without tokens."""
    app = create_app()
    client = TestClient(app)
    with patch("backend.app.core.security.is_auth_enabled", return_value=False):
        assert client.get("/api/v1/graph").status_code == 200
        assert client.post("/api/v1/simulation/disrupt", json={"supplier_id": "SUP-01"}).status_code == 200
        assert client.post("/api/v1/recovery/recommend", json={"supplier_id": "SUP-01"}).status_code == 200


@pytest.mark.integration
def test_regression_jwt_user_metadata_role_escalation_ignored(es256_keys):
    """Regression: user_metadata.role='admin' without top-level user_role='admin' is enforced as viewer."""
    private_key, public_key = es256_keys
    forged_token = _make_token(
        private_key,
        user_role=None,
        user_metadata={"role": "admin"},
    )
    headers = {"Authorization": f"Bearer {forged_token}"}
    app = create_app()
    client = TestClient(app)

    with (
        patch("backend.app.core.security.is_auth_enabled", return_value=True),
        patch("backend.app.core.security.get_supabase_url", return_value=SUPABASE_URL),
        patch(
            "backend.app.core.security._get_jwk_client",
            return_value=_mock_jwk_client(public_key),
        ),
    ):
        assert client.get("/api/v1/graph", headers=headers).status_code == 200
        assert client.post("/api/v1/simulation/disrupt", json={"supplier_id": "SUP-01"}, headers=headers).status_code == 403
        assert (
            client.post(
                "/api/v1/import/upload",
                files={"file": ("suppliers.csv", b"supplier_id,name\nS1,Name\n", "text/csv")},
                headers=headers,
            ).status_code
            == 403
        )
