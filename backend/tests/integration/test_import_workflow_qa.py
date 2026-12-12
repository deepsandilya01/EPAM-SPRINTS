"""IMP-01..IMP-12 workflow tests (service + FastAPI, in-memory committed store).

Complements ``test_import_persistence.py`` (SQL-level Replace/Update/rollback).
These tests drive the public ``/api/import/*`` contract end-to-end and assert:

* IMP-06  preview shows counts / errors / warnings; blocking errors gate execution
* IMP-07  Replace needs explicit confirmation + non-empty scope, and honours scope
* IMP-08  Update = upsert on stable IDs, idempotent, preserves untouched rows
* IMP-09  failed execution rolls back the committed store and the graph
* IMP-10  import history records every job with mode, status and counts
* IMP-11  failed / invalid imports never mutate the live NetworkX graph
* IMP-12  Sprint 2 SUP-01 benchmark (PART-05 @ 8.0h, ORD-01/02, dT=+3.0h) is unaffected
"""

from __future__ import annotations

import pytest

from backend.app.services.import_service import import_service

BASELINE_NODES = 19


@pytest.fixture(autouse=True)
def _reset_import_state():
    import_service.reset_committed_store()
    yield
    import_service.reset_committed_store()


def _upload(client, name: str, content: bytes):
    res = client.post("/api/import/upload", files={"file": (name, content, "text/csv")})
    return res


def _stage(client, name: str, content: bytes) -> str:
    res = _upload(client, name, content)
    assert res.status_code == 201, res.get_json()
    return res.get_json()["import_id"]


def _node_count(client) -> int:
    return len(client.get("/api/graph").get_json()["nodes"])


def _assert_sup01_benchmark(client) -> None:
    body = client.get("/api/v1/simulation/benchmark").get_json()
    assert body["stockout"]["part_id"] == "PART-05"
    assert body["stockout"]["stockout_hour"] == 8.0
    assert sorted(o["order_id"] if isinstance(o, dict) else o for o in body["stockout"]["breached_orders"]) == [
        "ORD-01",
        "ORD-02",
    ]
    assert body["intervention"]["delta_t_hours"] == 3.0
    assert body["intervention"]["status"] == "FEASIBLE"


# --------------------------------------------------------------------------- #
# Upload / contract-level rejection (IMP-04 at the HTTP layer)
# --------------------------------------------------------------------------- #
@pytest.mark.integration
class TestUploadContract:
    @pytest.mark.parametrize("name,body", [("x.json", b"{}"), ("x.txt", b"hi"), ("e.csv", b"")])
    def test_bad_uploads_return_400(self, app_client, name, body):
        assert _upload(app_client, name, body).status_code == 400

    def test_corrupt_xlsx_returns_400(self, app_client):
        res = app_client.post(
            "/api/import/upload",
            files={"file": ("x.xlsx", b"not-a-zip", "application/octet-stream")},
        )
        assert res.status_code == 400

    @pytest.mark.parametrize(
        "method,path",
        [
            ("get", "/api/import/IMP-NOPE/preview"),
            ("get", "/api/import/IMP-NOPE/errors"),
        ],
    )
    def test_unknown_import_id_returns_404(self, app_client, method, path):
        assert getattr(app_client, method)(path).status_code == 404

    def test_execute_unknown_import_returns_404(self, app_client):
        res = app_client.post("/api/import/IMP-NOPE/execute", json={"mode": "UPDATE"})
        assert res.status_code == 404

    def test_validate_without_import_id_returns_422(self, app_client):
        assert app_client.post("/api/import/validate").status_code == 422

    def test_upload_alone_does_not_change_graph_or_store(self, app_client):
        before = _node_count(app_client)
        _stage(app_client, "suppliers.csv", b"supplier_id,name\nSUP-60,Staged Only\n")
        assert _node_count(app_client) == before == BASELINE_NODES
        assert "SUP-60" not in import_service._committed_store.get("suppliers", {})


