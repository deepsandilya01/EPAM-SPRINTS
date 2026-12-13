
"""OR-Tools optimizer for recovery order allocation."""

from __future__ import annotations

from ortools.sat.python import cp_model

from backend.app.models.recovery import RecoveryOrder


def optimize_order_allocation(
    orders: list[RecoveryOrder],
    capacity_units: int,
) -> dict:
    """Select complete orders within available supplier capacity."""

    if not orders or capacity_units <= 0:
        return {
            "selected_orders": [],
            "solver_status": "NOT_SOLVED",
            "objective_value": 0,
        }

    model = cp_model.CpModel()
    decision_vars = {}

    for index, order in enumerate(orders):
        decision_vars[index] = model.NewBoolVar(
            f"serve_order_{index}"
        )

    # The selected orders must not exceed supplier capacity.
    model.Add(
        sum(
            order.required_quantity * decision_vars[index]
            for index, order in enumerate(orders)
        )
        <= capacity_units
    )

    # Higher priority is preferred.
    # Earlier deadlines break ties.
    objective_terms = []

    for index, order in enumerate(orders):
        deadline_score = max(
            0,
            10000 - int(order.deadline_hours * 100),
        )

        score = order.priority * 100000 + deadline_score

        objective_terms.append(
            score * decision_vars[index]
        )

    model.Maximize(sum(objective_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 2.0
    solver.parameters.num_search_workers = 1

    status = solver.Solve(model)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {
            "selected_orders": [],
            "solver_status": solver.StatusName(status),
            "objective_value": 0,
        }

    selected_orders = [
        order
        for index, order in enumerate(orders)
        if solver.Value(decision_vars[index]) == 1
    ]

    return {
        "selected_orders": selected_orders,
        "solver_status": solver.StatusName(status),
        "objective_value": solver.ObjectiveValue(),
    }
