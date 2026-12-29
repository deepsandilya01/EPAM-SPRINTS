
"""Tests for recovery candidate generation."""

import pytest
from ortools.sat.python import cp_model
from pydantic import ValidationError

from backend.app.models.recovery import (
    RecoveryLever,
    RecoveryOrder,
    RecoveryRejectionCode,
    RecoveryRequest,
    RecoveryResult,
    RecoveryStatus,
    SupplierOption,
)
from backend.app.recovery import RecoveryEngine
from backend.app.recovery.engine import rank_recovery_options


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



def test_engine_split_supply_combines_three_suppliers_for_120_harnesses():
    """Verify 120-unit shortage is jointly fulfilled across 50 + 40 + 30 suppliers."""
    request = RecoveryRequest(
        disruption_id="EVENT-SPLIT-120",
        part_id="PART-HARNESS",
        current_supplier_id="SUP-DISRUPTED",
        current_hour=0.0,
        stockout_hour=24.0,
        affected_orders=[
            RecoveryOrder(
                order_id="ORD-HARNESS",
                required_quantity=120,
                deadline_hours=20.0,
                priority=5,
            )
        ],
        supplier_options=[
            SupplierOption(
                supplier_id="SUP-A",
                available_quantity=50,
                capacity_units=50,
                lead_time_hours=8.0,
                worst_case_delay_hours=2.0,
                unit_cost=10.0,
            ),
            SupplierOption(
                supplier_id="SUP-B",
                available_quantity=40,
                capacity_units=40,
                lead_time_hours=9.0,
                worst_case_delay_hours=2.0,
                unit_cost=12.0,
            ),
            SupplierOption(
                supplier_id="SUP-C",
                available_quantity=30,
                capacity_units=30,
                lead_time_hours=10.0,
                worst_case_delay_hours=2.0,
                unit_cost=15.0,
            ),
        ],
    )

    result = RecoveryEngine().generate_options(request)

    assert result.status == RecoveryStatus.SUCCESS
    top = result.options[0]
    assert top.rank == 1
    assert top.is_split_supply is True
    assert RecoveryLever.SPLIT_SUPPLY in top.levers
    assert top.status == "FEASIBLE"
    assert top.units_fulfilled == 120
    assert top.remaining_shortage == 0
    assert top.fulfilled_order_ids == ["ORD-HARNESS"]
    assert top.at_risk_order_ids == []
    assert {s.supplier_id: s.allocated_quantity for s in top.supplier_allocations} == {
        "SUP-A": 50,
        "SUP-B": 40,
        "SUP-C": 30,
    }


def test_engine_partial_split_supply_tracks_remaining_shortage():
    request = RecoveryRequest(
        disruption_id="EVENT-PARTIAL",
        part_id="PART-01",
        affected_orders=[
            RecoveryOrder(
                order_id="ORD-120",
                required_quantity=120,
                deadline_hours=24.0,
                priority=5,
            )
        ],
        supplier_options=[
            SupplierOption(
                supplier_id="SUP-A",
                available_quantity=50,
                capacity_units=50,
                lead_time_hours=6.0,
                unit_cost=10.0,
            ),
            SupplierOption(
                supplier_id="SUP-B",
                available_quantity=40,
                capacity_units=40,
                lead_time_hours=8.0,
                unit_cost=12.0,
            ),
        ],
    )

    result = RecoveryEngine().generate_options(request)

    assert result.status == RecoveryStatus.SUCCESS
    top = result.options[0]
    assert top.is_split_supply is True
    assert top.units_fulfilled == 90
    assert top.remaining_shortage == 30
    assert top.status == "FEASIBLE_PARTIAL"
    assert top.fulfilled_order_ids == []
    assert top.partially_fulfilled_order_ids == ["ORD-120"]
    assert top.at_risk_order_ids == ["ORD-120"]


