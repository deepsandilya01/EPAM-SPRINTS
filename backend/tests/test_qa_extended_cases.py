"""
Extended QA test cases for RE:Flow (Team PHOTON) backend.

Purpose
-------
The existing suite (212 tests) already covers the happy paths. This file adds
cases for the areas that had the lowest coverage or no negative-path checks:

    TC-TRV  Traversal API (/api/downstream, /api/impact, /api/traversal)
    TC-BFS  graph/traversal.py helper functions (unit level)
    TC-DIS  Disruption simulation API
    TC-REC  Recovery engine API
    TC-IMP  Data import API (upload / validate / preview / execute / history)
    TC-GRP  Graph mutation endpoints (delete / undo / reset)
    TC-SYS  Cross-cutting: error handlers, CORS, health, frontend fallback
    TC-DEF  Confirmed defects (marked xfail(strict=True) so they flip to a
            hard failure the moment someone fixes the bug and forgets to
            remove the marker)

Every test id (TC-xxx-nn) appears in the test docstring so the test report can
map results back to cases.

Run:
    pytest backend/tests/test_qa_extended_cases.py -v
"""

from __future__ import annotations

import io

import networkx as nx
import openpyxl
import pytest

from backend.app.domain.graph.traversal import (
    bfs_downstream_traversal,
    get_downstream,
    trace_downstream_with_metrics,
)
from backend.app.services.import_service import import_service

SUP01_DOWNSTREAM = {
    "ORD-01", "ORD-02", "ORD-03", "ORD-04", "ORD-05", "ORD-06",
    "PART-01", "PART-02", "PART-05", "PROD-01",
}

SUPPLIER_HEADER = b"supplier_id,name,location,recovery_lead_time_hours\n"


# --------------------------------------------------------------------------- #
# Helpers / fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture(autouse=True)
def _reset_import_state():
    """Keep the in-memory import store isolated between tests."""
    import_service.reset_committed_store()
    yield
    import_service.reset_committed_store()


def _csv(name: str, body: bytes):
    return {"file": (name, body, "text/csv")}


def _stage_validate(client, name: str, body: bytes) -> str:
    up = client.post("/api/import/upload", files=_csv(name, body))
    assert up.status_code == 201, up.get_json()
    import_id = up.get_json()["import_id"]
    val = client.post("/api/import/validate", json={"import_id": import_id})
    assert val.status_code == 200, val.get_json()
    return import_id


def _recovery_payload(**overrides):
    payload = {
        "disruption_id": "EVT-QA-01",
        "part_id": "PART-05",
        "current_supplier_id": "SUP-01",
        "current_hour": 0.0,
        "stockout_hour": 30.0,
        "affected_orders": [
            {"order_id": "ORD-01", "required_quantity": 10, "deadline_hours": 20.0, "priority": 5},
            {"order_id": "ORD-02", "required_quantity": 5, "deadline_hours": 24.0, "priority": 3},
        ],
        "supplier_options": [
            {
                "supplier_id": "SUP-02", "available_quantity": 30, "capacity_units": 30,
                "lead_time_hours": 8.0, "unit_cost": 12.0, "express_available": True,
                "express_lead_time_hours": 3.0, "express_unit_cost": 16.0,
            },
            {
                "supplier_id": "SUP-03", "available_quantity": 30, "capacity_units": 30,
                "lead_time_hours": 6.0, "unit_cost": 14.0,
            },
        ],
    }
    payload.update(overrides)
    return payload


