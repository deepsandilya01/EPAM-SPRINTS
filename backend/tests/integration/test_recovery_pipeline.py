"""
Sprint 3 Recovery Action Engine — Unit, Integration, Regression & Performance Suite.

Owner: Anushka (Team 4 — QA, Testing & Delivery)
Covers:
  - Acceptance Criteria REC-01 through REC-09
  - Sprint 2 SUP-01 8-hour benchmark non-regression & graph immutability
  - Performance SLA verification (< 500 ms recovery, < 25 ms Sprint 2 benchmark)
"""

from __future__ import annotations

import json
import pathlib
import time

import pytest
from pydantic import ValidationError

from backend.app.data.loader import load_scenario_dataset
from backend.app.domain.recovery.engine import RecoveryEngine
from backend.app.domain.recovery.optimizer import optimize_order_allocation
from backend.app.domain.recovery.ranking import compare_recovery_options, rank_recovery_options
from backend.app.models.recovery import (
    RecoveryLever,
    RecoveryOrder,
    RecoveryRequest,
    RecoveryStatus,
    SupplierOption,
)
from backend.app.schemas.recovery import RecoveryRecommendRequest
from backend.app.services import recovery_service as recovery_service_mod
from backend.app.services.recovery_service import (
    _fallback_allocate_orders,
    _run_pure_python_engine,
)

FIXTURE_PATH = (
    pathlib.Path(__file__).resolve().parent.parent / "fixtures" / "recovery_scenarios.json"
)


