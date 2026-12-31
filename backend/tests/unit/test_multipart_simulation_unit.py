"""Stage 3 Unit Tests: Multi-part simulation, fractional timing, lead time, and production-unit feasibility."""

from __future__ import annotations

import copy

import pytest

from backend.app.data.loader import load_scenario_dataset
from backend.app.domain.graph.builder import build_graph
from backend.app.domain.graph.traversal import bfs_downstream_traversal
from backend.app.domain.simulation.engine import run_disruption_simulation
from backend.app.domain.simulation.events import create_disruption_event
from backend.app.domain.simulation.inventory import simulate_inventory_depletion
from backend.app.domain.simulation.production import evaluate_production_unit_feasibility
from backend.app.domain.simulation.stockout import predict_stockout_and_orders
from backend.app.models.impact import RippleImpactSummary

# ===========================================================================
# 1. Multi-Part Simulation Tests (1-5)
# ===========================================================================


@pytest.mark.unit
def test_canonical_sup01_simulates_all_three_parts_independently():
    """Tests 1-4: Canonical SUP-01 simulation evaluates PART-01, PART-02, and PART-05 independently."""
    scenario = load_scenario_dataset()
    graph = build_graph(copy.deepcopy(scenario))
    event = create_disruption_event("SUP-01", delay_duration_hours=8.0)

    res = run_disruption_simulation(event, graph, scenario)

    agg = res["aggregate_impact"]
    assert agg["affected_materials_count"] == 3
    assert set(agg["simulated_material_ids"]) == {"PART-01", "PART-02", "PART-05"}
    assert agg["materials_with_stockout"] == ["PART-05"]
    assert set(agg["materials_without_stockout"]) == {"PART-01", "PART-02"}
    assert agg["critical_part_id"] == "PART-05"
    assert agg["earliest_stockout_hour"] == 8.0

    by_part = {m["part_id"]: m for m in res["material_impacts"]}
    assert by_part["PART-01"]["initial_stock"] == 120.0
    assert by_part["PART-01"]["status"] == "NO_STOCKOUT"
    assert by_part["PART-01"]["stockout_hour"] is None
    assert by_part["PART-02"]["initial_stock"] == 200.0
    assert by_part["PART-02"]["status"] == "NO_STOCKOUT"
    assert by_part["PART-05"]["initial_stock"] == 10.0
    assert by_part["PART-05"]["status"] == "STOCKOUT"
    assert by_part["PART-05"]["exact_stockout_hour"] == 8.0


@pytest.mark.unit
def test_extended_outage_captures_multiple_stockout_events_across_parts():
    """Tests 2, 4 & 5: Prolonged delay surfaces independent stockouts for PART-05 and PART-01."""
    scenario = load_scenario_dataset()
    graph = build_graph(copy.deepcopy(scenario))
    event = create_disruption_event("SUP-01", delay_duration_hours=160.0)

    res = run_disruption_simulation(event, graph, scenario, simulation_horizon_hours=220)

    by_part = {m["part_id"]: m for m in res["material_impacts"]}
    assert by_part["PART-05"]["status"] == "STOCKOUT"
    assert by_part["PART-05"]["exact_stockout_hour"] == 8.0
    assert by_part["PART-01"]["status"] == "STOCKOUT"
    # 120.0 / 0.8333 = 144.00576h < 165.0h resupply
    assert by_part["PART-01"]["exact_stockout_hour"] == pytest.approx(120.0 / 0.8333, rel=1e-5)
    assert by_part["PART-02"]["status"] == "NO_STOCKOUT"  # 200 / 1.0417 = 191.99h > 165h resupply

    agg = res["aggregate_impact"]
    assert set(agg["materials_with_stockout"]) == {"PART-01", "PART-05"}
    assert agg["materials_without_stockout"] == ["PART-02"]
    assert agg["critical_part_id"] == "PART-05"


# ===========================================================================
# 2. Zero-Value & Missing-Data Preservation Tests (6-9)
# ===========================================================================