# =========================================================================== #
# TC-TRV — Traversal API
# =========================================================================== #
@pytest.mark.integration
class TestTraversalApi:
    def test_trv_01_downstream_of_supplier_returns_expected_nodes(self, app_client):
        """TC-TRV-01: GET /api/downstream/SUP-01 returns the 10 known descendants."""
        res = app_client.get("/api/downstream/SUP-01")
        assert res.status_code == 200
        body = res.get_json()
        assert set(body["downstream"]) == SUP01_DOWNSTREAM
        assert body["count"] == len(body["downstream"]) == 10

    def test_trv_02_downstream_excludes_root_and_upstream_tiers(self, app_client):
        """TC-TRV-02: Result never contains the root node or any supplier node."""
        body = app_client.get("/api/downstream/SUP-01").get_json()
        assert "SUP-01" not in body["downstream"]
        assert not any(n.startswith("SUP-") for n in body["downstream"])

    def test_trv_03_downstream_of_leaf_order_is_empty(self, app_client):
        """TC-TRV-03: A leaf (customer order) has zero downstream nodes, not an error."""
        res = app_client.get("/api/downstream/ORD-01")
        assert res.status_code == 200
        assert res.get_json()["downstream"] == []
        assert res.get_json()["count"] == 0

    def test_trv_04_downstream_unknown_node_returns_404_json(self, app_client):
        """TC-TRV-04: Unknown node id returns a JSON 404 with an error message."""
        res = app_client.get("/api/downstream/NOPE")
        assert res.status_code == 404
        assert "NOPE" in res.get_json()["error"]

    def test_trv_05_impact_known_node(self, app_client):
        """TC-TRV-05: GET /api/impact/SUP-01 returns 200 with node details."""
        res = app_client.get("/api/impact/SUP-01")
        assert res.status_code == 200
        assert res.get_json()["node"]["id"] == "SUP-01"

    def test_trv_06_impact_unknown_node_returns_404(self, app_client):
        """TC-TRV-06: Impact lookup of an unknown node returns 404."""
        assert app_client.get("/api/impact/NOPE").status_code == 404

    def test_trv_07_post_traversal_accepts_both_key_names(self, app_client):
        """TC-TRV-07: POST /api/traversal accepts node_id and start_node_id identically."""
        a = app_client.post("/api/traversal", json={"node_id": "SUP-01"})
        b = app_client.post("/api/traversal", json={"start_node_id": "SUP-01"})
        assert a.status_code == b.status_code == 200
        assert set(a.get_json()["downstream"]) == set(b.get_json()["downstream"])

    def test_trv_08_post_traversal_missing_id_returns_400(self, app_client):
        """TC-TRV-08: Empty JSON body and no body both return 400 with a clear message."""
        for kwargs in ({"json": {}}, {}):
            res = app_client.post("/api/traversal", **kwargs)
            assert res.status_code == 400
            assert "required" in res.get_json()["error"]

    def test_trv_09_post_traversal_unknown_node_404(self, app_client):
        """TC-TRV-09: POST traversal with an unknown node returns 404."""
        assert app_client.post("/api/traversal", json={"node_id": "ZZZ"}).status_code == 404

    @pytest.mark.parametrize("bad_id", ["   ", 123, "SUP-01; DROP TABLE", "../etc/passwd"])
    def test_trv_10_post_traversal_hostile_ids_never_500(self, app_client, bad_id):
        """TC-TRV-10: Whitespace, numeric and injection-style ids are handled (404), never 500."""
        res = app_client.post("/api/traversal", json={"node_id": bad_id})
        assert res.status_code == 404


# =========================================================================== #
# TC-BFS — graph/traversal.py (unit)
# =========================================================================== #
@pytest.mark.unit
class TestTraversalHelpers:
    def test_bfs_01_missing_root_returns_empty_result(self, canonical_graph):
        """TC-BFS-01: bfs_downstream_traversal on unknown root returns the empty structure."""
        out = bfs_downstream_traversal(canonical_graph, "NOPE")
        assert out == {"root": "NOPE", "downstream_nodes": [], "total_impacted": 0, "depth": 0, "paths": []}

    def test_bfs_02_matches_networkx_descendants(self, canonical_graph):
        """TC-BFS-02: BFS result set equals nx.descendants (independent oracle)."""
        out = bfs_downstream_traversal(canonical_graph, "SUP-01")
        assert set(out["downstream_nodes"]) == set(nx.descendants(canonical_graph, "SUP-01"))
        assert out["total_impacted"] == len(out["downstream_nodes"])

    def test_bfs_03_no_duplicates_and_root_excluded(self, canonical_graph):
        """TC-BFS-03: Every node is visited once and the root is not reported."""
        nodes = bfs_downstream_traversal(canonical_graph, "SUP-01")["downstream_nodes"]
        assert len(nodes) == len(set(nodes))
        assert "SUP-01" not in nodes

    def test_bfs_04_paths_start_at_root_and_end_at_node(self, canonical_graph):
        """TC-BFS-04: Each path starts at the root, ends at its node, and uses real edges."""
        out = bfs_downstream_traversal(canonical_graph, "SUP-01")
        for node, path in zip(out["downstream_nodes"], out["paths"]):
            assert path[0] == "SUP-01" and path[-1] == node
            for u, v in zip(path, path[1:]):
                assert canonical_graph.has_edge(u, v)

    def test_bfs_05_max_depth_one_returns_only_direct_successors(self, canonical_graph):
        """TC-BFS-05: max_depth=1 limits results to immediate successors."""
        out = bfs_downstream_traversal(canonical_graph, "SUP-01", max_depth=1)
        assert set(out["downstream_nodes"]) == set(canonical_graph.successors("SUP-01"))
        assert out["depth"] == 1

    def test_bfs_06_max_depth_zero_returns_nothing(self, canonical_graph):
        """TC-BFS-06: max_depth=0 visits no downstream nodes."""
        out = bfs_downstream_traversal(canonical_graph, "SUP-01", max_depth=0)
        assert out["downstream_nodes"] == [] and out["total_impacted"] == 0

    def test_bfs_07_get_downstream_missing_node_is_empty_set(self, canonical_graph):
        """TC-BFS-07: get_downstream returns an empty set for an unknown node."""
        assert get_downstream(canonical_graph, "NOPE") == set()

    def test_bfs_08_trace_with_metrics_rejects_non_graph(self):
        """TC-BFS-08: trace_downstream_with_metrics raises TypeError for non-graph input."""
        with pytest.raises(TypeError):
            trace_downstream_with_metrics({"a": "b"}, "a")  # type: ignore[arg-type]

    def test_bfs_09_trace_with_metrics_unknown_source(self, canonical_graph):
        """TC-BFS-09: Unknown source reports source_exists=False with zero visited nodes."""
        out = trace_downstream_with_metrics(canonical_graph, "NOPE")
        assert out["source_exists"] is False and out["visited_count"] == 0

    def test_bfs_10_trace_with_metrics_threshold_flag(self, canonical_graph):
        """TC-BFS-10: A generous threshold passes and an impossible (negative) one fails."""
        ok = trace_downstream_with_metrics(canonical_graph, "SUP-01", threshold_ms=1000.0)
        bad = trace_downstream_with_metrics(canonical_graph, "SUP-01", threshold_ms=-1.0)
        assert ok["status"] == "PASS" and ok["under_threshold"] is True
        assert bad["status"] == "FAIL" and bad["under_threshold"] is False
        assert ok["visited_count"] == 10