@pytest.fixture(scope="module")
def recovery_fixtures() -> dict:
    """Load deterministic Sprint 3 recovery test scenarios."""
    with open(FIXTURE_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def _build_engine_request(scenario_block: dict) -> RecoveryRequest:
    return RecoveryRequest(**scenario_block["request"])


# ===========================================================================
# 1. Unit Edge Cases: Optimizer, Engine, Ranking, Schemas & Fallback
# ===========================================================================


@pytest.mark.unit
def test_optimizer_breaks_priority_ties_by_earlier_deadline():
    """UT-REC-01: Equal priority orders break ties by earlier deadline_hours."""
    orders = [
        RecoveryOrder(order_id="ORD-LATE", required_quantity=10, deadline_hours=24.0, priority=5),
        RecoveryOrder(order_id="ORD-EARLY", required_quantity=10, deadline_hours=10.0, priority=5),
    ]

    result = optimize_order_allocation(orders, capacity_units=10)
    selected_ids = [order.order_id for order in result["selected_orders"]]

    assert selected_ids == ["ORD-EARLY"]


@pytest.mark.unit
def test_optimizer_returns_infeasible_when_single_order_exceeds_capacity():
    """UT-REC-02: Orders larger than capacity cannot be partially filled."""
    orders = [
        RecoveryOrder(order_id="ORD-HUGE", required_quantity=25, deadline_hours=12.0, priority=5)
    ]

    result = optimize_order_allocation(orders, capacity_units=20)

    assert result["selected_orders"] == []


@pytest.mark.unit
def test_optimizer_knapsack_combination_beats_single_low_priority_order():
    """UT-REC-03: Solver maximizes total priority across multiple smaller orders."""
    orders = [
        RecoveryOrder(order_id="ORD-BIG-LOW", required_quantity=10, deadline_hours=10.0, priority=3),
        RecoveryOrder(order_id="ORD-SM-1", required_quantity=5, deadline_hours=12.0, priority=4),
        RecoveryOrder(order_id="ORD-SM-2", required_quantity=5, deadline_hours=12.0, priority=4),
    ]

    result = optimize_order_allocation(orders, capacity_units=10)
    selected_ids = {order.order_id for order in result["selected_orders"]}

    assert selected_ids == {"ORD-SM-1", "ORD-SM-2"}


@pytest.mark.unit
def test_engine_uses_min_of_available_quantity_and_capacity_units():
    """UT-REC-04: Usable capacity is bounded by min(available_quantity, capacity_units)."""
    req_stock_capped = RecoveryRequest(
        disruption_id="UT-CAP-1",
        part_id="PART-05",
        current_supplier_id="SUP-01",
        current_hour=0.0,
        stockout_hour=12.0,
        affected_orders=[
            RecoveryOrder(order_id="ORD-01", required_quantity=10, deadline_hours=12.0, priority=5),
            RecoveryOrder(order_id="ORD-02", required_quantity=10, deadline_hours=12.0, priority=3),
        ],
        supplier_options=[
            SupplierOption(
                supplier_id="SUP-02",
                available_quantity=10,
                capacity_units=50,
                lead_time_hours=4.0,
                unit_cost=12.0,
            )
        ],
    )
    res_stock = RecoveryEngine().generate_options(req_stock_capped)
    assert res_stock.status == RecoveryStatus.SUCCESS
    assert res_stock.options[0].units_fulfilled == 10
    assert res_stock.options[0].status == "FEASIBLE_PARTIAL"


@pytest.mark.unit
def test_engine_skips_incomplete_express_metadata_and_rescues_with_valid_express():
    """UT-REC-05 & UT-REC-06: Incomplete express is skipped; valid express rescues missed standard deadline."""
    request = RecoveryRequest(
        disruption_id="UT-EXP-1",
        part_id="PART-05",
        current_supplier_id="SUP-01",
        current_hour=0.0,
        stockout_hour=12.0,
        affected_orders=[
            RecoveryOrder(order_id="ORD-01", required_quantity=10, deadline_hours=8.0, priority=5),
        ],
        supplier_options=[
            SupplierOption(
                supplier_id="SUP-02",
                available_quantity=20,
                capacity_units=20,
                lead_time_hours=10.0,
                unit_cost=12.0,
                express_available=True,
                express_lead_time_hours=4.0,
                express_unit_cost=20.0,
            ),
            SupplierOption(
                supplier_id="SUP-03",
                available_quantity=20,
                capacity_units=20,
                lead_time_hours=6.0,
                unit_cost=14.0,
                express_available=True,
                express_lead_time_hours=3.0,
                express_unit_cost=None,  # incomplete express metadata
            ),
        ],
    )

    result = RecoveryEngine().generate_options(request)

    assert result.status == RecoveryStatus.SUCCESS
    option_ids = {opt.option_id for opt in result.options}
    assert "SUP-02-EXPRESS" in option_ids
    assert "SUP-02-STANDARD" not in option_ids
    assert "SUP-03-STANDARD" in option_ids
    assert "SUP-03-EXPRESS" not in option_ids
    assert any(
        rej.supplier_id == "SUP-02"
        and rej.transport_mode == "STANDARD"
        and "DEADLINE_CONSTRAINT" in rej.reason_codes
        for rej in result.rejected_candidates
    )


@pytest.mark.unit
def test_ranking_weight_presets_and_equal_metric_edge_cases():
    """UT-RANK-01..05: Weight presets shift top option; equal metrics avoid zero division; infeasible excluded."""
    tradeoff_options = [
        {
            "option_id": "SUP-02-STANDARD",
            "action_type": "alternate_sourcing",
            "feasibility_status": "FEASIBLE",
            "estimated_cost": 200.0,
            "delivery_delay_hours": 10.0,
        },
        {
            "option_id": "SUP-02-EXPRESS",
            "action_type": "express_freight",
            "feasibility_status": "FEASIBLE",
            "estimated_cost": 600.0,
            "delivery_delay_hours": 2.0,
        },
        {
            "option_id": "SUP-BAD",
            "action_type": "alternate_sourcing",
            "feasibility_status": "INFEASIBLE",
            "estimated_cost": 10.0,
            "delivery_delay_hours": 0.5,
            "reason_codes": ["NO_SUPPLIER_CAPACITY"],
        },
    ]

    cost_pref = compare_recovery_options(tradeoff_options, weights={"cost": 0.8, "delay": 0.2})
    speed_pref = compare_recovery_options(tradeoff_options, weights={"cost": 0.2, "delay": 0.8})

    assert cost_pref["recommended_option_id"] == "SUP-02-STANDARD"
    assert speed_pref["recommended_option_id"] == "SUP-02-EXPRESS"
    assert cost_pref["ranked_option_count"] == 2
    bad_entry = next(o for o in cost_pref["options"] if o["option_id"] == "SUP-BAD")
    assert bad_entry["rank"] is None
    assert bad_entry["recommended"] is False

    # Equal cost and equal delay must not fail with ZeroDivisionError
    equal_options = [
        {
            "option_id": "OPT-B",
            "feasibility_status": "FEASIBLE",
            "estimated_cost": 300.0,
            "delivery_delay_hours": 5.0,
        },
        {
            "option_id": "OPT-A",
            "feasibility_status": "FEASIBLE",
            "estimated_cost": 300.0,
            "delivery_delay_hours": 5.0,
        },
    ]
    ranked_equal = rank_recovery_options(equal_options)
    assert all(item["final_score"] == 100.0 and item["ranking_rationale"] for item in ranked_equal)
    assert next(i for i in ranked_equal if i["option_id"] == "OPT-A")["rank"] == 1


@pytest.mark.unit
def test_recovery_recommend_request_validation_and_supplier_sync():
    """UT-SCH-01: Request schema validates bounds and syncs supplier_id <-> current_supplier_id."""
    req_from_sup = RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0)
    assert req_from_sup.current_supplier_id == "SUP-01"

    req_from_cur = RecoveryRecommendRequest(current_supplier_id="SUP-02", delay_duration_hours=4.0)
    assert req_from_cur.supplier_id == "SUP-02"

    for bad_kwargs in (
        {"delay_duration_hours": 0.0},
        {"delay_duration_hours": -2.0},
        {"cost_weight": -0.1},
        {"delay_weight": 1.5},
        {"top_k": 0},
        {"top_k": 51},
    ):
        with pytest.raises(ValidationError):
            RecoveryRecommendRequest(**bad_kwargs)