# --------------------------------------------------------------------------- #
# IMP-06 / IMP-11  Blocking errors gate execution, graph protected
# --------------------------------------------------------------------------- #
@pytest.mark.integration
class TestBlockingGate:
    def test_execute_is_refused_when_validation_has_blocking_errors(self, app_client):
        iid = _stage(app_client, "suppliers.csv", b"supplier_id,name\nS1,A\nS1,B\n")
        val = app_client.post("/api/import/validate", json={"import_id": iid}).get_json()
        assert val["is_valid"] is False and val["can_execute"] is False

        res = app_client.post(f"/api/import/{iid}/execute", json={"mode": "UPDATE"})
        assert res.status_code == 422
        assert _node_count(app_client) == BASELINE_NODES
        assert "S1" not in import_service._committed_store.get("suppliers", {})

    def test_execute_without_explicit_validate_still_validates_first(self, app_client):
        iid = _stage(app_client, "suppliers.csv", b"supplier_id,name,recovery_lead_time_hours\nS1,A,-5\n")
        res = app_client.post(f"/api/import/{iid}/execute", json={"mode": "UPDATE"})
        assert res.status_code == 422

    def test_errors_endpoint_lists_blocking_and_warning_items(self, app_client):
        iid = _stage(app_client, "parts.csv", b"part_id,name,stock_on_hand\nP-A,Zero,0\nP-A,Dup,5\n")
        app_client.post("/api/import/validate", json={"import_id": iid})
        body = app_client.get(f"/api/import/{iid}/errors").get_json()
        assert body["blocking_error_count"] == 1 and body["warning_count"] == 1
        assert body["errors"][0]["code"] == "DUPLICATE_ID"
        assert body["warnings"][0]["code"] == "ZERO_STOCK_WARNING"

    def test_warning_only_import_can_still_be_committed(self, app_client):
        iid = _stage(app_client, "parts.csv", b"part_id,name,stock_on_hand\nPART-70,Zero Stock,0\n")
        val = app_client.post("/api/import/validate", json={"import_id": iid}).get_json()
        assert val["is_valid"] and val["can_execute"] and val["warning_count"] == 1
        res = app_client.post(f"/api/import/{iid}/execute", json={"mode": "UPDATE"})
        assert res.status_code == 200 and res.get_json()["committed"] is True

    def test_strict_warnings_blocks_execute_flag(self, app_client):
        iid = _stage(app_client, "parts.csv", b"part_id,name,stock_on_hand\nPART-71,Zero,0\n")
        val = app_client.post(
            "/api/import/validate", json={"import_id": iid, "strict_warnings": True}
        ).get_json()
        assert val["is_valid"] is True and val["can_execute"] is False


# --------------------------------------------------------------------------- #
# IMP-08  Update (upsert)
# --------------------------------------------------------------------------- #
@pytest.mark.integration
class TestUpdateMode:
    def test_update_inserts_new_and_updates_existing_without_deleting(self, app_client):
        iid = _stage(
            app_client,
            "suppliers.csv",
            b"supplier_id,name,location,recovery_lead_time_hours\n"
            b"SUP-01,Apex Renamed,Pune,6\n"
            b"SUP-61,Brand New,Nashik,2\n",
        )
        res = app_client.post(f"/api/import/{iid}/execute", json={"mode": "UPDATE"}).get_json()

        assert (res["rows_inserted"], res["rows_updated"], res["rows_deleted"]) == (1, 1, 0)
        store = import_service._committed_store["suppliers"]
        assert store["SUP-01"]["name"] == "Apex Renamed"
        assert "SUP-02" in store, "Update must not delete rows absent from the file"
        assert _node_count(app_client) == BASELINE_NODES + 1

    def test_update_is_idempotent(self, app_client):
        csv = b"supplier_id,name\nSUP-62,Idem\n"
        first = app_client.post(
            f"/api/import/{_stage(app_client, 'suppliers.csv', csv)}/execute", json={"mode": "UPDATE"}
        ).get_json()
        second = app_client.post(
            f"/api/import/{_stage(app_client, 'suppliers.csv', csv)}/execute", json={"mode": "UPDATE"}
        ).get_json()
        assert first["rows_inserted"] == 1
        assert (second["rows_inserted"], second["rows_updated"]) == (0, 1)
        assert _node_count(app_client) == BASELINE_NODES + 1

    def test_preview_predicts_insert_and_update_counts(self, app_client):
        iid = _stage(app_client, "suppliers.csv", b"supplier_id,name\nSUP-01,X\nSUP-63,Y\n")
        prev = app_client.get(f"/api/import/{iid}/preview").get_json()
        ent = prev["entities"][0]
        assert (ent["inserts"], ent["updates"]) == (1, 1)
        assert prev["replace_requires_confirmation"] is True