# =========================================================================== #
# TC-DIS — Disruption simulation API
# =========================================================================== #
@pytest.mark.integration
class TestDisruptionApi:
    URL = "/api/v1/simulation/disrupt"

    def test_dis_01_valid_request_returns_success_envelope(self, app_client):
        """TC-DIS-01: Valid request returns 200 with status=success and the echoed event."""
        res = app_client.post(self.URL, json={"supplier_id": "SUP-01", "delay_duration_hours": 12})
        assert res.status_code == 200
        body = res.get_json()
        assert body["status"] == "success"
        assert body["event"]["supplier_id"] == "SUP-01"
        assert body["event"]["delay_duration_hours"] == 12.0

    def test_dis_02_default_delay_is_eight_hours(self, app_client):
        """TC-DIS-02: Omitting delay_duration_hours defaults to 8h."""
        body = app_client.post(self.URL, json={"supplier_id": "SUP-01"}).get_json()
        assert body["event"]["delay_duration_hours"] == 8.0

    def test_dis_03_alias_endpoint_behaves_the_same(self, app_client):
        """TC-DIS-03: /api/disruptions is a working alias of /api/v1/simulation/disrupt."""
        res = app_client.post("/api/disruptions", json={"supplier_id": "SUP-01"})
        assert res.status_code == 200
        assert res.get_json()["status"] == "success"

    def test_dis_04_unknown_supplier_returns_422(self, app_client):
        """TC-DIS-04: Unknown supplier id returns 422 with a readable message."""
        res = app_client.post(self.URL, json={"supplier_id": "SUP-99"})
        assert res.status_code == 422
        assert "SUP-99" in res.get_json()["error"]

    @pytest.mark.parametrize("hours", [0, -5, -0.001, "abc", None])
    def test_dis_05_invalid_delay_rejected(self, app_client, hours):
        """TC-DIS-05: Zero, negative, non-numeric and null delay values return 422."""
        res = app_client.post(self.URL, json={"supplier_id": "SUP-01", "delay_duration_hours": hours})
        assert res.status_code == 422

    def test_dis_06_malformed_json_returns_422(self, app_client):
        """TC-DIS-06: A broken JSON body is rejected cleanly, not with a 500."""
        res = app_client.post(self.URL, content=b"{bad", headers={"content-type": "application/json"})
        assert res.status_code == 422

    def test_dis_07_wrong_http_method_returns_json_405(self, app_client):
        """TC-DIS-07: GET on the POST-only endpoint returns the JSON 405 handler response."""
        res = app_client.get(self.URL)
        assert res.status_code == 405
        assert res.get_json() == {"error": "Method not allowed", "status": 405}

    def test_dis_08_event_ids_are_unique(self, app_client):
        """TC-DIS-08: Two identical requests produce two distinct event ids."""
        a = app_client.post(self.URL, json={"supplier_id": "SUP-01"}).get_json()["event"]["event_id"]
        b = app_client.post(self.URL, json={"supplier_id": "SUP-01"}).get_json()["event"]["event_id"]
        assert a != b

    def test_dis_09_simulation_does_not_mutate_live_graph(self, app_client):
        """TC-DIS-09: Running a simulation leaves the live graph untouched (19 nodes / 21 edges)."""
        app_client.post(self.URL, json={"supplier_id": "SUP-01", "delay_duration_hours": 24})
        health = app_client.get("/health").get_json()
        assert (health["node_count"], health["edge_count"]) == (19, 21)

    def test_dis_10_very_large_delay_is_handled(self, app_client):
        """TC-DIS-10: An extreme delay (100000h) is processed without crashing."""
        res = app_client.post(self.URL, json={"supplier_id": "SUP-01", "delay_duration_hours": 100000})
        assert res.status_code == 200

    def test_dis_11_benchmark_endpoints_and_alias(self, app_client):
        """TC-DIS-11: Both benchmark routes return the canonical SUP-01 / 8h scenario."""
        for url in ("/api/v1/simulation/benchmark", "/api/disruptions/benchmark"):
            res = app_client.get(url)
            assert res.status_code == 200
            event = res.get_json()["event"]
            assert event["supplier_id"] == "SUP-01" and event["delay_duration_hours"] == 8.0

    def test_dis_12_longer_delay_never_reduces_impact(self, app_client):
        """TC-DIS-12: Impact on the critical part is monotonic: 24h delay is no better than 8h."""
        short = app_client.post(self.URL, json={"supplier_id": "SUP-01", "delay_duration_hours": 8}).get_json()
        long_ = app_client.post(self.URL, json={"supplier_id": "SUP-01", "delay_duration_hours": 24}).get_json()
        assert long_["event"]["delay_duration_hours"] > short["event"]["delay_duration_hours"]
        short_orders = short["impact"].get("affected_orders") or short["impact"].get("affected_order_ids") or []
        long_orders = long_["impact"].get("affected_orders") or long_["impact"].get("affected_order_ids") or []
        assert len(long_orders) >= len(short_orders)


