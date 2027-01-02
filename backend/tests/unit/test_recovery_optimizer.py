
"""Tests for the OR-Tools recovery optimizer."""

from ortools.sat.python import cp_model

from backend.app.models.recovery import RecoveryOrder, RecoveryRejectionCode
from backend.app.recovery.optimizer import (
    CandidateAction,
    optimize_order_allocation,
    optimize_split_supply_allocation,
)


def test_optimizer_respects_capacity():
    orders = [
        RecoveryOrder(
            order_id="ORD-01",
            required_quantity=5,
            deadline_hours=10,
            priority=5,
        ),
        RecoveryOrder(
            order_id="ORD-02",
            required_quantity=5,
            deadline_hours=12,
            priority=3,
        ),
    ]

    result = optimize_order_allocation(orders, capacity_units=5)

    selected_ids = [
        order.order_id for order in result["selected_orders"]
    ]

    assert selected_ids == ["ORD-01"]


def test_optimizer_selects_all_orders_when_capacity_is_sufficient():
    orders = [
        RecoveryOrder(
            order_id="ORD-01",
            required_quantity=5,
            deadline_hours=10,
            priority=5,
        ),
        RecoveryOrder(
            order_id="ORD-02",
            required_quantity=5,
            deadline_hours=12,
            priority=3,
        ),
    ]

    result = optimize_order_allocation(orders, capacity_units=10)

    assert len(result["selected_orders"]) == 2


def test_optimizer_returns_empty_for_zero_capacity():
    orders = [
        RecoveryOrder(
            order_id="ORD-01",
            required_quantity=5,
            deadline_hours=10,
            priority=5,
        )
    ]

    result = optimize_order_allocation(orders, capacity_units=0)

    assert result["selected_orders"] == []
    assert result["solver_status"] == "NOT_SOLVED"


def test_optimizer_prefers_higher_priority_order():
    orders = [
        RecoveryOrder(
            order_id="ORD-LOW",
            required_quantity=5,
            deadline_hours=8,
            priority=1,
        ),
        RecoveryOrder(
            order_id="ORD-HIGH",
            required_quantity=5,
            deadline_hours=20,
            priority=5,
        ),
    ]

    result = optimize_order_allocation(orders, capacity_units=5)

    selected_ids = [
        order.order_id for order in result["selected_orders"]
    ]

    assert selected_ids == ["ORD-HIGH"]



def test_lexicographic_priority_never_displaced_by_multiple_lower_priority_orders():
    """Two lower-priority orders must not displace one priority-5 order."""
    orders = [
        RecoveryOrder(
            order_id="ORD-LOW-1",
            required_quantity=2,
            deadline_hours=6,
            priority=3,
        ),
        RecoveryOrder(
            order_id="ORD-LOW-2",
            required_quantity=2,
            deadline_hours=7,
            priority=3,
        ),
        RecoveryOrder(
            order_id="ORD-HIGH",
            required_quantity=5,
            deadline_hours=20,
            priority=5,
        ),
    ]

    result = optimize_order_allocation(orders, capacity_units=5)

    assert result["solver_status"] in ("OPTIMAL", "FEASIBLE")
    assert [o.order_id for o in result["selected_orders"]] == ["ORD-HIGH"]


def test_split_supply_single_supplier_fulfils_complete_shortage():
    orders = [
        RecoveryOrder(
            order_id="ORD-01",
            required_quantity=60,
            deadline_hours=24,
            priority=5,
        )
    ]
    candidates = [
        CandidateAction(
            supplier_id="SUP-A",
            transport_mode="STANDARD",
            available_quantity=100,
            supplier_capacity_units=80,
            action_capacity_units=80,
            expected_arrival_hour=10.0,
            worst_case_arrival_hour=12.0,
            unit_cost=12.0,
        )
    ]

    result = optimize_split_supply_allocation(orders, candidates)

    assert result["feasible"] is True
    assert result["solver_status"] == "OPTIMAL"
    assert result["units_fulfilled"] == 60
    assert result["remaining_shortage"] == 0
    assert result["total_cost"] == 720.0
    assert result["order_fulfilled_quantities"] == {"ORD-01": 60}