@pytest.mark.unit
def test_zero_stock_zero_lead_time_and_zero_consumption_preserved_without_truthiness():
    """Tests 6-9: Explicit 0.0 stock, 0.0 consumption, and 0.0 lead time are never overwritten."""
    scenario = copy.deepcopy(load_scenario_dataset())
    for p in scenario["nodes"]["parts"]:
        if p["part_id"] == "PART-01":
            # Explicit 0.0 initial_stock_units must win over stock_on_hand=120
            p["initial_stock_units"] = 0.0
            p["stock_on_hand"] = 120
        elif p["part_id"] == "PART-02":
            # Explicit 0.0 hourly_consumption_units must win over daily_consumption=25
            p["hourly_consumption_units"] = 0.0
            p["daily_consumption"] = 25

    for sup in scenario["nodes"]["suppliers"]:
        if sup["supplier_id"] == "SUP-01":
            sup["recovery_lead_time_hours"] = 0.0

    graph = build_graph(scenario)
    event = create_disruption_event("SUP-01", delay_duration_hours=8.0)
    res = run_disruption_simulation(event, graph, scenario)

    assert res["recovery_lead_time_hours"] == 0.0
    by_part = {m["part_id"]: m for m in res["material_impacts"]}

    # PART-01 has 0.0 stock -> immediate stockout at 0.0h
    assert by_part["PART-01"]["initial_stock"] == 0.0
    assert by_part["PART-01"]["status"] == "STOCKOUT"
    assert by_part["PART-01"]["exact_stockout_hour"] == 0.0

    # PART-02 has 0.0 consumption -> no depletion
    assert by_part["PART-02"]["hourly_consumption"] == 0.0
    assert by_part["PART-02"]["status"] == "NO_CONSUMPTION"
    assert by_part["PART-02"]["exact_stockout_hour"] is None

    # PART-05 uses 0.0 lead time (resupply_hour == 8.0), so 8.0 == 8.0 -> NO_STOCKOUT at exact boundary!
    assert by_part["PART-05"]["recovery_lead_time_hours"] == 0.0
    assert by_part["PART-05"]["resupply_hour"] == 8.0
    assert by_part["PART-05"]["status"] == "NO_STOCKOUT"


@pytest.mark.unit
def test_missing_inventory_consumption_and_lead_time_explicitly_reported():
    """Tests 9 & 17: Missing fields stay None with explicit status codes instead of 0/5 defaults."""
    m_inv = simulate_inventory_depletion("PART-X", None, 2.0, 8.0, recovery_lead_time_hours=5.0)
    assert m_inv.status == "MISSING_INVENTORY"
    assert m_inv.initial_stock is None
    assert m_inv.exact_stockout_hour is None

    m_cons = simulate_inventory_depletion("PART-X", 20.0, None, 8.0, recovery_lead_time_hours=5.0)
    assert m_cons.status == "MISSING_CONSUMPTION"
    assert m_cons.hourly_consumption is None
    assert m_cons.exact_stockout_hour is None

    m_lead = simulate_inventory_depletion("PART-X", 10.0, 2.0, 8.0, recovery_lead_time_hours=None)
    assert m_lead.status == "MISSING_RECOVERY_LEAD_TIME"
    assert m_lead.recovery_lead_time_hours is None
    assert m_lead.estimated_depletion_hour == 5.0
    assert m_lead.exact_stockout_hour is None

    # In multi-part run without supplier recovery_lead_time_hours
    scenario = copy.deepcopy(load_scenario_dataset())
    for sup in scenario["nodes"]["suppliers"]:
        if sup["supplier_id"] == "SUP-01":
            sup["recovery_lead_time_hours"] = None
    graph = build_graph(scenario)
    event = create_disruption_event("SUP-01", delay_duration_hours=8.0)
    res = run_disruption_simulation(event, graph, scenario)
    assert res["recovery_lead_time_hours"] is None
    assert res["intervention"]["status"] == "MISSING_RECOVERY_LEAD_TIME"
    assert all(m["status"] == "MISSING_RECOVERY_LEAD_TIME" for m in res["material_impacts"])


# ===========================================================================
# 3. Fractional Timing & Replenishment Boundary Tests (10-14)
# ===========================================================================


@pytest.mark.unit
def test_fractional_stockout_precision_and_order_evaluation():
    """Test 10: Fractional stockout time (10 / 3 = 3.333333h) is preserved without ceiling rounding."""
    tl = simulate_inventory_depletion(
        part_id="PART-FRAC",
        initial_stock=10.0,
        hourly_consumption=3.0,
        delay_duration_hours=8.0,
        recovery_lead_time_hours=5.0,
    )
    assert tl.exact_stockout_hour == pytest.approx(10.0 / 3.0, abs=1e-5)
    assert tl.status == "STOCKOUT"

    # With recovery lead time 5.0, exact threshold is 8.333333 (not rounded 4 + 5 = 9.0)
    impact = RippleImpactSummary(
        disrupted_supplier="SUP-01",
        affected_parts=["PART-FRAC"],
        affected_products=["PROD-01"],
        affected_orders=["ORD-EARLY", "ORD-GAP"],
        total_affected_nodes=3,
    )
    pred = predict_stockout_and_orders(
        depletion=tl,
        impact=impact,
        order_deadlines={"ORD-EARLY": 8.0, "ORD-GAP": 8.5},
        recovery_lead_time_hours=5.0,
    )
    assert pred.stockout_hour == pytest.approx(10.0 / 3.0, abs=1e-5)
    assert [o.order_id for o in pred.breached_orders] == ["ORD-EARLY"]