# =========================================================================== #
# TC-REC — Recovery engine API
# =========================================================================== #
@pytest.mark.integration
class TestRecoveryApi:
    URL = "/api/recovery/recommend"

    def test_rec_01_unknown_plan_returns_404(self, app_client):
        """TC-REC-01: GET and compare of an unknown plan id both return 404."""
        assert app_client.get("/api/recovery/PLAN-NOPE").status_code == 404
        assert app_client.get("/api/recovery/PLAN-NOPE/compare").status_code == 404

    def test_rec_02_unknown_supplier_returns_422(self, app_client):
        """TC-REC-02: Simulation shortcut with an unknown supplier returns 422."""
        assert app_client.post(self.URL, json={"supplier_id": "SUP-99"}).status_code == 422

    @pytest.mark.parametrize(
        "bad",
        [
            {"cost_weight": 2},
            {"cost_weight": -0.1},
            {"delay_weight": 1.5},
            {"top_k": 0},
            {"top_k": 51},
            {"delay_duration_hours": 0},
            {"affected_orders": [{"order_id": "O", "required_quantity": 0, "deadline_hours": 5}]},
            {"affected_orders": [{"order_id": "O", "required_quantity": 1, "deadline_hours": 5, "priority": 6}]},
            {"supplier_options": [{"supplier_id": "S", "available_quantity": -1, "capacity_units": 1,
                                   "lead_time_hours": 1, "unit_cost": 1}]},
        ],
    )
    def test_rec_03_field_validation_boundaries(self, app_client, bad):
        """TC-REC-03: Out-of-range request fields are rejected with 422."""
        assert app_client.post(self.URL, json=bad).status_code == 422

    def test_rec_04_ranks_are_sequential_and_scores_non_decreasing(self, app_client):
        """TC-REC-04: Options are ranked 1..n and sorted by ascending penalty score."""
        plan = app_client.post(self.URL, json=_recovery_payload()).get_json()
        assert plan["status"] == "SUCCESS"
        ranks = [o["rank"] for o in plan["options"]]
        scores = [o["score"] for o in plan["options"]]
        assert ranks == list(range(1, len(ranks) + 1))
        assert scores == sorted(scores)
        assert plan["recommended_option_id"] == plan["options"][0]["option_id"]

    def test_rec_05_top_k_limits_options_but_not_feasible_total(self, app_client):
        """TC-REC-05: top_k=1 returns one option while total_feasible_options still reports all."""
        plan = app_client.post(self.URL, json=_recovery_payload(top_k=1)).get_json()
        assert len(plan["options"]) == 1
        assert plan["total_feasible_options"] == 3

    def test_rec_06_cost_weight_one_puts_cheapest_first(self, app_client):
        """TC-REC-06: cost_weight=1 / delay_weight=0 ranks the cheapest option first."""
        plan = app_client.post(self.URL, json=_recovery_payload(cost_weight=1.0, delay_weight=0.0)).get_json()
        costs = [o["total_cost"] for o in plan["options"]]
        assert costs[0] == min(costs)

    def test_rec_07_delay_weight_one_puts_fastest_first(self, app_client):
        """TC-REC-07: cost_weight=0 / delay_weight=1 ranks the earliest-arriving option first."""
        plan = app_client.post(self.URL, json=_recovery_payload(cost_weight=0.0, delay_weight=1.0)).get_json()
        arrivals = [o["expected_arrival_hour"] for o in plan["options"]]
        assert arrivals[0] == min(arrivals)

    def test_rec_08_disrupted_supplier_is_never_recommended(self, app_client):
        """TC-REC-08: The disrupted supplier is excluded even if supplied as an option."""
        payload = _recovery_payload()
        payload["supplier_options"].append({
            "supplier_id": "SUP-01", "available_quantity": 99, "capacity_units": 99,
            "lead_time_hours": 1.0, "unit_cost": 1.0,
        })
        plan = app_client.post(self.URL, json=payload).get_json()
        assert all(o["supplier_id"] != "SUP-01" for o in plan["options"])

    def test_rec_09_zero_stock_and_late_suppliers_are_rejected_with_reason_codes(self, app_client):
        """TC-REC-09: Infeasible candidates yield NO_FEASIBLE_SOLUTION with explanatory reason codes."""
        payload = _recovery_payload()
        payload["supplier_options"][0].update(available_quantity=0, capacity_units=0)
        payload["supplier_options"][1]["lead_time_hours"] = 100.0
        plan = app_client.post(self.URL, json=payload).get_json()
        assert plan["status"] == "NO_FEASIBLE_SOLUTION"
        assert plan["options"] == [] and plan["recommended_option_id"] is None
        codes = {c for r in plan["rejected_candidates"] for c in r["reason_codes"]}
        assert {"NO_AVAILABLE_STOCK", "ARRIVAL_AFTER_STOCKOUT"} <= codes

    def test_rec_10_only_disrupted_supplier_offered_gives_insufficient_data(self, app_client):
        """TC-REC-10: If the only option is the disrupted supplier, status is INSUFFICIENT_DATA."""
        payload = _recovery_payload()
        payload["supplier_options"] = [{
            "supplier_id": "SUP-01", "available_quantity": 30, "capacity_units": 30,
            "lead_time_hours": 8.0, "unit_cost": 12.0,
        }]
        plan = app_client.post(self.URL, json=payload).get_json()
        assert plan["status"] == "INSUFFICIENT_DATA"

    def test_rec_11_plan_roundtrip_and_compare_ranges(self, app_client):
        """TC-REC-11: A stored plan can be fetched and its compare view matches option costs."""
        plan = app_client.post(self.URL, json=_recovery_payload()).get_json()
        fetched = app_client.get(f"/api/recovery/{plan['plan_id']}").get_json()
        assert fetched["plan_id"] == plan["plan_id"]
        assert [o["option_id"] for o in fetched["options"]] == [o["option_id"] for o in plan["options"]]
        comp = app_client.get(f"/api/recovery/{plan['plan_id']}/compare").get_json()
        costs = [o["total_cost"] for o in plan["options"]]
        assert comp["cost_range"]["min"] == min(costs) and comp["cost_range"]["max"] == max(costs)

    def test_rec_12_plan_ids_are_unique_per_request(self, app_client):
        """TC-REC-12: Identical requests get different plan ids (no overwrite of stored plans)."""
        a = app_client.post(self.URL, json=_recovery_payload()).get_json()["plan_id"]
        b = app_client.post(self.URL, json=_recovery_payload()).get_json()["plan_id"]
        assert a != b

    def test_rec_13_empty_body_returns_insufficient_data_not_error(self, app_client):
        """TC-REC-13: An empty request is handled gracefully with INSUFFICIENT_DATA."""
        res = app_client.post(self.URL, json={})
        assert res.status_code == 200
        assert res.get_json()["status"] == "INSUFFICIENT_DATA"

    def test_rec_14_generate_alias_matches_recommend(self, app_client):
        """TC-REC-14: /generate returns the same ranking as /recommend for the same input."""
        a = app_client.post(self.URL, json=_recovery_payload()).get_json()
        b = app_client.post("/api/recovery/generate", json=_recovery_payload()).get_json()
        assert [o["option_id"] for o in a["options"]] == [o["option_id"] for o in b["options"]]

    def test_rec_15_built_in_dataset_shortcut_reports_a_valid_status(self, app_client):
        """TC-REC-15: supplier_id shortcut resolves PART-05 and returns a valid status + explanation."""
        plan = app_client.post(self.URL, json={"supplier_id": "SUP-01"}).get_json()
        assert plan["part_id"] == "PART-05"
        assert plan["status"] in {"SUCCESS", "NO_FEASIBLE_SOLUTION"}
        if plan["status"] == "NO_FEASIBLE_SOLUTION":
            assert plan["rejected_candidates"], "an infeasible plan must say why"