def test_engine_deadline_boundary_before_exact_after_and_worst_case_delay():
    """Verify arrival before/at deadline succeeds, while after or worst-case fails."""
    request = RecoveryRequest(
        disruption_id="EVENT-DL",
        part_id="PART-02",
        current_hour=2.0,
        stockout_hour=20.0,
        affected_orders=[
            RecoveryOrder(
                order_id="ORD-10",
                required_quantity=20,
                deadline_hours=12.0,
                priority=5,
            )
        ],
        supplier_options=[
            SupplierOption(
                supplier_id="SUP-BEFORE",
                available_quantity=20,
                capacity_units=20,
                lead_time_hours=6.0,  # arrives 8.0 <= 12.0
                worst_case_delay_hours=2.0,  # worst-case 10.0 <= 12.0
                unit_cost=14.0,
            ),
            SupplierOption(
                supplier_id="SUP-EXACT",
                available_quantity=20,
                capacity_units=20,
                lead_time_hours=10.0,  # arrives exactly 12.0 == 12.0
                worst_case_delay_hours=0.0,
                unit_cost=10.0,
            ),
            SupplierOption(
                supplier_id="SUP-AFTER-DL",
                available_quantity=20,
                capacity_units=20,
                lead_time_hours=11.0,  # arrives 13.0 > 12.0
                worst_case_delay_hours=0.0,
                unit_cost=5.0,
            ),
            SupplierOption(
                supplier_id="SUP-WC-DELAY",
                available_quantity=20,
                capacity_units=20,
                lead_time_hours=8.0,  # arrives 10.0 <= 12.0
                worst_case_delay_hours=4.0,  # worst-case 14.0 > 12.0
                unit_cost=6.0,
            ),
            SupplierOption(
                supplier_id="SUP-WC-STOCKOUT",
                available_quantity=20,
                capacity_units=20,
                lead_time_hours=15.0,  # 17.0 <= stockout 20.0 (and > dl)
                worst_case_delay_hours=5.0,  # worst-case 22.0 > stockout 20.0
                unit_cost=4.0,
            ),
        ],
    )

    result = RecoveryEngine().generate_options(request)

    assert result.status == RecoveryStatus.SUCCESS
    feasible_suppliers = {opt.supplier_id for opt in result.options}
    assert feasible_suppliers == {"SUP-BEFORE", "SUP-EXACT"}

    reasons_by_supplier = {
        rc.supplier_id: rc.reason_codes for rc in result.rejected_candidates
    }
    assert (
        RecoveryRejectionCode.ARRIVAL_AFTER_ORDER_DEADLINE.value
        in reasons_by_supplier["SUP-AFTER-DL"]
    )
    assert (
        RecoveryRejectionCode.WORST_CASE_DELAY_INFEASIBLE.value
        in reasons_by_supplier["SUP-WC-DELAY"]
    )
    assert (
        RecoveryRejectionCode.WORST_CASE_DELAY_INFEASIBLE.value
        in reasons_by_supplier["SUP-WC-STOCKOUT"]
    )


def test_engine_rejects_stock_capacity_unavailable_and_duplicate_candidates():
    request = RecoveryRequest(
        disruption_id="EVENT-REJ",
        part_id="PART-03",
        current_supplier_id="SUP-CURR",
        affected_orders=[
            RecoveryOrder(
                order_id="ORD-1",
                required_quantity=10,
                deadline_hours=24.0,
                priority=4,
            )
        ],
        supplier_options=[
            SupplierOption(
                supplier_id="SUP-CURR",
                available_quantity=100,
                capacity_units=100,
                lead_time_hours=1.0,
                unit_cost=1.0,
            ),
            SupplierOption(
                supplier_id="SUP-NO-STOCK",
                available_quantity=0,
                capacity_units=20,
                lead_time_hours=4.0,
                unit_cost=10.0,
            ),
            SupplierOption(
                supplier_id="SUP-NO-CAP",
                available_quantity=20,
                capacity_units=0,
                lead_time_hours=4.0,
                unit_cost=10.0,
            ),
            SupplierOption(
                supplier_id="SUP-UNAVAIL",
                available_quantity=20,
                capacity_units=20,
                lead_time_hours=4.0,
                unit_cost=10.0,
                is_available=False,
            ),
            SupplierOption(
                supplier_id="SUP-BAD-EXP",
                available_quantity=20,
                capacity_units=20,
                lead_time_hours=4.0,
                unit_cost=10.0,
                express_available=True,
                express_lead_time_hours=None,
                express_unit_cost=None,
            ),
            SupplierOption(
                supplier_id="SUP-BAD-EXP",
                available_quantity=20,
                capacity_units=20,
                lead_time_hours=4.0,
                unit_cost=10.0,
            ),
        ],
    )

    result = RecoveryEngine().generate_options(request)

    assert result.status == RecoveryStatus.SUCCESS
    assert [opt.supplier_id for opt in result.options] == ["SUP-BAD-EXP"]
    reasons = [
        (rc.supplier_id, rc.transport_mode, rc.reason_codes)
        for rc in result.rejected_candidates
    ]
    assert (
        "SUP-NO-STOCK",
        "STANDARD",
        [RecoveryRejectionCode.INSUFFICIENT_SUPPLIER_STOCK.value],
    ) in reasons
    assert (
        "SUP-NO-CAP",
        "STANDARD",
        [RecoveryRejectionCode.SUPPLIER_CAPACITY_EXCEEDED.value],
    ) in reasons
    assert (
        "SUP-UNAVAIL",
        "STANDARD",
        [RecoveryRejectionCode.INVALID_RECOVERY_CANDIDATE.value],
    ) in reasons
    assert (
        "SUP-BAD-EXP",
        "EXPRESS",
        [RecoveryRejectionCode.INVALID_RECOVERY_CANDIDATE.value],
    ) in reasons
    assert (
        "SUP-BAD-EXP",
        "STANDARD",
        [RecoveryRejectionCode.INVALID_RECOVERY_CANDIDATE.value],
    ) in reasons


