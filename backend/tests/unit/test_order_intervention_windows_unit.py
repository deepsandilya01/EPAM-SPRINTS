"""Stage 4 Unit Tests: Current hour, alternate lead times, production duration, deadlines, boundaries, provenance."""

from __future__ import annotations

import copy

import pytest

from backend.app.data.loader import load_scenario_dataset
from backend.app.domain.graph.builder import build_graph
from backend.app.domain.simulation.engine import run_disruption_simulation
from backend.app.domain.simulation.events import create_disruption_event
from backend.app.domain.simulation.intervention import (
    evaluate_multi_part_and_order_interventions,
    evaluate_window_status,
)

# ===========================================================================
# 1. Current-Hour Propagation & Validation Tests (1-4)
# ===========================================================================


@pytest.mark.unit
def test_current_hour_default_explicit_zero_nonzero_and_negative_rejection():
    """Tests 1-4: Default 0.0, explicit 0.0, explicit 6.0 shift, and negative rejection."""
    scenario = copy.deepcopy(load_scenario_dataset())
    scenario["production_units"] = [
        {"unit_code": "LINE-1", "name": "Line 1", "capacity_per_hour": 20.0, "is_active": True}
    ]
    graph = build_graph(copy.deepcopy(scenario))
    event = create_disruption_event("SUP-01", delay_duration_hours=8.0)

    res_default = run_disruption_simulation(event, graph, scenario)
    res_zero = run_disruption_simulation(event, graph, scenario, current_hour=0.0)
    res_six = run_disruption_simulation(event, graph, scenario, current_hour=6.0)

    assert res_default["current_hour"] == 0.0
    assert res_zero["current_hour"] == 0.0
    assert res_default["intervention"]["delta_t_hours"] == 3.0
    assert res_six["current_hour"] == 6.0
    assert res_six["intervention"]["current_hour"] == 6.0
    assert res_six["intervention"]["delta_t_hours"] == -3.0

    # Negative current_hour is explicitly rejected
    with pytest.raises(ValueError, match="current_hour"):
        run_disruption_simulation(event, graph, scenario, current_hour=-0.5)


# ===========================================================================
# 2. Alternate Supplier Lead-Time & Material Independence Tests (6-10)
# ===========================================================================


@pytest.mark.unit
def test_alternate_supplier_lead_time_material_specific_and_zero_and_missing():
    """Tests 6-10: Uses alternate supplier lead time (never disrupted supplier's), preserves 0.0, flags missing/none."""
    scenario = copy.deepcopy(load_scenario_dataset())
    # Disrupt SUP-01 (disrupted lead_time = 9.0 must NOT be used as alternate supplier lead time)
    for sup in scenario["nodes"]["suppliers"]:
        if sup["supplier_id"] == "SUP-01":
            sup["recovery_lead_time_hours"] = 9.0
    # Configure production line so production duration is deterministic
    scenario["production_units"] = [
        {"unit_code": "LINE-1", "name": "Line 1", "capacity_per_hour": 40.0, "is_active": True}
    ]
    # PART-05 fastest usable alternate in canonical dataset is SUP-03 EXPRESS = 4.0h
    graph = build_graph(copy.deepcopy(scenario))
    event = create_disruption_event("SUP-01", delay_duration_hours=8.0)

    res = run_disruption_simulation(event, graph, scenario)
    mat_by_id = {m["material_id"]: m for m in res["material_intervention_windows"]}
    p5 = mat_by_id["PART-05"]
    assert p5["alternate_supplier_id"] == "SUP-03"
    assert p5["alternate_transport_mode"] == "EXPRESS"
    assert p5["alternate_supplier_lead_time_hours"] == 4.0  # NOT SUP-01's 9.0h!

    # PART-02 has no alternate supplier (and no stockout at 8h -> NO_STOCKOUT); force stockout to verify NO_ALTERNATE_SUPPLIER
    for p in scenario["nodes"]["parts"]:
        if p["part_id"] == "PART-02":
            p["initial_stock_units"] = 2.0
    res_p2 = run_disruption_simulation(event, build_graph(copy.deepcopy(scenario)), scenario)
    p2_win = next(m for m in res_p2["material_intervention_windows"] if m["material_id"] == "PART-02")
    assert p2_win["feasibility_status"] == "NO_ALTERNATE_SUPPLIER"

    # Explicit 0.0h alternate supplier lead time preserved cleanly
    scenario_zero = copy.deepcopy(scenario)
    scenario_zero["recovery_options"]["PART-05"] = [
        {
            "supplier_id": "SUP-02",
            "available_quantity": 200,
            "capacity_units": 200,
            "lead_time_hours": 0.0,
            "unit_cost": 10.0,
        }
    ]
    res_z = run_disruption_simulation(event, build_graph(copy.deepcopy(scenario_zero)), scenario_zero)
    p5_z = next(m for m in res_z["material_intervention_windows"] if m["material_id"] == "PART-05")
    assert p5_z["alternate_supplier_lead_time_hours"] == 0.0

    # Missing lead_time_hours on alternate option -> MISSING_RECOVERY_LEAD_TIME
    scenario_missing_lt = copy.deepcopy(scenario)
    scenario_missing_lt["recovery_options"]["PART-05"] = [
        {
            "supplier_id": "SUP-02",
            "available_quantity": 200,
            "capacity_units": 200,
            "lead_time_hours": None,
            "unit_cost": 10.0,
        }
    ]
    res_ml = run_disruption_simulation(
        event, build_graph(copy.deepcopy(scenario_missing_lt)), scenario_missing_lt
    )
    p5_ml = next(m for m in res_ml["material_intervention_windows"] if m["material_id"] == "PART-05")
    assert p5_ml["feasibility_status"] == "MISSING_RECOVERY_LEAD_TIME"