# --------------------------------------------------------------------------- #
# IMP-07  Replace (confirmation + scope)
# --------------------------------------------------------------------------- #
@pytest.mark.integration
class TestReplaceMode:
    def test_replace_without_confirmation_is_refused(self, app_client):
        iid = _stage(app_client, "suppliers.csv", b"supplier_id,name\nSUP-64,R\n")
        res = app_client.post(f"/api/import/{iid}/execute", json={"mode": "REPLACE"})
        assert res.status_code == 422 and "confirm" in res.get_json()["error"].lower()
        assert len(import_service._committed_store["suppliers"]) == 2

    def test_replace_with_confirmation_but_empty_scope_is_refused(self, app_client):
        iid = _stage(app_client, "suppliers.csv", b"supplier_id,name\nSUP-65,R\n")
        res = app_client.post(
            f"/api/import/{iid}/execute",
            json={"mode": "REPLACE", "confirm_replace": True, "replace_scope": []},
        )
        assert res.status_code == 422

    def test_replace_limited_to_named_scope_leaves_other_entities_alone(self, app_client):
        parts_before = dict(import_service._committed_store["parts"])
        iid = _stage(app_client, "suppliers.csv", b"supplier_id,name\nSUP-66,Only One\n")
        res = app_client.post(
            f"/api/import/{iid}/execute",
            json={"mode": "REPLACE", "confirm_replace": True, "replace_scope": ["suppliers"]},
        ).get_json()

        assert res["committed"] is True and res["rows_deleted"] == 2 and res["rows_inserted"] == 1
        assert set(import_service._committed_store["suppliers"]) == {"SUP-66"}
        assert import_service._committed_store["parts"] == parts_before

    def test_replace_scope_for_entity_not_in_file_deletes_nothing(self, app_client):
        iid = _stage(app_client, "suppliers.csv", b"supplier_id,name\nSUP-67,Keep Others\n")
        res = app_client.post(
            f"/api/import/{iid}/execute",
            json={"mode": "REPLACE", "confirm_replace": True, "replace_scope": ["customers"]},
        ).get_json()
        assert res["rows_deleted"] == 0
        assert {"SUP-01", "SUP-02", "SUP-67"} <= set(import_service._committed_store["suppliers"])