@pytest.mark.unit
def test_replenishment_boundary_conditions():
    """Tests 11-14: Zero inventory and exact/just-before/just-after replenishment boundaries."""
    # Zero inventory with positive delay + consumption -> stockout at 0.0h
    zero_start = simulate_inventory_depletion("P", 0.0, 2.0, delay_duration_hours=4.0, recovery_lead_time_hours=1.0)
    assert zero_start.exact_stockout_hour == 0.0
    assert zero_start.stockout_hour == 0.0
    assert zero_start.status == "STOCKOUT"

    # Zero inventory with zero delay and zero lead time (replenishment at t=0.0) -> NO_STOCKOUT
    zero_immediate = simulate_inventory_depletion("P", 0.0, 2.0, delay_duration_hours=0.0, recovery_lead_time_hours=0.0)
    assert zero_immediate.exact_stockout_hour is None
    assert zero_immediate.status == "NO_STOCKOUT"

    # Depletion = 10 / 2 = 5.0h; replenishment AT 5.0h (3.0 + 2.0) -> NO_STOCKOUT
    at_boundary = simulate_inventory_depletion("P", 10.0, 2.0, delay_duration_hours=3.0, recovery_lead_time_hours=2.0)
    assert at_boundary.exact_stockout_hour is None
    assert at_boundary.status == "NO_STOCKOUT"

    # Depletion = 5.0h; replenishment JUST BEFORE (3.0 + 1.99 = 4.99h) -> NO_STOCKOUT
    just_before = simulate_inventory_depletion("P", 10.0, 2.0, delay_duration_hours=3.0, recovery_lead_time_hours=1.99)
    assert just_before.exact_stockout_hour is None
    assert just_before.status == "NO_STOCKOUT"

    # Depletion = 5.0h; replenishment JUST AFTER (3.0 + 2.01 = 5.01h) -> STOCKOUT at 5.0h
    just_after = simulate_inventory_depletion("P", 10.0, 2.0, delay_duration_hours=3.0, recovery_lead_time_hours=2.01)
    assert just_after.exact_stockout_hour == 5.0
    assert just_after.status == "STOCKOUT"


# ===========================================================================
# 4. Recovery Lead-Time Propagation Tests (15-16)
# ===========================================================================


@pytest.mark.unit
def test_explicit_6hr_lead_time_propagates_to_depletion_instead_of_5hr_default():
    """Tests 15 & 16: Explicit 6h supplier/request lead time reaches depletion stage cleanly."""
    scenario = copy.deepcopy(load_scenario_dataset())
    # Configure PART-05 on SUP-02 test scenario so stock=5.5, rate=1.0/hr (depletes at 5.5h)
    # With SUP-02 recovery_lead_time_hours=6.0 and delay=0.0 -> resupply=6.0 > 5.5 -> STOCKOUT!
    # Under the old hardcoded 5.0 default, 5.5 < 5.0 was False (falsely missed stockout).
    for p in scenario["nodes"]["parts"]:
        if p["part_id"] == "PART-05":
            p["initial_stock_units"] = 5.5
            p["hourly_consumption_units"] = 1.0
        elif p["part_id"] in {"PART-03", "PART-04"}:
            p["initial_stock_units"] = 500.0
            p["hourly_consumption_units"] = 1.0

    graph = build_graph(scenario)
    event = create_disruption_event("SUP-02", delay_duration_hours=0.1)
    # Wait: use explicit delay=0.1 or supplier lead 6.0 -> resupply = 6.1 > 5.5;
    # let's test explicit override recovery_lead_time_hours=6.0 directly with delay=0.0 on supplier!
    res = run_disruption_simulation(event, graph, scenario, recovery_lead_time_hours=6.0)

    by_part = {m["part_id"]: m for m in res["material_impacts"]}
    assert res["recovery_lead_time_hours"] == 6.0
    assert by_part["PART-05"]["recovery_lead_time_hours"] == 6.0
    assert by_part["PART-05"]["status"] == "STOCKOUT"
    assert by_part["PART-05"]["exact_stockout_hour"] == 5.5

    # Now test with SUP-02's own supplier metadata (6.0h) without override, using PART-03=5.5 stock
    scenario2 = copy.deepcopy(load_scenario_dataset())
    for p in scenario2["nodes"]["parts"]:
        if p["part_id"] == "PART-03":
            p["initial_stock_units"] = 5.5
            p["hourly_consumption_units"] = 1.0
    graph2 = build_graph(scenario2)
    event2 = create_disruption_event("SUP-02", delay_duration_hours=0.1)
    res2 = run_disruption_simulation(event2, graph2, scenario2)
    assert res2["recovery_lead_time_hours"] == 6.0
    by_part2 = {m["part_id"]: m for m in res2["material_impacts"]}
    assert by_part2["PART-03"]["recovery_lead_time_hours"] == 6.0
    assert by_part2["PART-03"]["status"] == "STOCKOUT"


