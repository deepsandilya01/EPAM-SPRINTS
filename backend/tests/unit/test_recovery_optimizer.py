
"""Tests for the OR-Tools recovery optimizer."""

from backend.app.models.recovery import RecoveryOrder
from backend.app.recovery.optimizer import optimize_order_allocation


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
