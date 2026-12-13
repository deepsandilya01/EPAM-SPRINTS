"""Unit tests for Sprint 3 recovery feasibility and business-rule validation (REC-03, REC-04)."""

from __future__ import annotations

import pytest

from backend.app.domain.recovery.feasibility import (
    FeasibilityReasonCode,
    get_valid_transport_modes,
    is_alternate_supplier,
    validate_option_feasibility,
    validate_solved_option,
)
from backend.app.models.recovery import (
    RecoveryLever,
    RecoveryOption,
    RecoveryOrder,
    RecoveryRequest,
    SupplierOption,
)


def _base_request(
    *,
    current_hour: float = 0.0,
    stockout_hour: float | None = 8.0,
    orders: list[RecoveryOrder] | None = None,
) -> RecoveryRequest:
    return RecoveryRequest(
        disruption_id="EVT-FEAS-01",
        part_id="PART-05",
        current_supplier_id="SUP-01",
        current_hour=current_hour,
        stockout_hour=stockout_hour,
        affected_orders=orders
        if orders is not None
        else [
            RecoveryOrder(
                order_id="ORD-01",
                required_quantity=20,
                deadline_hours=10.0,
                priority=5,
            ),
            RecoveryOrder(
                order_id="ORD-02",
                required_quantity=10,
                deadline_hours=12.0,
                priority=3,
            ),
        ],
        supplier_options=[],
    )


def _base_supplier(**overrides) -> SupplierOption:
    payload = {
        "supplier_id": "SUP-02",
        "available_quantity": 50,
        "capacity_units": 40,
        "lead_time_hours": 5.0,
        "unit_cost": 14.0,
        "express_available": False,
    }
    payload.update(overrides)
    return SupplierOption(**payload)


@pytest.mark.unit
def test_is_alternate_supplier_excludes_disrupted_supplier():
    sup_disrupted = _base_supplier(supplier_id="SUP-01")
    sup_alt = _base_supplier(supplier_id="SUP-02")

    assert is_alternate_supplier(sup_disrupted, "SUP-01") is False
    assert is_alternate_supplier(sup_alt, "SUP-01") is True
    assert is_alternate_supplier(sup_disrupted, None) is True


@pytest.mark.unit
def test_incomplete_express_metadata_is_rejected_without_breaking_standard():
    """UT-REC-05: Express enabled without lead time or unit cost emits INCOMPLETE_EXPRESS_DATA."""
    supplier = _base_supplier(
        express_available=True,
        express_lead_time_hours=3.0,
        express_unit_cost=None,
    )

    modes, rejected = get_valid_transport_modes(supplier)

    assert [m["mode"] for m in modes] == ["STANDARD"]
    assert len(rejected) == 1
    assert rejected[0].transport_mode == "EXPRESS"
    assert FeasibilityReasonCode.INCOMPLETE_EXPRESS_DATA.value in rejected[0].reason_codes


@pytest.mark.unit
def test_rejects_zero_stock_and_zero_capacity_with_multiple_reason_codes():
    """UT-FEAS-01: Zero stock and zero capacity produce both standardized reason codes."""
    request = _base_request()
    supplier = _base_supplier(available_quantity=0, capacity_units=0, lead_time_hours=4.0)

    evaluation = validate_option_feasibility(request, supplier)

    assert evaluation.is_feasible is False
    assert evaluation.rejection is not None
    assert FeasibilityReasonCode.NO_AVAILABLE_STOCK.value in evaluation.rejection.reason_codes
    assert FeasibilityReasonCode.NO_SUPPLIER_CAPACITY.value in evaluation.rejection.reason_codes


@pytest.mark.unit
def test_arrival_equal_to_stockout_hour_allowed_and_after_rejected():
    """UT-FEAS-02: Boundary check at stockout_hour (equal allowed, > stockout rejected)."""
    request = _base_request(current_hour=0.0, stockout_hour=8.0)

    on_time = validate_option_feasibility(request, _base_supplier(lead_time_hours=8.0))
    too_late = validate_option_feasibility(request, _base_supplier(lead_time_hours=8.01))

    assert on_time.is_feasible is True
    assert on_time.arrival_hour == 8.0
    assert too_late.is_feasible is False
    assert too_late.rejection is not None
    assert FeasibilityReasonCode.ARRIVAL_AFTER_STOCKOUT.value in too_late.rejection.reason_codes