@pytest.mark.unit
def test_pure_python_fallback_allocator_parity_with_ortools(recovery_fixtures):
    """UT-FBK-01: Pure-Python fallback produces consistent feasibility and order selection."""
    req = _build_engine_request(recovery_fixtures["scenarios"]["partial_fulfillment_and_priority"])
    or_res = RecoveryEngine().generate_options(req)
    py_res = _run_pure_python_engine(req)

    assert or_res.status == py_res.status == RecoveryStatus.SUCCESS
    assert or_res.options[0].fulfilled_order_ids == py_res.options[0].fulfilled_order_ids
    assert py_res.options[0].fulfilled_order_ids == ["ORD-HIGH-EARLY"]
    assert set(py_res.options[0].at_risk_order_ids) == {"ORD-LOW", "ORD-HIGH-LATE"}

    empty_alloc = _fallback_allocate_orders([], capacity_units=10)
    assert empty_alloc["selected_orders"] == []
    assert empty_alloc["solver_status"] == "NOT_SOLVED"


# ===========================================================================
# 2. Integration & Acceptance Criteria Tests (REC-01 through REC-09)
# ===========================================================================


@pytest.mark.integration
def test_simulation_to_recovery_pipeline_handoff(app_client):
    """IT-REC-01 (REC-01): SUP-01 8h simulation context flows into POST /api/recovery/recommend."""
    res = app_client.post(
        "/api/recovery/recommend",
        json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0},
    )
    assert res.status_code == 200
    data = res.get_json()

    assert data["part_id"] == "PART-05"
    assert data["current_supplier_id"] == "SUP-01"
    assert data["stockout_hour"] == 8.0
    assert data["simulation_summary"] is not None
    assert data["simulation_summary"]["critical_part_id"] == "PART-05"
    assert set(data["simulation_summary"]["breached_order_ids"]) == {"ORD-01", "ORD-02"}
    assert data["status"] == "SUCCESS"
    assert data["total_feasible_options"] >= 3
    assert all(opt["supplier_id"] != "SUP-01" for opt in data["options"])