# ===========================================================================
# 3. Production Duration & Existing Assignment Tests (11-14)
# ===========================================================================


@pytest.mark.unit
def test_production_duration_assignments_missing_and_zero_preserved():
    """Tests 11-14: Production duration included, assignments reduce free rate, missing explicit, 0.0 preserved."""
    scenario = copy.deepcopy(load_scenario_dataset())
    graph = build_graph(copy.deepcopy(scenario))
    event = create_disruption_event("SUP-01", delay_duration_hours=8.0)

    # Test 13: Empty production_units without override -> INSUFFICIENT_PRODUCTION_DATA (never invents 0.0)
    res_empty_pu = run_disruption_simulation(event, graph, scenario)
    ord01_empty = next(o for o in res_empty_pu["order_intervention_windows"] if o["order_id"] == "ORD-01")
    assert ord01_empty["production_duration_hours"] is None
    assert ord01_empty["feasibility_status"] == "INSUFFICIENT_PRODUCTION_DATA"

    # Test 14: Explicit production_duration_hours=0.0 preserved cleanly
    res_zero_pd = run_disruption_simulation(event, graph, scenario, production_duration_hours=0.0)
    ord01_z = next(o for o in res_zero_pd["order_intervention_windows"] if o["order_id"] == "ORD-01")
    assert ord01_z["production_duration_hours"] == 0.0
    # ORD-01 deadline=10.0, PART-05 SUP-03 EXPRESS lead=4.0 -> latest=6.0, remaining=6.0 -> FEASIBLE
    assert ord01_z["latest_intervention_hour"] == 6.0
    assert ord01_z["feasibility_status"] == "FEASIBLE"

    # Test 11: Active unit capacity 10/hr -> ORD-01 qty 40 takes 4.0h production
    # total req = 4.0 (lead) + 4.0 (prod) = 8.0 -> latest = 10.0 - 8.0 = 2.0 -> AT_RISK (<= threshold 2.0)
    scenario_pu = copy.deepcopy(scenario)
    scenario_pu["production_units"] = [
        {"unit_code": "LINE-1", "name": "Line 1", "capacity_per_hour": 10.0, "is_active": True}
    ]
    res_pu = run_disruption_simulation(event, graph, scenario_pu)
    ord01_pu = next(o for o in res_pu["order_intervention_windows"] if o["order_id"] == "ORD-01")
    assert ord01_pu["production_duration_hours"] == 4.0
    assert ord01_pu["latest_intervention_hour"] == 2.0
    assert ord01_pu["remaining_intervention_window_hours"] == 2.0
    assert ord01_pu["feasibility_status"] == "AT_RISK"

    # Test 12: Assignments reduce free rate from 10/hr to 5/hr -> ORD-01 takes 8.0h production
    # total req = 4.0 + 8.0 = 12.0 > 10.0 deadline -> INFEASIBLE (-2.0h)
    scenario_pu["production_unit_assignments"] = [
        {"unit_code": "LINE-1", "assigned_capacity_per_hour": 5.0}
    ]
    res_assign = run_disruption_simulation(event, graph, scenario_pu)
    ord01_assign = next(o for o in res_assign["order_intervention_windows"] if o["order_id"] == "ORD-01")
    assert ord01_assign["production_duration_hours"] == 8.0
    assert ord01_assign["latest_intervention_hour"] == -2.0
    assert ord01_assign["remaining_intervention_window_hours"] == -2.0
    assert ord01_assign["feasibility_status"] == "INFEASIBLE"


# ===========================================================================
# 4. Order Deadlines & Slowest Multi-Material Path Tests (15-19)
# ===========================================================================