@pytest.mark.unit
def test_order_deadline_boundary_equal_vs_exceeded():
    """UT-FEAS-03: arrival == deadline is eligible; arrival > deadline triggers DEADLINE_CONSTRAINT."""
    orders = [
        RecoveryOrder(order_id="ORD-BOUNDARY", required_quantity=10, deadline_hours=10.0, priority=5)
    ]
    request = _base_request(current_hour=0.0, stockout_hour=None, orders=orders)

    at_deadline = validate_option_feasibility(request, _base_supplier(lead_time_hours=10.0))
    past_deadline = validate_option_feasibility(request, _base_supplier(lead_time_hours=10.05))

    assert at_deadline.is_feasible is True
    assert [o.order_id for o in at_deadline.eligible_orders] == ["ORD-BOUNDARY"]
    assert past_deadline.is_feasible is False
    assert past_deadline.rejection is not None
    assert FeasibilityReasonCode.DEADLINE_CONSTRAINT.value in past_deadline.rejection.reason_codes


@pytest.mark.unit
def test_insufficient_capacity_for_smallest_eligible_order_rejects_candidate():
    """UT-FEAS-04: Positive usable capacity below smallest eligible order rejects with INSUFFICIENT_CAPACITY."""
    orders = [
        RecoveryOrder(order_id="ORD-BIG", required_quantity=25, deadline_hours=12.0, priority=5)
    ]
    request = _base_request(orders=orders)
    supplier = _base_supplier(available_quantity=20, capacity_units=100, lead_time_hours=4.0)

    evaluation = validate_option_feasibility(request, supplier)

    assert evaluation.is_feasible is False
    assert evaluation.usable_capacity == 20
    assert evaluation.rejection is not None
    assert FeasibilityReasonCode.INSUFFICIENT_CAPACITY.value in evaluation.rejection.reason_codes


@pytest.mark.unit
def test_missing_orders_or_negative_lead_time_returns_missing_required_data():
    """Missing affected_orders or negative lead time produces MISSING_REQUIRED_DATA."""
    empty_orders_req = _base_request(orders=[])
    supplier = _base_supplier(lead_time_hours=4.0)

    eval_empty = validate_option_feasibility(empty_orders_req, supplier)
    eval_neg_lt = validate_option_feasibility(_base_request(), supplier, lead_time_hours=-1.0)

    for ev in (eval_empty, eval_neg_lt):
        assert ev.is_feasible is False
        assert ev.rejection is not None
        assert FeasibilityReasonCode.MISSING_REQUIRED_DATA.value in ev.rejection.reason_codes


@pytest.mark.unit
def test_usable_capacity_enforces_min_of_stock_and_capacity():
    """Usable capacity must always equal min(available_quantity, capacity_units)."""
    request = _base_request(
        orders=[RecoveryOrder(order_id="ORD-01", required_quantity=10, deadline_hours=10.0, priority=5)]
    )

    eval_stock_bound = validate_option_feasibility(
        request, _base_supplier(available_quantity=12, capacity_units=50, lead_time_hours=4.0)
    )
    eval_cap_bound = validate_option_feasibility(
        request, _base_supplier(available_quantity=50, capacity_units=15, lead_time_hours=4.0)
    )

    assert eval_stock_bound.usable_capacity == 12
    assert eval_cap_bound.usable_capacity == 15


@pytest.mark.unit
def test_post_solver_hard_constraint_audit_rejects_violations():
    """UT-FEAS-05 / REC-04: Post-solver audit flags capacity, zero-unit, and deadline violations."""
    supplier = _base_supplier(available_quantity=30, capacity_units=20, lead_time_hours=4.0)
    orders_by_id = {
        "ORD-01": RecoveryOrder(order_id="ORD-01", required_quantity=15, deadline_hours=6.0, priority=5)
    }

    bad_option = RecoveryOption(
        option_id="SUP-02-STANDARD",
        supplier_id="SUP-02",
        transport_mode="STANDARD",
        levers=[RecoveryLever.ALTERNATE_SOURCING],
        feasible=True,
        status="FEASIBLE",
        solver_status="OPTIMAL",
        expected_arrival_hour=8.0,  # exceeds ORD-01 deadline of 6.0
        units_requested=15,
        units_fulfilled=25,  # exceeds usable_capacity of 20
        total_cost=350.0,
        fulfilled_order_ids=["ORD-01"],
        at_risk_order_ids=[],
    )

    is_valid, violations = validate_solved_option(bad_option, supplier, orders_by_id)

    assert is_valid is False
    assert FeasibilityReasonCode.NO_SUPPLIER_CAPACITY.value in violations
    assert FeasibilityReasonCode.DEADLINE_CONSTRAINT.value in violations