@pytest.mark.integration
def test_all_three_recovery_levers_generated_from_fixtures(recovery_fixtures):
    """IT-REC-02 (REC-02): Fixture scenario generates alternate sourcing, express freight, and order prioritization."""
    scenario = recovery_fixtures["scenarios"]["multi_lever_three_plus"]
    result = RecoveryEngine().generate_options(_build_engine_request(scenario))

    assert result.status == RecoveryStatus.SUCCESS
    levers_present = {lever for opt in result.options for lever in opt.levers}
    assert RecoveryLever.ALTERNATE_SOURCING in levers_present
    assert RecoveryLever.EXPRESS_FREIGHT in levers_present
    assert RecoveryLever.ORDER_PRIORITIZATION in levers_present


@pytest.mark.integration
def test_feasible_at_least_three_options_and_ranked_order(app_client, recovery_fixtures):
    """IT-REC-03 (REC-05, REC-06, REC-09): >= 3 feasible options ranked sequentially with recommended_option_id."""
    payload = recovery_fixtures["scenarios"]["multi_lever_three_plus"]["request"]

    res = app_client.post("/api/recovery/recommend", json=payload)
    assert res.status_code == 200
    plan = res.get_json()

    assert plan["status"] == "SUCCESS"
    assert plan["total_feasible_options"] >= 3
    assert len(plan["options"]) >= 3
    ranks = [opt["rank"] for opt in plan["options"]]
    assert ranks == list(range(1, len(plan["options"]) + 1))
    assert plan["recommended_option_id"] == plan["options"][0]["option_id"]
    assert all(opt["feasible"] is True for opt in plan["options"])
    assert all(opt["ranking_rationale"] for opt in plan["options"])


@pytest.mark.integration
def test_less_than_three_feasible_options_without_fabrication(app_client, recovery_fixtures):
    """IT-REC-04 (REC-07, REC-09): Constrained scenario returns exact valid count (< 3) without fabrication."""
    scenario = recovery_fixtures["scenarios"]["fewer_than_three_feasible"]

    res = app_client.post("/api/recovery/recommend", json=scenario["request"])
    assert res.status_code == 200
    plan = res.get_json()

    assert plan["status"] == "SUCCESS"
    assert plan["total_feasible_options"] == scenario["expected"]["exact_feasible_options"]
    assert len(plan["options"]) == scenario["expected"]["exact_feasible_options"]
    assert len(plan["rejected_candidates"]) >= 1


@pytest.mark.integration
def test_no_feasible_solution_returns_rejected_reasons_only(app_client, recovery_fixtures):
    """IT-REC-05 (REC-04, REC-07): All-violating scenario returns NO_FEASIBLE_SOLUTION with empty options."""
    scenario = recovery_fixtures["scenarios"]["no_feasible_solution"]

    res = app_client.post("/api/recovery/recommend", json=scenario["request"])
    assert res.status_code == 200
    plan = res.get_json()

    assert plan["status"] == "NO_FEASIBLE_SOLUTION"
    assert plan["total_feasible_options"] == 0
    assert plan["options"] == []
    assert plan["recommended_option_id"] is None
    observed_codes = {
        code
        for rej in plan["rejected_candidates"]
        for code in rej["reason_codes"]
    }
    assert observed_codes.intersection(set(scenario["expected"]["expected_reason_codes"]))


@pytest.mark.integration
def test_insufficient_data_returns_clean_status(app_client, recovery_fixtures):
    """IT-REC-06 (REC-07): Missing orders/suppliers returns INSUFFICIENT_DATA cleanly."""
    payload = recovery_fixtures["scenarios"]["insufficient_data"]["request"]

    res = app_client.post("/api/recovery/generate", json=payload)
    assert res.status_code == 200
    plan = res.get_json()

    assert plan["status"] == "INSUFFICIENT_DATA"
    assert plan["options"] == []
    assert plan["recommended_option_id"] is None