# =========================================================================== #
# TC-IMP — Data import API
# =========================================================================== #
@pytest.mark.integration
class TestImportApi:
    def test_imp_01_upload_without_file_returns_422(self, app_client):
        """TC-IMP-01: Upload with no file part is rejected."""
        assert app_client.post("/api/import/upload").status_code == 422

    def test_imp_02_unsupported_extension_returns_400(self, app_client):
        """TC-IMP-02: .txt uploads are rejected with a clear message."""
        res = app_client.post("/api/import/upload", files={"file": ("a.txt", b"x", "text/plain")})
        assert res.status_code == 400
        assert ".csv and .xlsx" in res.get_json()["error"]

    def test_imp_03_empty_file_returns_400(self, app_client):
        """TC-IMP-03: Zero-byte upload is rejected."""
        res = app_client.post("/api/import/upload", files=_csv("suppliers.csv", b""))
        assert res.status_code == 400
        assert "empty" in res.get_json()["error"].lower()

    def test_imp_04_corrupt_xlsx_returns_400(self, app_client):
        """TC-IMP-04: A non-zip file named .xlsx is reported as corrupt (no 500)."""
        res = app_client.post("/api/import/upload", files={"file": ("a.xlsx", b"notzip", "application/octet-stream")})
        assert res.status_code == 400
        assert "xlsx" in res.get_json()["error"].lower()

    def test_imp_05_unknown_entity_requires_entity_type(self, app_client):
        """TC-IMP-05: A CSV whose name and headers match no entity is rejected."""
        res = app_client.post("/api/import/upload", files=_csv("whatever.csv", b"foo,bar\n1,2\n"))
        assert res.status_code == 400

    def test_imp_06_entity_type_form_field_overrides_detection(self, app_client):
        """TC-IMP-06: entity_type form field lets an oddly named file import as suppliers."""
        res = app_client.post(
            "/api/import/upload",
            data={"entity_type": "suppliers"},
            files=_csv("whatever.csv", SUPPLIER_HEADER + b"SUP-09,X,Y,3\n"),
        )
        assert res.status_code == 201
        assert res.get_json()["detected_sheets"] == ["suppliers"]

    def test_imp_07_import_ids_are_unique(self, app_client):
        """TC-IMP-07: Uploading the same file twice stages two separate jobs."""
        body = SUPPLIER_HEADER + b"SUP-09,X,Y,3\n"
        a = app_client.post("/api/import/upload", files=_csv("suppliers.csv", body)).get_json()["import_id"]
        b = app_client.post("/api/import/upload", files=_csv("suppliers.csv", body)).get_json()["import_id"]
        assert a != b

    def test_imp_08_validate_requires_import_id(self, app_client):
        """TC-IMP-08: Validate without an id (body or query) returns 422."""
        assert app_client.post("/api/import/validate").status_code == 422

    def test_imp_09_unknown_import_id_returns_404_everywhere(self, app_client):
        """TC-IMP-09: Validate (body + query), preview, errors and execute all 404 on unknown id."""
        assert app_client.post("/api/import/validate", json={"import_id": "IMP-NOPE"}).status_code == 404
        assert app_client.post("/api/import/validate?import_id=IMP-NOPE").status_code == 404
        assert app_client.get("/api/import/IMP-NOPE/preview").status_code == 404
        assert app_client.get("/api/import/IMP-NOPE/errors").status_code == 404
        assert app_client.post("/api/import/IMP-NOPE/execute", json={}).status_code == 404

    def test_imp_10_duplicate_ids_in_file_are_blocking(self, app_client):
        """TC-IMP-10: Duplicate ids inside one file produce DUPLICATE_ID and block execution."""
        import_id = _stage_validate(
            app_client, "suppliers.csv", SUPPLIER_HEADER + b"SUP-07,A,P,3\nSUP-07,B,P,4\n"
        )
        errs = app_client.get(f"/api/import/{import_id}/errors").get_json()
        assert errs["blocking_error_count"] == 1
        assert errs["errors"][0]["code"] == "DUPLICATE_ID"
        res = app_client.post(f"/api/import/{import_id}/execute", json={"mode": "UPDATE"})
        assert res.status_code == 422
        assert app_client.get("/health").get_json()["node_count"] == 19

    def test_imp_11_negative_numeric_is_blocking(self, app_client):
        """TC-IMP-11: A negative recovery_lead_time_hours is a NEGATIVE_VALUE blocking error."""
        import_id = _stage_validate(app_client, "suppliers.csv", SUPPLIER_HEADER + b"SUP-06,A,P,-3\n")
        val = app_client.post("/api/import/validate", json={"import_id": import_id}).get_json()
        assert val["is_valid"] is False and val["can_execute"] is False
        assert val["errors"][0]["code"] == "NEGATIVE_VALUE"

    def test_imp_12_orders_with_unknown_product_fail_foreign_key_check(self, app_client):
        """TC-IMP-12: An order pointing at a non-existent product is a FOREIGN_KEY_VIOLATION."""
        body = b"order_id,customer,product_id,quantity,priority\nORD-99,X,PROD-99,5,1\n"
        import_id = _stage_validate(app_client, "orders.csv", body)
        errs = app_client.get(f"/api/import/{import_id}/errors").get_json()
        assert errs["errors"][0]["code"] == "FOREIGN_KEY_VIOLATION"

    def test_imp_13_strict_warnings_blocks_execution_via_body_and_query(self, app_client):
        """TC-IMP-13: Zero-stock is only a warning, but strict_warnings=true makes it non-executable."""
        up = app_client.post(
            "/api/import/upload",
            files=_csv("parts.csv", b"part_id,name,stock_on_hand,hourly_consumption_units\nPART-77,Z,0,0.5\n"),
        ).get_json()["import_id"]
        lenient = app_client.post("/api/import/validate", json={"import_id": up}).get_json()
        assert lenient["warning_count"] == 1 and lenient["can_execute"] is True
        strict_body = app_client.post(
            "/api/import/validate", json={"import_id": up, "strict_warnings": True}
        ).get_json()
        strict_query = app_client.post(f"/api/import/validate?import_id={up}&strict_warnings=true").get_json()
        assert strict_body["can_execute"] is False and strict_query["can_execute"] is False

    def test_imp_14_replace_requires_explicit_confirmation(self, app_client):
        """TC-IMP-14: REPLACE without confirm_replace=true is refused and changes nothing."""
        import_id = _stage_validate(app_client, "suppliers.csv", SUPPLIER_HEADER + b"SUP-05,A,P,3\n")
        res = app_client.post(f"/api/import/{import_id}/execute", json={"mode": "REPLACE"})
        assert res.status_code == 422
        assert "confirm_replace" in res.get_json()["error"]
        assert app_client.get("/health").get_json()["node_count"] == 19

    def test_imp_15_invalid_mode_is_rejected(self, app_client):
        """TC-IMP-15: An unknown execution mode fails schema validation."""
        import_id = _stage_validate(app_client, "suppliers.csv", SUPPLIER_HEADER + b"SUP-05,A,P,3\n")
        assert app_client.post(f"/api/import/{import_id}/execute", json={"mode": "DROP"}).status_code == 422

    def test_imp_16_update_is_idempotent_upsert(self, app_client):
        """TC-IMP-16: Re-importing the same supplier row updates (not duplicates) the supplier node."""
        first_id = _stage_validate(app_client, "suppliers.csv", SUPPLIER_HEADER + b"SUP-31,A,P,3\n")
        first = app_client.post(f"/api/import/{first_id}/execute", json={"mode": "UPDATE"}).get_json()
        second_id = _stage_validate(app_client, "suppliers.csv", SUPPLIER_HEADER + b"SUP-31,A,P,3\n")
        second = app_client.post(f"/api/import/{second_id}/execute", json={"mode": "UPDATE"}).get_json()
        assert (first["rows_inserted"], first["rows_updated"]) == (1, 0)
        assert (second["rows_inserted"], second["rows_updated"]) == (0, 1)
        assert second["graph_node_count"] == first["graph_node_count"] == 20

    def test_imp_17_execute_revalidates_unvalidated_jobs(self, app_client):
        """TC-IMP-17: Skipping /validate does not bypass blocking checks on execute."""
        up = app_client.post(
            "/api/import/upload", files=_csv("suppliers.csv", SUPPLIER_HEADER + b"SUP-41,A,P,-9\n")
        ).get_json()["import_id"]
        res = app_client.post(f"/api/import/{up}/execute", json={"mode": "UPDATE"})
        assert res.status_code == 422
        assert app_client.get("/health").get_json()["node_count"] == 19

    def test_imp_18_history_lists_committed_imports_newest_first(self, app_client):
        """TC-IMP-18: History grows by one entry per job and lists the newest commit first."""
        before = app_client.get("/api/import/history").get_json()["total"]
        ids = []
        for sid in ("SUP-51", "SUP-52"):
            import_id = _stage_validate(app_client, "suppliers.csv", SUPPLIER_HEADER + f"{sid},A,P,3\n".encode())
            app_client.post(f"/api/import/{import_id}/execute", json={"mode": "UPDATE"})
            ids.append(import_id)
        hist = app_client.get("/api/import/history").get_json()
        assert hist["total"] == before + 2
        assert [i["import_id"] for i in hist["items"][:2]] == ids[::-1]
        assert all(i["status"] == "COMMITTED" for i in hist["items"][:2])

    def test_imp_19_header_only_csv_stages_with_zero_rows(self, app_client):
        """TC-IMP-19: A header-only file is accepted and reports 0 rows (documented behaviour)."""
        res = app_client.post("/api/import/upload", files=_csv("suppliers.csv", SUPPLIER_HEADER))
        assert res.status_code == 201
        assert res.get_json()["row_counts_by_sheet"] == {"suppliers": 0}

    def test_imp_20_xlsx_multi_sheet_is_detected(self, app_client):
        """TC-IMP-20: An .xlsx workbook with two sheets is staged as two entities."""
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Suppliers"
        ws.append(["supplier_id", "name", "location", "recovery_lead_time_hours"])
        ws.append(["SUP-61", "A", "P", 3])
        ws2 = wb.create_sheet("Materials")
        ws2.append(["part_id", "name", "stock_on_hand", "hourly_consumption_units"])
        ws2.append(["PART-61", "B", 10, 1])
        buf = io.BytesIO()
        wb.save(buf)
        res = app_client.post(
            "/api/import/upload",
            files={"file": ("w.xlsx", buf.getvalue(),
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert res.status_code == 201
        assert set(res.get_json()["detected_sheets"]) == {"suppliers", "parts"}


# =========================================================================== #
# TC-GRP — Graph mutation endpoints
# =========================================================================== #
@pytest.mark.integration
class TestGraphMutations:
    def test_grp_01_delete_cascades_then_undo_restores(self, app_client):
        """TC-GRP-01: Deleting PART-01 cascades to dependents; undo restores 19 nodes / 21 edges."""
        res = app_client.delete("/api/node/PART-01")
        assert res.status_code == 200
        assert "PROD-01" in res.get_json()["deleted"]
        assert app_client.get("/health").get_json()["node_count"] < 19
        assert app_client.post("/api/undo").status_code == 200
        health = app_client.get("/health").get_json()
        assert (health["node_count"], health["edge_count"]) == (19, 21)

    def test_grp_02_delete_unknown_and_double_delete_return_404(self, app_client):
        """TC-GRP-02: Unknown node and a second delete of the same node both return 404."""
        assert app_client.delete("/api/node/NOPE").status_code == 404
        assert app_client.delete("/api/node/PART-01").status_code == 200
        assert app_client.delete("/api/node/PART-01").status_code == 404

    def test_grp_03_undo_with_empty_stack_returns_400(self, app_client):
        """TC-GRP-03: Undo with nothing to undo returns 400 'Nothing to undo'."""
        app_client.post("/api/reset")
        res = app_client.post("/api/undo")
        assert res.status_code == 400
        assert res.get_json()["error"] == "Nothing to undo"

    def test_grp_04_reset_restores_baseline_after_multiple_deletes(self, app_client):
        """TC-GRP-04: Reset returns to the baseline graph after several deletions."""
        app_client.delete("/api/node/PART-01")
        app_client.delete("/api/node/SUP-02")
        assert app_client.post("/api/reset").status_code == 200
        health = app_client.get("/health").get_json()
        assert (health["node_count"], health["edge_count"]) == (19, 21)

    def test_grp_05_validation_endpoint_passes_on_baseline(self, app_client):
        """TC-GRP-05: /api/validation reports the baseline graph as valid with the right counts."""
        body = app_client.get("/api/validation").get_json()
        assert body["valid"] is True
        assert body["summary"]["node_count"] == 19 and body["summary"]["edge_count"] == 21

    def test_grp_06_corrupt_state_cookie_does_not_break_api(self, app_client):
        """TC-GRP-06: A garbage photon_history cookie is ignored and the graph still loads."""
        res = app_client.get("/api/graph", cookies={"photon_history": "@@@garbage"})
        assert res.status_code == 200
        assert len(res.get_json()["nodes"]) == 19


# =========================================================================== #
# TC-SYS — Cross-cutting behaviour
# =========================================================================== #
@pytest.mark.integration
class TestSystemBehaviour:
    def test_sys_01_unknown_route_returns_json_404(self, app_client):
        """TC-SYS-01: Unknown API routes return the JSON 404 body, not HTML."""
        res = app_client.get("/api/nothing")
        assert res.status_code == 404
        assert res.get_json() == {"error": "Resource not found", "status": 404}

    def test_sys_02_put_on_read_only_route_returns_json_405(self, app_client):
        """TC-SYS-02: Unsupported method returns the JSON 405 body."""
        res = app_client.put("/api/graph")
        assert res.status_code == 405

    def test_sys_03_cors_allows_dev_origin_only(self, app_client):
        """TC-SYS-03: localhost:3000 gets CORS headers; an unknown origin does not."""
        ok = app_client._client.options(
            "/api/graph", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"}
        )
        evil = app_client._client.options(
            "/api/graph", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"}
        )
        assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
        assert "access-control-allow-origin" not in evil.headers

    def test_sys_04_cors_rejects_disallowed_preflight(self, app_client):
        """TC-SYS-04: Disallowed HTTP methods (e.g. TRACE) are rejected on CORS preflight."""
        res = app_client._client.options(
            "/api/graph", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "TRACE"}
        )
        assert res.status_code == 400

    def test_sys_05_frontend_routes_return_json_404_when_build_missing(self, app_client, tmp_path, monkeypatch):
        """TC-SYS-05: With no exported frontend, page routes return a helpful JSON 404."""
        from backend.app import main as main_module

        monkeypatch.setattr(main_module, "FRONTEND_OUT_DIR", tmp_path)
        monkeypatch.setattr(main_module, "FRONTEND_INDEX", tmp_path / "index.html")
        res = app_client.get("/dashboard")
        assert res.status_code == 404
        assert "Frontend build not found" in res.get_json()["error"]
        assert app_client.get("/dashboard.txt").status_code == 404

    def test_sys_06_benchmark_traversal_is_under_threshold(self, app_client):
        """TC-SYS-06: /api/benchmarks traversal of SUP-01 meets its latency threshold."""
        body = app_client.get("/api/benchmarks").get_json()
        assert body["source_exists"] is True and body["visited_count"] == 10
        assert body["under_threshold"] is True


# =========================================================================== #
# TC-DEF — Confirmed defects (expected to fail until fixed)
# =========================================================================== #
@pytest.mark.integration
class TestConfirmedDefects:
    @pytest.mark.xfail(strict=True, reason="DEF-01: required columns are not enforced on import")
    def test_def_01_missing_required_columns_should_block_import(self, app_client):
        """TC-DEF-01: A suppliers file without location / recovery_lead_time_hours should be invalid.

        Actual: validate returns is_valid=true, can_execute=true and execute commits a
        supplier node with an empty location and no recovery_lead_time_hours.
        """
        body = b"supplier_id,name\nSUP-08,A\n"
        up = app_client.post("/api/import/upload", files=_csv("suppliers.csv", body)).get_json()["import_id"]
        val = app_client.post("/api/import/validate", json={"import_id": up}).get_json()
        assert val["is_valid"] is False
        assert val["can_execute"] is False

    def test_def_02_health_endpoints_report_same_version(self, app_client):
        """TC-DEF-02: /api/health and /health should agree on the service version."""
        assert app_client.get("/api/health").get_json()["version"] == app_client.get("/health").get_json()["version"]
