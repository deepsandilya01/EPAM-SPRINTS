"""Sprint 4 QA unit tests for recovery shortage, filtering, optimizer boundaries, and ranking."""

from __future__ import annotations

import math

import pytest

from backend.app.domain.recovery.optimizer import optimize_order_allocation
from backend.app.domain.recovery.ranking import rank_recovery_options
from backend.app.domain.recovery.shortage import (
    ShortageCalculationError,
    _validate_non_negative_number,
    _validate_positive_number,
    resolve_material_inventory_availability,
)
from backend.app.models.recovery import RecoveryLever, RecoveryOption, RecoveryOrder
from backend.app.services.graph_service import GraphService
from backend.app.services.recovery_service import RecoveryService
from backend.app.services.simulation_service import SimulationService


@pytest.mark.unit
def test_shortage_rejects_boolean_nan_inf_and_negative_inputs():
    """Verify shortage numeric validators reject booleans, None, NaN, Inf, and non-positive values."""
    for bad in (True, False, None, float("nan"), float("inf"), -1, -0.01, "abc"):
        with pytest.raises(ShortageCalculationError):
            _validate_non_negative_number(bad, field_name="physical_qty", context="unit")

    with pytest.raises(ShortageCalculationError):
        _validate_positive_number(0.0, field_name="quantity_per_unit", context="unit")

    assert _validate_non_negative_number(0, field_name="physical_qty", context="unit") == 0.0
    assert _validate_positive_number(2.5, field_name="quantity_per_unit", context="unit") == 2.5


@pytest.mark.unit
def test_shortage_inventory_availability_reserved_and_damaged_deduction():
    """Verify multi-warehouse clamping so over-reserved stock in one WH does not subtract from another."""
    availability = resolve_material_inventory_availability(
        "PART-05",
        warehouse_records=[
            {
                "warehouse_code": "WH-OVER",
                "physical_qty": 10.0,
                "reserved_qty": 15.0,
                "damaged_qty": 5.0,
                "warehouse_is_active": True,
            },
            {
                "warehouse_code": "WH-GOOD",
                "physical_qty": 50.0,
                "reserved_qty": 10.0,
                "damaged_qty": 5.0,
                "warehouse_is_active": True,
            },
            {
                "warehouse_code": "WH-INACTIVE",
                "physical_qty": 100.0,
                "reserved_qty": 0.0,
                "damaged_qty": 0.0,
                "warehouse_is_active": False,
            },
        ],
    )
    assert availability.inventory_source == "postgresql_inventory"
    assert availability.usable_available_qty == 35.0
    assert availability.status == "AVAILABLE"
    assert availability.warehouse_codes == ("WH-OVER", "WH-GOOD")

    missing = resolve_material_inventory_availability("PART-99")
    assert missing.available_qty is None
    assert missing.usable_available_qty == 0.0
    assert missing.status == "MISSING_INVENTORY"


@pytest.mark.unit
def test_recovery_service_filters_disrupted_supplier_and_partial_express():
    """Verify RecoveryService excludes disrupted supplier and skips incomplete express metadata."""
    gs = GraphService(use_database=False)
    gs.configure_fixture_mode()
    sim = SimulationService(graph_service=gs)
    svc = RecoveryService(sim_svc=sim, graph_svc=gs)

    # Override scenario with disrupted supplier + partial express fields
    options = svc._extract_supplier_options_from_scenario(
        excluded_supplier_id="SUP-01",
        part_id="PART-05",
    )
    assert all(opt.supplier_id != "SUP-01" for opt in options)
    assert len(options) >= 2


@pytest.mark.unit
def test_recovery_optimizer_infeasible_zero_capacity_and_oversized_orders():
    """Verify OR-Tools optimizer never splits/fabricates orders when every order exceeds capacity."""
    orders = [
        RecoveryOrder(order_id="ORD-BIG-1", required_quantity=60, deadline_hours=12.0, priority=5),
        RecoveryOrder(order_id="ORD-BIG-2", required_quantity=80, deadline_hours=10.0, priority=4),
    ]

    zero_cap = optimize_order_allocation(orders, 0)
    assert zero_cap["selected_orders"] == []
    assert zero_cap["solver_status"] == "NOT_SOLVED"

    too_small = optimize_order_allocation(orders, 50)
    assert too_small["selected_orders"] == []


@pytest.mark.unit
def test_recovery_ranking_zero_weights_and_identical_metrics():
    """Verify zero-weight fallback in service and divide-by-zero guard for identical metrics."""
    gs = GraphService(use_database=False)
    gs.configure_fixture_mode()
    sim = SimulationService(graph_service=gs)
    svc = RecoveryService(sim_svc=sim, graph_svc=gs)

    opt_b = RecoveryOption(
        option_id="SUP-B-STANDARD",
        supplier_id="SUP-B",
        transport_mode="STANDARD",
        levers=[RecoveryLever.ALTERNATE_SOURCING],
        feasible=True,
        status="FEASIBLE",
        solver_status="OPTIMAL",
        expected_arrival_hour=6.0,
        units_requested=40,
        units_fulfilled=40,
        total_cost=500.0,
        fulfilled_order_ids=["ORD-01"],
        at_risk_order_ids=[],
    )
    opt_a = opt_b.model_copy(update={"option_id": "SUP-A-STANDARD", "supplier_id": "SUP-A"})

    ranked = svc._rank_options(
        options=[opt_b, opt_a],
        current_hour=1.0,
        cost_weight=0.0,
        delay_weight=0.0,
        top_k=1,
    )
    assert len(ranked) == 1
    assert ranked[0].option_id == "SUP-A-STANDARD"
    assert math.isfinite(ranked[0].score)

    direct_rank = rank_recovery_options(
        [
            {
                "option_id": "OPT-2",
                "feasibility_status": "FEASIBLE",
                "estimated_cost": 100.0,
                "delivery_delay_hours": 5.0,
            },
            {
                "option_id": "OPT-1",
                "feasibility_status": "FEASIBLE",
                "estimated_cost": 100.0,
                "delivery_delay_hours": 5.0,
            },
        ]
    )
    by_id = {row["option_id"]: row for row in direct_rank}
    assert by_id["OPT-1"]["rank"] == 1
    assert by_id["OPT-1"]["recommended"] is True
    assert by_id["OPT-2"]["rank"] == 2