@pytest.mark.integration
def test_compare_endpoint_cost_and_arrival_tradeoffs(app_client, recovery_fixtures):
    """IT-REC-07 (REC-05, REC-08): GET /compare returns accurate ranges and 404 for unknown plan_id."""
    payload = recovery_fixtures["scenarios"]["multi_lever_three_plus"]["request"]
    rec_res = app_client.post("/api/recovery/recommend", json=payload)
    assert rec_res.status_code == 200
    plan = rec_res.get_json()
    plan_id = plan["plan_id"]

    cmp_res = app_client.get(f"/api/recovery/{plan_id}/compare")
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.get_json()

    costs = [opt["total_cost"] for opt in cmp_data["options"]]
    arrivals = [opt["expected_arrival_hour"] for opt in cmp_data["options"]]
    assert cmp_data["plan_id"] == plan_id
    assert cmp_data["recommended_option_id"] == plan["recommended_option_id"]
    assert cmp_data["cost_range"] == {"min": min(costs), "max": max(costs)}
    assert cmp_data["arrival_range_hours"] == {"min": min(arrivals), "max": max(arrivals)}

    missing_plan = app_client.get("/api/recovery/REC-DOES-NOT-EXIST")
    missing_cmp = app_client.get("/api/recovery/REC-DOES-NOT-EXIST/compare")
    assert missing_plan.status_code == 404
    assert missing_cmp.status_code == 404


@pytest.mark.integration
def test_api_validation_errors_for_bad_recovery_payloads(app_client):
    """IT-REC-08 (REC-08): Invalid payloads and unknown supplier_id return 422."""
    unknown_sup = app_client.post(
        "/api/recovery/recommend",
        json={"supplier_id": "SUP-UNKNOWN-999", "delay_duration_hours": 8.0},
    )
    assert unknown_sup.status_code == 422

    bad_delay = app_client.post(
        "/api/recovery/recommend",
        json={"supplier_id": "SUP-01", "delay_duration_hours": -4.0},
    )
    assert bad_delay.status_code == 422

    bad_top_k = app_client.post(
        "/api/recovery/recommend",
        json={"supplier_id": "SUP-01", "top_k": 100},
    )
    assert bad_top_k.status_code == 422

    bad_qty = app_client.post(
        "/api/recovery/recommend",
        json={
            "affected_orders": [
                {"order_id": "ORD-BAD", "required_quantity": -5, "deadline_hours": 10.0}
            ]
        },
    )
    assert bad_qty.status_code == 422


@pytest.mark.integration
def test_weight_preferences_persist_across_recommend_and_fetch(app_client, recovery_fixtures):
    """IT-REC-09 (REC-05, REC-06, REC-08): Cost vs speed weights shift #1 option and persist on GET."""
    scenario = recovery_fixtures["scenarios"]["cost_vs_speed_tradeoff"]
    base_payload = dict(scenario["request"])

    cost_res = app_client.post(
        "/api/recovery/recommend",
        json={**base_payload, "cost_weight": 0.8, "delay_weight": 0.2},
    )
    speed_res = app_client.post(
        "/api/recovery/recommend",
        json={**base_payload, "cost_weight": 0.2, "delay_weight": 0.8},
    )
    assert cost_res.status_code == 200
    assert speed_res.status_code == 200

    cost_plan = cost_res.get_json()
    speed_plan = speed_res.get_json()
    assert cost_plan["recommended_option_id"] == scenario["expected"]["cost_priority_top_id"]
    assert speed_plan["recommended_option_id"] == scenario["expected"]["speed_priority_top_id"]

    fetched_cost = app_client.get(f"/api/recovery/{cost_plan['plan_id']}")
    assert fetched_cost.status_code == 200
    assert fetched_cost.get_json()["recommended_option_id"] == cost_plan["recommended_option_id"]


# ===========================================================================
# 3. Regression & Non-Interference Tests
# ===========================================================================