def test_engine_ranking_priority_then_shortage_then_cost_speed():
    """Rank options by priority recovery, remaining shortage, and cost/speed score."""
    request = RecoveryRequest(
        disruption_id="EVENT-RANK",
        part_id="PART-04",
        cost_weight=0.5,
        speed_weight=0.5,
        affected_orders=[
            RecoveryOrder(
                order_id="ORD-1",
                required_quantity=10,
                deadline_hours=20.0,
                priority=5,
            )
        ],
        supplier_options=[
            SupplierOption(
                supplier_id="SUP-PARTIAL",
                available_quantity=5,
                capacity_units=5,
                lead_time_hours=2.0,
                unit_cost=5.0,
            ),
            SupplierOption(
                supplier_id="SUP-SLOW-EXPENSIVE",
                available_quantity=10,
                capacity_units=10,
                lead_time_hours=12.0,
                unit_cost=15.0,
            ),
            SupplierOption(
                supplier_id="SUP-FAST-MID",
                available_quantity=10,
                capacity_units=10,
                lead_time_hours=3.0,
                unit_cost=15.0,
            ),
        ],
    )

    result = RecoveryEngine().generate_options(request)

    assert result.status == RecoveryStatus.SUCCESS
    assert [opt.supplier_id for opt in result.options] == [
        "SPLIT_SUPPLY",
        "SUP-FAST-MID",
        "SUP-SLOW-EXPENSIVE",
        "SUP-PARTIAL",
    ]
    assert [opt.rank for opt in result.options] == [1, 2, 3, 4]
    assert result.options[0].total_cost == 100.0
    assert (
        result.options[0].cost_speed_score
        < result.options[1].cost_speed_score
        < result.options[2].cost_speed_score
    )

    # Shifting weights strongly toward cost should still rank full over partial.
    cost_request = request.model_copy(
        update={
            "cost_weight": 0.95,
            "speed_weight": 0.05,
            "supplier_options": [
                SupplierOption(
                    supplier_id="SUP-CHEAP",
                    available_quantity=10,
                    capacity_units=10,
                    lead_time_hours=10.0,
                    unit_cost=8.0,
                ),
                SupplierOption(
                    supplier_id="SUP-EXPENSIVE-FAST",
                    available_quantity=10,
                    capacity_units=10,
                    lead_time_hours=4.0,
                    unit_cost=20.0,
                ),
            ],
        }
    )
    cost_result = RecoveryEngine().generate_options(cost_request)
    assert cost_result.options[0].supplier_id == "SUP-CHEAP"


def test_engine_handles_zero_shortage_and_negative_validation():
    zero_req = RecoveryRequest(
        disruption_id="EVENT-ZERO",
        part_id="PART-05",
        affected_orders=[
            RecoveryOrder(
                order_id="ORD-Z",
                required_quantity=10,
                shortage_quantity=0,
                deadline_hours=10.0,
                priority=5,
            )
        ],
        supplier_options=[
            SupplierOption(
                supplier_id="SUP-1",
                available_quantity=10,
                capacity_units=10,
                lead_time_hours=2.0,
                unit_cost=10.0,
            )
        ],
    )
    zero_res = RecoveryEngine().generate_options(zero_req)
    assert zero_res.status == RecoveryStatus.SUCCESS
    assert zero_res.options == []

    with pytest.raises(ValidationError):
        RecoveryOrder(
            order_id="ORD-BAD",
            required_quantity=-1,
            deadline_hours=10.0,
        )

    with pytest.raises(ValidationError):
        SupplierOption(
            supplier_id="SUP-BAD",
            available_quantity=-5,
            capacity_units=10,
            lead_time_hours=2.0,
            unit_cost=10.0,
        )


def test_engine_excludes_infeasible_solver_options_and_is_deterministic(monkeypatch):
    req = sample_request()
    engine = RecoveryEngine()
    res1 = engine.generate_options(req)
    res2 = engine.generate_options(req)

    # Strict determinism across identical invocations & JSON serialization roundtrip.
    assert res1.model_dump() == res2.model_dump()
    roundtrip = RecoveryResult.model_validate(res1.model_dump())
    assert roundtrip == res1

    # rank_recovery_options must never include infeasible / invalid solver statuses.
    bad_opt = res1.options[0].model_copy(
        update={"option_id": "BAD-INF", "feasible": False, "solver_status": "INFEASIBLE"}
    )
    bad_unknown = res1.options[0].model_copy(
        update={"option_id": "BAD-UNK", "feasible": True, "solver_status": "UNKNOWN"}
    )
    ranked = rank_recovery_options([bad_opt, bad_unknown, res1.options[0]])
    assert [opt.option_id for opt in ranked] == [res1.options[0].option_id]

    # When CP-SAT solver fails with MODEL_INVALID, engine returns NO_FEASIBLE_SOLUTION.
    class InvalidModelSolver:
        def Solve(self, _model):
            return cp_model.MODEL_INVALID

        def StatusName(self, status):
            return "MODEL_INVALID" if status == cp_model.MODEL_INVALID else "OTHER"

    monkeypatch.setattr(
        "backend.app.recovery.optimizer._new_solver",
        lambda time_limit_seconds=2.0: InvalidModelSolver(),
    )
    err_res = engine.generate_options(req)
    assert err_res.status == RecoveryStatus.NO_FEASIBLE_SOLUTION
    assert err_res.options == []
    assert any("MODEL_INVALID" in rc.reason_codes for rc in err_res.rejected_candidates)