# ===========================================================================
# 5. Production-Unit Feasibility Tests (18-23)
# ===========================================================================


@pytest.mark.unit
def test_production_unit_feasibility_all_statuses():
    """Tests 18-23: Evaluates NOT_CONFIGURED, FEASIBLE, INACTIVE, INCOMPATIBLE, INSUFFICIENT_CAPACITY, assignments, INSUFFICIENT_DATA."""
    # Test 23: Empty list -> NOT_CONFIGURED (never PASS/FEASIBLE)
    not_cfg = evaluate_production_unit_feasibility([], required_product_quantities={"PROD-01": 65})
    assert not_cfg["status"] == "NOT_CONFIGURED"
    assert not_cfg["feasible"] is None
    assert not_cfg["configured"] is False

    # Test 18: Active & compatible with sufficient capacity
    feasible = evaluate_production_unit_feasibility(
        [{"unit_code": "LINE-1", "name": "Line 1", "capacity_per_hour": 10.0, "is_active": True}],
        required_product_quantities={"PROD-01": 65},
        available_hours=8.0,
    )
    assert feasible["status"] == "FEASIBLE"
    assert feasible["feasible"] is True
    assert feasible["usable_capacity_per_hour"] == 10.0
    assert feasible["unit_evaluations"][0]["required_hours"] == 6.5

    # Test 19: Inactive unit not considered feasible
    inactive = evaluate_production_unit_feasibility(
        [{"unit_code": "LINE-OFF", "name": "Offline", "capacity_per_hour": 50.0, "is_active": False}],
        required_product_quantities={"PROD-01": 10},
        available_hours=5.0,
    )
    assert inactive["status"] == "INACTIVE"
    assert inactive["feasible"] is False

    # Test 20: Incompatible unit not considered feasible
    incompatible = evaluate_production_unit_feasibility(
        [
            {
                "unit_code": "LINE-M2",
                "name": "Motor Line",
                "capacity_per_hour": 50.0,
                "is_active": True,
                "compatible_product_ids": ["PROD-02"],
            }
        ],
        required_product_quantities={"PROD-01": 10},
        available_hours=5.0,
    )
    assert incompatible["status"] == "INCOMPATIBLE"
    assert incompatible["feasible"] is False

    # Test 21: Insufficient capacity
    insuff_cap = evaluate_production_unit_feasibility(
        [{"unit_code": "LINE-SLOW", "name": "Slow", "capacity_per_hour": 5.0, "is_active": True}],
        required_product_quantities={"PROD-01": 65},
        available_hours=10.0,  # needs 13h > 10h
    )
    assert insuff_cap["status"] == "INSUFFICIENT_CAPACITY"
    assert insuff_cap["feasible"] is False

    # Test 22: Existing assignments consume free capacity
    assigned = evaluate_production_unit_feasibility(
        [{"unit_code": "LINE-1", "name": "Line 1", "capacity_per_hour": 20.0, "is_active": True}],
        required_product_quantities={"PROD-01": 65},
        available_hours=10.0,
        unit_assignments=[{"unit_code": "LINE-1", "assigned_capacity_per_hour": 15.0}],
    )
    # Usable drops from 20 to 5/hr -> 65/5 = 13h > 10h -> INSUFFICIENT_CAPACITY
    assert assigned["usable_capacity_per_hour"] == 5.0
    assert assigned["status"] == "INSUFFICIENT_CAPACITY"
    assert assigned["feasible"] is False

    # Missing capacity_per_hour -> INSUFFICIENT_DATA
    no_cap = evaluate_production_unit_feasibility(
        [{"unit_code": "LINE-NOCAP", "name": "No Cap", "capacity_per_hour": None, "is_active": True}],
        required_product_quantities={"PROD-01": 10},
    )
    assert no_cap["status"] == "INSUFFICIENT_DATA"
    assert no_cap["feasible"] is None


@pytest.mark.unit
def test_bfs_traversal_deque_preserves_reachability_and_depths():
    """Verify deque-based BFS matches expected downstream nodes and depth."""
    graph = build_graph(load_scenario_dataset())
    res = bfs_downstream_traversal(graph, "SUP-01")
    assert set(res["downstream_nodes"]) >= {"PART-01", "PART-02", "PART-05", "PROD-01", "ORD-01", "ORD-02"}
    assert res["depth"] == 3
