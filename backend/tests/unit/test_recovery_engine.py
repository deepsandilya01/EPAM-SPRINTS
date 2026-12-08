
"""Tests for recovery candidate generation."""

from backend.app.models.recovery import (
    RecoveryOrder,
    RecoveryRequest,
    RecoveryStatus,
    SupplierOption,
)
from backend.app.recovery.engine import RecoveryEngine


def sample_request():
    return RecoveryRequest(
        disruption_id="EVENT-001",
        part_id="PART-05",
        current_supplier_id="SUP-01",
        current_hour=0,
        stockout_hour=30,
        affected_orders=[
            RecoveryOrder(
                order_id="ORD-01",
                required_quantity=10,
                deadline_hours=20,
                priority=5,
            ),
            RecoveryOrder(
                order_id="ORD-02",
                required_quantity=5,
                deadline_hours=24,
                priority=3,
            ),
        ],
        supplier_options=[
            SupplierOption(
                supplier_id="SUP-02",
                available_quantity=30,
                capacity_units=30,
                lead_time_hours=8,
                unit_cost=12,
                express_available=True,
                express_lead_time_hours=3,
                express_unit_cost=16,
            ),
            SupplierOption(
                supplier_id="SUP-03",
                available_quantity=30,
                capacity_units=30,
                lead_time_hours=6,
                unit_cost=14,
            ),
        ],
    )


def test_generates_multiple_options():
    result = RecoveryEngine().generate_options(sample_request())

    assert result.status == RecoveryStatus.SUCCESS
    assert len(result.options) >= 3


def test_generates_express_option():
    result = RecoveryEngine().generate_options(sample_request())

    express_options = [
        option
        for option in result.options
        if option.transport_mode == "EXPRESS"
    ]

    assert len(express_options) >= 1


def test_does_not_use_current_supplier_as_alternate():
    result = RecoveryEngine().generate_options(sample_request())

    assert all(
        option.supplier_id != "SUP-01"
        for option in result.options
    )


def test_rejects_supplier_arriving_after_stockout():
    request = sample_request()

    request.supplier_options = [
        SupplierOption(
            supplier_id="SUP-04",
            available_quantity=30,
            capacity_units=30,
            lead_time_hours=40,
            unit_cost=10,
        )
    ]

    result = RecoveryEngine().generate_options(request)

    assert result.status == RecoveryStatus.NO_FEASIBLE_SOLUTION
    assert result.options == []

    assert any(
        "ARRIVAL_AFTER_STOCKOUT" in item.reason_codes
        for item in result.rejected_candidates
    )


def test_handles_insufficient_input_data():
    request = RecoveryRequest(
        disruption_id="EVENT-002",
        part_id="PART-05",
    )

    result = RecoveryEngine().generate_options(request)

    assert result.status == RecoveryStatus.INSUFFICIENT_DATA
    assert result.options == []


def test_does_not_claim_unfulfilled_orders_are_saved():
    request = sample_request()

    request.supplier_options = [
        SupplierOption(
            supplier_id="SUP-02",
            available_quantity=10,
            capacity_units=10,
            lead_time_hours=3,
            unit_cost=12,
        )
    ]

    result = RecoveryEngine().generate_options(request)

    assert result.status == RecoveryStatus.SUCCESS

    option = result.options[0]

    assert option.units_fulfilled == 10
    assert option.status == "FEASIBLE_PARTIAL"
    assert option.at_risk_order_ids