@pytest.mark.regression
def test_recovery_does_not_mutate_graph_or_break_sprint2_benchmark(app_client, recovery_fixtures):
    """REG-REC-01: Recovery endpoints leave 19-node/21-edge graph and Sprint 2 SUP-01 benchmark intact."""
    payload = recovery_fixtures["scenarios"]["multi_lever_three_plus"]["request"]
    rec_res = app_client.post("/api/recovery/recommend", json=payload)
    assert rec_res.status_code == 200

    graph_res = app_client.get("/api/graph")
    assert graph_res.status_code == 200
    graph_data = graph_res.get_json()
    assert len(graph_data["nodes"]) == 19
    assert len(graph_data["edges"]) == 21

    bench_res = app_client.get("/api/v1/simulation/benchmark")
    assert bench_res.status_code == 200
    bench = bench_res.get_json()
    assert bench["critical_part"]["part_id"] == "PART-05"
    assert bench["stockout"]["stockout_hour"] == 8.0
    assert bench["stockout"]["total_breached"] == 2
    assert {o["order_id"] for o in bench["stockout"]["breached_orders"]} == {"ORD-01", "ORD-02"}
    assert bench["intervention"]["delta_t_hours"] == 3.0
    assert bench["intervention"]["status"] == "FEASIBLE"


@pytest.mark.regression
def test_disrupted_supplier_never_recommended_even_via_supplier_id_shortcut(
    app_client, recovery_fixtures
):
    """REG-REC-02: SUP-01 never appears in feasible options for either request mode."""
    payload = recovery_fixtures["scenarios"]["multi_lever_three_plus"]["request"]
    res_explicit = app_client.post("/api/recovery/recommend", json=payload)
    assert res_explicit.status_code == 200
    assert all(opt["supplier_id"] != "SUP-01" for opt in res_explicit.get_json()["options"])

    res_shortcut = app_client.post(
        "/api/recovery/recommend",
        json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0},
    )
    assert res_shortcut.status_code == 200
    assert all(opt["supplier_id"] != "SUP-01" for opt in res_shortcut.get_json()["options"])


@pytest.mark.regression
def test_baseline_scenario_dataset_recovery_coexistence():
    """REG-REC-03: Sprint 3 recovery_options in scenario_dataset.json preserve Sprint 2 counts."""
    dataset = load_scenario_dataset()
    summary = dataset["metadata"]["summary"]

    assert summary["total_nodes"] == 19
    assert summary["total_edges"] == 21
    assert dataset["simulation"]["expected_stockout_hour"] == 8.0
    assert dataset["simulation"]["expected_failing_orders"] == ["ORD-01", "ORD-02"]
    assert "PART-05" in dataset.get("recovery_options", {})


@pytest.mark.regression
def test_recovery_error_responses_do_not_leak_internal_exceptions(app_client, monkeypatch):
    """REG-REC-04: Unexpected service errors return generic 500 detail without leaking internals."""

    def _boom(_payload):
        raise RuntimeError("sensitive internal connection string postgresql://user:pass@host/db")

    monkeypatch.setattr(recovery_service_mod.recovery_service, "recommend", _boom)

    res = app_client.post(
        "/api/recovery/recommend",
        json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0},
    )
    assert res.status_code == 500
    body = res.get_json()
    assert body.get("error") == "Recovery generation failed."
    assert "postgresql://" not in str(body)


# ===========================================================================
# 4. Performance SLA Tests
# ===========================================================================


@pytest.mark.performance
def test_recovery_pipeline_completes_within_latency_sla(app_client, recovery_fixtures):
    """PERF-REC-01: Multi-supplier recovery recommendation completes well under 500 ms."""
    payload = recovery_fixtures["scenarios"]["multi_lever_three_plus"]["request"]

    t0 = time.perf_counter()
    res = app_client.post("/api/recovery/recommend", json=payload)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert res.status_code == 200
    data = res.get_json()
    assert data["execution_time_ms"] > 0.0
    assert elapsed_ms < 500.0, f"Recovery endpoint took {elapsed_ms:.2f}ms (SLA < 500ms)"


@pytest.mark.performance
def test_sprint2_benchmark_stays_under_25ms_after_recovery(app_client, recovery_fixtures):
    """PERF-REC-02: Sprint 2 benchmark simulation stays under 25 ms after recovery runs."""
    app_client.post(
        "/api/recovery/recommend",
        json=recovery_fixtures["scenarios"]["multi_lever_three_plus"]["request"],
    )

    bench_res = app_client.get("/api/v1/simulation/benchmark")
    assert bench_res.status_code == 200
    bench = bench_res.get_json()
    assert bench["execution_time_ms"] < 25.0