@pytest.mark.unit
def test_order_deadlines_already_breached_and_slowest_required_material():
    """Tests 15-19: Separate order deadlines, ALREADY_BREACHED, and slowest required material governs multi-part order."""
    scenario = copy.deepcopy(load_scenario_dataset())
    scenario["production_units"] = [
        {"unit_code": "LINE-1", "name": "Line 1", "capacity_per_hour": 20.0, "is_active": True}
    ]
    # Make PART-01 also stock out, with slower alternate lead time (8.0h -> PART-01 SUP-02 standard only!)
    for p in scenario["nodes"]["parts"]:
        if p["part_id"] == "PART-01":
            p["initial_stock_units"] = 2.0
            p["hourly_consumption_units"] = 1.0
    # PART-01 only gets slow 8.0h standard option; PART-05 keeps fast 4.0h express option
    scenario["recovery_options"]["PART-01"] = [
        {
            "supplier_id": "SUP-02",
            "available_quantity": 100,
            "capacity_units": 90,
            "lead_time_hours": 8.0,
            "unit_cost": 28.0,
            "express_available": False,
        }
    ]
    graph = build_graph(copy.deepcopy(scenario))
    event = create_disruption_event("SUP-01", delay_duration_hours=8.0)

    # At current_hour=0.0:
    # ORD-01 (deadline 10.0, qty 40, prod=2.0h):
    #   PART-05 (4.0h + 2.0h = 6.0h) -> latest 4.0, remaining +4.0 (FEASIBLE)
    #   PART-01 (8.0h + 2.0h = 10.0h) -> latest 0.0, remaining 0.0 (AT_RISK) -> PART-01 MUST constrain ORD-01!
    res = run_disruption_simulation(event, graph, scenario, current_hour=0.0)
    ord_by_id = {o["order_id"]: o for o in res["order_intervention_windows"]}

    assert ord_by_id["ORD-01"]["limiting_material_id"] == "PART-01"
    assert ord_by_id["ORD-01"]["latest_intervention_hour"] == 0.0
    assert ord_by_id["ORD-01"]["feasibility_status"] == "AT_RISK"

    # ORD-03 has later deadline (36.0h) -> separate wider window preserved
    assert ord_by_id["ORD-03"]["delivery_deadline_hour"] == 36.0
    assert ord_by_id["ORD-03"]["latest_intervention_hour"] == 25.0  # 36 - (8 + 60/20=3)
    assert ord_by_id["ORD-03"]["feasibility_status"] == "FEASIBLE"

    # Test 16: current_hour=11.0 makes ORD-01 (deadline 10.0) ALREADY_BREACHED
    res_late = run_disruption_simulation(event, graph, scenario, current_hour=11.0)
    ord_late = {o["order_id"]: o for o in res_late["order_intervention_windows"]}
    assert ord_late["ORD-01"]["feasibility_status"] == "ALREADY_BREACHED"
    assert "ORD-01" in res_late["intervention_summary"]["already_breached_orders"]


# ===========================================================================
# 5. Boundary Conditions & No-Stockout Separation Tests (20-24)
# ===========================================================================


@pytest.mark.unit
def test_intervention_boundary_conditions_and_no_stockout_classification():
    """Tests 20-24: Exact latest boundary, just-after infeasible, zero duration at deadline, no-stockout not urgent."""
    # Starts exactly at latest feasible time (remaining=0.0) -> AT_RISK
    exact = evaluate_window_status(
        current_hour=4.0,
        delivery_deadline_hour=10.0,
        alternate_supplier_lead_time_hours=4.0,
        production_duration_hours=2.0,
        stockout_occurred=True,
        has_alternate_supplier=True,
    )
    assert exact["latest_intervention_hour"] == 4.0
    assert exact["remaining_intervention_window_hours"] == 0.0
    assert exact["feasibility_status"] == "AT_RISK"

    # Starts just after latest feasible time -> INFEASIBLE
    past_latest = evaluate_window_status(
        current_hour=4.01,
        delivery_deadline_hour=10.0,
        alternate_supplier_lead_time_hours=4.0,
        production_duration_hours=2.0,
        stockout_occurred=True,
        has_alternate_supplier=True,
    )
    assert past_latest["remaining_intervention_window_hours"] == -0.01
    assert past_latest["feasibility_status"] == "INFEASIBLE"

    # Deadline == current_hour AND required_recovery_duration == 0.0 -> remaining == 0.0 (AT_RISK)
    zero_dur = evaluate_window_status(
        current_hour=10.0,
        delivery_deadline_hour=10.0,
        alternate_supplier_lead_time_hours=0.0,
        production_duration_hours=0.0,
        stockout_occurred=True,
        has_alternate_supplier=True,
    )
    assert zero_dur["required_recovery_duration_hours"] == 0.0
    assert zero_dur["remaining_intervention_window_hours"] == 0.0
    assert zero_dur["feasibility_status"] == "AT_RISK"

    # Non-stocked-out materials remain NO_STOCKOUT and are excluded from urgent earliest deadline
    scenario = load_scenario_dataset()
    mat_wins, ord_wins, agg = evaluate_multi_part_and_order_interventions(
        scenario=scenario,
        material_impacts=[
            {"part_id": "PART-01", "status": "NO_STOCKOUT", "exact_stockout_hour": None},
            {"part_id": "PART-02", "status": "NO_STOCKOUT", "exact_stockout_hour": None},
        ],
        disrupted_supplier_id="SUP-01",
        affected_order_ids=["ORD-01", "ORD-02"],
        current_hour=0.0,
        explicit_production_duration_hours=1.0,
    )
    assert all(m["feasibility_status"] == "NO_STOCKOUT" for m in mat_wins)
    assert all(o["feasibility_status"] == "NO_STOCKOUT" for o in ord_wins)
    assert agg["no_stockout_orders"] == ["ORD-01", "ORD-02"]
    assert agg["earliest_intervention_deadline_hour"] is None