def test_split_supply_multiple_suppliers_jointly_fulfil_shortage():
    """Three suppliers (50 + 40 + 30) jointly fulfil a 120-unit shortage."""
    orders = [
        RecoveryOrder(
            order_id="ORD-120",
            required_quantity=120,
            deadline_hours=24,
            priority=5,
        )
    ]
    candidates = [
        CandidateAction(
            supplier_id="SUP-A",
            transport_mode="STANDARD",
            available_quantity=50,
            supplier_capacity_units=50,
            action_capacity_units=50,
            expected_arrival_hour=8.0,
            worst_case_arrival_hour=10.0,
            unit_cost=10.0,
        ),
        CandidateAction(
            supplier_id="SUP-B",
            transport_mode="STANDARD",
            available_quantity=40,
            supplier_capacity_units=40,
            action_capacity_units=40,
            expected_arrival_hour=9.0,
            worst_case_arrival_hour=11.0,
            unit_cost=12.0,
        ),
        CandidateAction(
            supplier_id="SUP-C",
            transport_mode="STANDARD",
            available_quantity=30,
            supplier_capacity_units=30,
            action_capacity_units=30,
            expected_arrival_hour=10.0,
            worst_case_arrival_hour=12.0,
            unit_cost=15.0,
        ),
    ]

    result = optimize_split_supply_allocation(orders, candidates)

    assert result["feasible"] is True
    assert result["solver_status"] == "OPTIMAL"
    assert result["units_requested"] == 120
    assert result["units_fulfilled"] == 120
    assert result["remaining_shortage"] == 0
    by_supplier = {
        a["supplier_id"]: a["allocated_quantity"]
        for a in result["allocations"]
    }
    assert by_supplier == {"SUP-A": 50, "SUP-B": 40, "SUP-C": 30}
    assert result["total_cost"] == round(50 * 10 + 40 * 12 + 30 * 15, 2)


def test_split_supply_partial_fulfilment_and_stock_capacity_limits():
    orders = [
        RecoveryOrder(
            order_id="ORD-120",
            required_quantity=120,
            deadline_hours=24,
            priority=5,
        )
    ]
    candidates = [
        CandidateAction(
            supplier_id="SUP-STOCK-CAP",
            transport_mode="STANDARD",
            available_quantity=35,
            supplier_capacity_units=60,
            action_capacity_units=60,
            expected_arrival_hour=8.0,
            worst_case_arrival_hour=10.0,
            unit_cost=10.0,
        ),
        CandidateAction(
            supplier_id="SUP-ACTION-CAP",
            transport_mode="EXPRESS",
            available_quantity=90,
            supplier_capacity_units=70,
            action_capacity_units=25,
            expected_arrival_hour=4.0,
            worst_case_arrival_hour=5.0,
            unit_cost=14.0,
        ),
    ]

    result = optimize_split_supply_allocation(orders, candidates)

    assert result["feasible"] is True
    assert result["units_fulfilled"] == 60
    assert result["remaining_shortage"] == 60
    assert result["order_fulfilled_quantities"] == {"ORD-120": 60}
    assert result["order_remaining_shortages"] == {"ORD-120": 60}


def test_split_supply_respects_shared_supplier_capacity_across_orders_and_modes():
    """Shared supplier capacity caps total usage across STANDARD and EXPRESS."""
    orders = [
        RecoveryOrder(
            order_id="ORD-URGENT",
            required_quantity=40,
            deadline_hours=6,
            priority=5,
        ),
        RecoveryOrder(
            order_id="ORD-NORMAL",
            required_quantity=40,
            deadline_hours=15,
            priority=3,
        ),
    ]
    candidates = [
        CandidateAction(
            supplier_id="SUP-SHARED",
            transport_mode="STANDARD",
            available_quantity=100,
            supplier_capacity_units=60,
            action_capacity_units=60,
            expected_arrival_hour=12.0,
            worst_case_arrival_hour=12.0,
            unit_cost=10.0,
        ),
        CandidateAction(
            supplier_id="SUP-SHARED",
            transport_mode="EXPRESS",
            available_quantity=100,
            supplier_capacity_units=60,
            action_capacity_units=60,
            expected_arrival_hour=4.0,
            worst_case_arrival_hour=4.0,
            unit_cost=20.0,
        ),
    ]

    result = optimize_split_supply_allocation(
        orders, candidates, cost_weight=0.8, speed_weight=0.2
    )

    assert result["feasible"] is True
    assert result["units_fulfilled"] == 60
    assert result["remaining_shortage"] == 20
    assert result["order_fulfilled_quantities"] == {
        "ORD-URGENT": 40,
        "ORD-NORMAL": 20,
    }
    total_from_supplier = sum(a["allocated_quantity"] for a in result["allocations"])
    assert total_from_supplier == 60


def test_split_supply_minimizes_total_shortage_after_priority():
    """High priority is recovered first; remaining capacity minimizes total shortage."""
    orders = [
        RecoveryOrder(
            order_id="ORD-P5",
            required_quantity=30,
            deadline_hours=20,
            priority=5,
        ),
        RecoveryOrder(
            order_id="ORD-P2",
            required_quantity=50,
            deadline_hours=20,
            priority=2,
        ),
    ]
    candidates = [
        CandidateAction(
            supplier_id="SUP-1",
            transport_mode="STANDARD",
            available_quantity=65,
            supplier_capacity_units=65,
            action_capacity_units=65,
            expected_arrival_hour=8.0,
            worst_case_arrival_hour=10.0,
            unit_cost=10.0,
        )
    ]

    result = optimize_split_supply_allocation(orders, candidates)

    assert result["feasible"] is True
    assert result["order_fulfilled_quantities"] == {"ORD-P5": 30, "ORD-P2": 35}
    assert result["priority_shortage_recovered"] == {5: 30, 2: 35}
    assert result["remaining_shortage"] == 15