# --------------------------------------------------------------------------- #
# IMP-09 / IMP-11  Rollback and graph protection on failed execution
# --------------------------------------------------------------------------- #
@pytest.mark.integration
class TestRollback:
    def test_failure_during_commit_restores_store_and_graph(self, app_client, monkeypatch):
        import copy

        snapshot = copy.deepcopy(import_service._committed_store)
        iid = _stage(app_client, "suppliers.csv", b"supplier_id,name\nSUP-68,Will Roll Back\n")

        def boom(*_a, **_kw):
            raise RuntimeError("simulated graph refresh failure")

        monkeypatch.setattr(import_service, "_refresh_graph_after_commit", boom)
        res = app_client.post(
            f"/api/import/{iid}/execute",
            json={"mode": "REPLACE", "confirm_replace": True, "replace_scope": ["suppliers"]},
        )
        monkeypatch.undo()

        assert res.status_code == 500
        assert import_service._committed_store == snapshot, "committed store must be restored"
        assert _node_count(app_client) == BASELINE_NODES

        hist = app_client.get("/api/import/history").get_json()["items"][0]
        assert hist["import_id"] == iid and hist["status"] == "ROLLED_BACK"
        assert hist["graph_refreshed"] is False

    def test_graph_is_only_refreshed_after_successful_commit(self, app_client, monkeypatch):
        calls = []
        real = import_service._refresh_graph_after_commit
        monkeypatch.setattr(
            import_service, "_refresh_graph_after_commit", lambda: calls.append(1) or real()
        )
        bad = _stage(app_client, "suppliers.csv", b"supplier_id,name\nS1,A\nS1,B\n")
        app_client.post(f"/api/import/{bad}/execute", json={"mode": "UPDATE"})
        assert calls == [], "invalid import must never trigger a graph refresh"

        good = _stage(app_client, "suppliers.csv", b"supplier_id,name\nSUP-69,Ok\n")
        app_client.post(f"/api/import/{good}/execute", json={"mode": "UPDATE"})
        assert calls == [1]


# --------------------------------------------------------------------------- #
# IMP-10  History
# --------------------------------------------------------------------------- #
@pytest.mark.integration
class TestHistory:
    def test_history_lists_jobs_newest_first_with_status_and_counts(self, app_client):
        ok = _stage(app_client, "suppliers.csv", b"supplier_id,name\nSUP-80,Hist OK\n")
        app_client.post(f"/api/import/{ok}/execute", json={"mode": "UPDATE"})
        bad = _stage(app_client, "suppliers.csv", b"supplier_id,name\nS1,A\nS1,B\n")
        app_client.post("/api/import/validate", json={"import_id": bad})

        items = app_client.get("/api/import/history").get_json()["items"]
        by_id = {i["import_id"]: i for i in items}
        assert items[0]["import_id"] == bad
        assert by_id[ok]["status"] == "COMMITTED" and by_id[ok]["rows_inserted"] == 1
        assert by_id[bad]["status"] == "VALIDATION_FAILED" and by_id[bad]["blocking_error_count"] == 1
        assert by_id[bad]["graph_refreshed"] is False

    @pytest.mark.xfail(
        strict=True,
        reason="DEFECT DEF-03: a COMMITTED import can be executed again (even in another mode); the "
        "same history row is then overwritten (REPLACE -> UPDATE), losing the audit trail.",
    )
    def test_committed_import_cannot_be_executed_twice(self, app_client):
        iid = _stage(app_client, "suppliers.csv", b"supplier_id,name\nSUP-81,Once\n")
        app_client.post(
            f"/api/import/{iid}/execute",
            json={"mode": "REPLACE", "confirm_replace": True, "replace_scope": ["suppliers"]},
        )
        again = app_client.post(f"/api/import/{iid}/execute", json={"mode": "UPDATE"})
        assert again.status_code in (409, 422)


# --------------------------------------------------------------------------- #
# IMP-12  Sprint 2 benchmark regression
# --------------------------------------------------------------------------- #
@pytest.mark.integration
@pytest.mark.regression
class TestSprint2Regression:
    def test_benchmark_unchanged_at_baseline(self, app_client):
        _assert_sup01_benchmark(app_client)

    def test_benchmark_unchanged_after_unrelated_update_import(self, app_client):
        iid = _stage(app_client, "suppliers.csv", b"supplier_id,name\nSUP-90,Unrelated\n")
        assert app_client.post(f"/api/import/{iid}/execute", json={"mode": "UPDATE"}).status_code == 200
        _assert_sup01_benchmark(app_client)

    def test_benchmark_unchanged_after_rejected_import(self, app_client):
        iid = _stage(app_client, "suppliers.csv", b"supplier_id,name\nSUP-01,A\nSUP-01,B\n")
        assert app_client.post(f"/api/import/{iid}/execute", json={"mode": "UPDATE"}).status_code == 422
        _assert_sup01_benchmark(app_client)