def test_split_supply_zero_shortage_and_invalid_inputs():
    zero_orders = [
        RecoveryOrder(
            order_id="ORD-ZERO",
            required_quantity=25,
            shortage_quantity=0,
            deadline_hours=12,
            priority=4,
        )
    ]
    candidates = [
        CandidateAction(
            supplier_id="SUP-1",
            transport_mode="STANDARD",
            available_quantity=50,
            supplier_capacity_units=50,
            action_capacity_units=50,
            expected_arrival_hour=5.0,
            worst_case_arrival_hour=5.0,
            unit_cost=10.0,
        )
    ]

    zero_res = optimize_split_supply_allocation(zero_orders, candidates)
    assert zero_res["feasible"] is True
    assert zero_res["solver_status"] == "OPTIMAL"
    assert zero_res["units_fulfilled"] == 0
    assert zero_res["allocations"] == []

    bad_order = RecoveryOrder.model_construct(
        order_id="ORD-NEG",
        required_quantity=-5,
        shortage_quantity=None,
        deadline_hours=10.0,
        priority=3,
    )
    bad_res = optimize_split_supply_allocation([bad_order], candidates)
    assert bad_res["feasible"] is False
    assert bad_res["solver_status"] == "MODEL_INVALID"
    assert (
        bad_res["reason_code"]
        == RecoveryRejectionCode.INVALID_RECOVERY_CANDIDATE.value
    )


def test_split_supply_cpsat_infeasible_and_solver_error_status(monkeypatch):
    orders = [
        RecoveryOrder(
            order_id="ORD-1",
            required_quantity=100,
            deadline_hours=20,
            priority=5,
        )
    ]
    candidates = [
        CandidateAction(
            supplier_id="SUP-1",
            transport_mode="STANDARD",
            available_quantity=40,
            supplier_capacity_units=40,
            action_capacity_units=40,
            expected_arrival_hour=5.0,
            worst_case_arrival_hour=5.0,
            unit_cost=10.0,
        )
    ]

    infeasible_res = optimize_split_supply_allocation(
        orders,
        candidates,
        require_full_shortage_recovery=True,
    )
    assert infeasible_res["feasible"] is False
    assert infeasible_res["solver_status"] == "INFEASIBLE"
    assert (
        infeasible_res["reason_code"]
        == RecoveryRejectionCode.INSUFFICIENT_RECOVERY_QUANTITY.value
    )

    class UnknownSolver:
        def Solve(self, _model):
            return cp_model.UNKNOWN

        def StatusName(self, status):
            return "UNKNOWN" if status == cp_model.UNKNOWN else "OTHER"

    monkeypatch.setattr(
        "backend.app.recovery.optimizer._new_solver",
        lambda time_limit_seconds=2.0: UnknownSolver(),
    )
    unknown_res = optimize_split_supply_allocation(orders, candidates)
    assert unknown_res["feasible"] is False
    assert unknown_res["solver_status"] == "UNKNOWN"
    assert unknown_res["allocations"] == []



def test_long_deadlines_beyond_100_hours_preserve_differentiation():
    """Deadlines > 100h (e.g. 120h vs 180h) must not clamp to the same tie score."""
    orders = [
        RecoveryOrder(
            order_id="ORD-180H",
            required_quantity=10,
            deadline_hours=180.0,
            priority=3,
        ),
        RecoveryOrder(
            order_id="ORD-120H",
            required_quantity=10,
            deadline_hours=120.0,
            priority=3,
        ),
    ]

    result = optimize_order_allocation(orders, capacity_units=10)

    assert result["solver_status"] == "OPTIMAL"
    assert [o.order_id for o in result["selected_orders"]] == ["ORD-120H"]

    split_candidates = [
        CandidateAction(
            supplier_id="SUP-1",
            transport_mode="STANDARD",
            available_quantity=10,
            supplier_capacity_units=10,
            action_capacity_units=10,
            expected_arrival_hour=10.0,
            worst_case_arrival_hour=12.0,
            unit_cost=10.0,
        )
    ]
    split_res = optimize_split_supply_allocation(orders, split_candidates)
    assert split_res["feasible"] is True
    assert split_res["order_fulfilled_quantities"] == {
        "ORD-180H": 0,
        "ORD-120H": 10,
    }
