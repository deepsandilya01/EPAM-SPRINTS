"""OR-Tools CP-SAT optimizers for priority and split-supply recovery allocation."""

from collections import defaultdict
from dataclasses import dataclass

from ortools.sat.python import cp_model

from backend.app.models.recovery import RecoveryOrder, RecoveryRejectionCode


@dataclass(frozen=True)
class CandidateAction:
    """Eligible (supplier, transport_mode) recovery action for CP-SAT."""

    supplier_id: str
    transport_mode: str
    available_quantity: int
    supplier_capacity_units: int
    action_capacity_units: int
    expected_arrival_hour: float
    worst_case_arrival_hour: float
    unit_cost: float
    part_id: str = ""


def _new_solver(time_limit_seconds: float = 2.0) -> cp_model.CpSolver:
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_search_workers = 1
    return solver


def _solve_lex_stage(
    model: cp_model.CpModel,
    objective_expr: cp_model.LinearExprT,
    minimize: bool = True,
    time_limit_seconds: float = 2.0,
) -> tuple[int, cp_model.CpSolver]:
    """Solve one lexicographic stage and return (status, solver)."""
    if minimize:
        model.Minimize(objective_expr)
    else:
        model.Maximize(objective_expr)
    solver = _new_solver(time_limit_seconds=time_limit_seconds)
    status = solver.Solve(model)
    return status, solver


def optimize_order_allocation(
    orders: list[RecoveryOrder],
    capacity_units: int,
) -> dict:
    """Select complete orders within available capacity via lexicographic CP-SAT.

    Priority tiers (5 down to 1) are optimized strictly lexicographically so
    lower-priority orders never displace higher-priority orders. Ties within
    locked priority tiers maximize total fulfilled units, then prefer earlier
    deadlines deterministically.
    """
    if not orders or capacity_units == 0:
        return {
            "selected_orders": [],
            "solver_status": "NOT_SOLVED",
            "objective_value": 0,
        }

    if capacity_units < 0 or any(
        o.required_quantity <= 0 or o.deadline_hours < 0 or not (1 <= o.priority <= 5)
        for o in orders
    ):
        return {
            "selected_orders": [],
            "solver_status": "MODEL_INVALID",
            "objective_value": 0,
        }

    model = cp_model.CpModel()
    decision_vars = {
        index: model.NewBoolVar(f"serve_order_{index}")
        for index in range(len(orders))
    }

    # The selected orders must not exceed supplier capacity.
    model.Add(
        sum(
            order.required_quantity * decision_vars[index]
            for index, order in enumerate(orders)
        )
        <= capacity_units
    )

    solver: cp_model.CpSolver | None = None
    status = cp_model.UNKNOWN

    # Stage 1: strictly maximize fulfilled units for each priority tier descending.
    present_priorities = sorted(
        {order.priority for order in orders},
        reverse=True,
    )
    for priority in present_priorities:
        tier_indices = [
            idx for idx, order in enumerate(orders) if order.priority == priority
        ]
        tier_units = sum(
            orders[idx].required_quantity * decision_vars[idx]
            for idx in tier_indices
        )
        status, solver = _solve_lex_stage(model, tier_units, minimize=False)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return {
                "selected_orders": [],
                "solver_status": solver.StatusName(status),
                "objective_value": 0,
            }
        best_tier_units = sum(
            orders[idx].required_quantity * solver.Value(decision_vars[idx])
            for idx in tier_indices
        )
        model.Add(tier_units == best_tier_units)

    # Stage 2: ensure total fulfilled units across all orders is maximal.
    total_units = sum(
        order.required_quantity * decision_vars[index]
        for index, order in enumerate(orders)
    )
    status, solver = _solve_lex_stage(model, total_units, minimize=False)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {
            "selected_orders": [],
            "solver_status": solver.StatusName(status),
            "objective_value": 0,
        }
    best_total_units = sum(
        order.required_quantity * solver.Value(decision_vars[index])
        for index, order in enumerate(orders)
    )
    model.Add(total_units == best_total_units)

    # Stage 3: deterministic deadline tie-breaker (earlier deadlines first).
    deadline_penalty = sum(
        int(round(order.deadline_hours * 100)) * decision_vars[index]
        for index, order in enumerate(orders)
    )
    status, solver = _solve_lex_stage(model, deadline_penalty, minimize=True)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {
            "selected_orders": [],
            "solver_status": solver.StatusName(status),
            "objective_value": 0,
        }
    best_deadline_penalty = sum(
        int(round(order.deadline_hours * 100)) * solver.Value(decision_vars[index])
        for index, order in enumerate(orders)
    )
    model.Add(deadline_penalty == best_deadline_penalty)

    # Final deterministic index tie-breaker so identical ties are reproducible.
    index_tiebreak = sum(
        (index + 1) * decision_vars[index]
        for index in range(len(orders))
    )
    status, solver = _solve_lex_stage(model, index_tiebreak, minimize=True)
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
        "objective_value": best_total_units,
    }


def _empty_split_result(
    solver_status: str,
    feasible: bool = False,
    reason_code: str | None = None,
    units_requested: int = 0,
    orders: list[RecoveryOrder] | None = None,
    resolved_shortages: list[int] | None = None,
) -> dict:
    order_rem = (
        {
            o.order_id: max(
                0,
                resolved_shortages[i]
                if resolved_shortages is not None
                else o.effective_shortage,
            )
            for i, o in enumerate(orders)
        }
        if orders
        else {}
    )
    order_ful = {o.order_id: 0 for o in orders} if orders else {}
    return {
        "feasible": feasible,
        "solver_status": solver_status,
        "reason_code": reason_code,
        "units_requested": units_requested,
        "units_fulfilled": 0,
        "remaining_shortage": units_requested,
        "total_cost": 0.0,
        "allocations": [],
        "order_fulfilled_quantities": order_ful,
        "order_remaining_shortages": order_rem,
        "priority_shortage_recovered": {},
    }


def optimize_split_supply_allocation(
    orders: list[RecoveryOrder],
    candidates: list[CandidateAction],
    cost_weight: float = 0.5,
    speed_weight: float = 0.5,
    require_full_shortage_recovery: bool = False,
    time_limit_seconds: float = 2.0,
    order_shortages: dict[tuple[str, str], int] | None = None,
    order_effective_deadlines: dict[tuple[str, str], float] | None = None,
    default_part_id: str = "",
) -> dict:
    """Allocate order shortages across multiple supplier actions with CP-SAT.

    Lexicographic stages:
    1. Minimize unmet shortage strictly from priority 5 down to 1.
    2. Minimize total remaining shortage across all orders.
    3. Minimize weighted normalized recovery cost + arrival time, followed by
       worst-case arrival / deadline deterministic tie-breaking.
    """
    if not orders or not candidates:
        return _empty_split_result(solver_status="NOT_SOLVED", feasible=False)

    seen_order_keys: set[tuple[str, str]] = set()
    resolved_shortages: list[int] = []
    resolved_deadlines: list[float] = []
    resolved_parts: list[str] = []

    for order in orders:
        part_key = order.part_id or default_part_id
        o_key = (order.order_id, part_key)
        shortage_val = (
            order_shortages[o_key]
            if order_shortages is not None and o_key in order_shortages
            else order.effective_shortage
        )
        eff_dl = (
            order_effective_deadlines[o_key]
            if order_effective_deadlines is not None and o_key in order_effective_deadlines
            else order.deadline_hours
        )
        if (
            o_key in seen_order_keys
            or order.required_quantity <= 0
            or shortage_val < 0
            or order.deadline_hours < 0
            or not (1 <= order.priority <= 5)
        ):
            return _empty_split_result(
                solver_status="MODEL_INVALID",
                feasible=False,
                reason_code=RecoveryRejectionCode.INVALID_RECOVERY_CANDIDATE.value,
            )
        seen_order_keys.add(o_key)
        resolved_shortages.append(shortage_val)
        resolved_deadlines.append(eff_dl)
        resolved_parts.append(part_key)

    seen_candidate_keys: set[tuple[str, str, str]] = set()
    for cand in candidates:
        cand_part = cand.part_id or default_part_id
        key = (cand.supplier_id, cand.transport_mode, cand_part)
        if (
            key in seen_candidate_keys
            or cand.available_quantity < 0
            or cand.supplier_capacity_units < 0
            or cand.action_capacity_units < 0
            or cand.unit_cost < 0
            or cand.expected_arrival_hour < 0
            or cand.worst_case_arrival_hour < cand.expected_arrival_hour
        ):
            return _empty_split_result(
                solver_status="MODEL_INVALID",
                feasible=False,
                reason_code=RecoveryRejectionCode.INVALID_RECOVERY_CANDIDATE.value,
            )
        seen_candidate_keys.add(key)

    if cost_weight < 0 or speed_weight < 0:
        return _empty_split_result(
            solver_status="MODEL_INVALID",
            feasible=False,
            reason_code=RecoveryRejectionCode.INVALID_RECOVERY_CANDIDATE.value,
        )

    total_requested = sum(resolved_shortages)
    if total_requested == 0:
        return _empty_split_result(
            solver_status="OPTIMAL",
            feasible=True,
            reason_code=None,
            units_requested=0,
            orders=orders,
            resolved_shortages=resolved_shortages,
        )

    model = cp_model.CpModel()
    alloc_vars: dict[tuple[int, int], cp_model.IntVar] = {}
    rem_vars: dict[int, cp_model.IntVar] = {}

    for i, _order in enumerate(orders):
        shortage_i = resolved_shortages[i]
        eff_dl_i = resolved_deadlines[i]
        part_i = resolved_parts[i]
        rem_vars[i] = model.NewIntVar(0, shortage_i, f"rem_{i}")
        incoming = []

        for k, cand in enumerate(candidates):
            cand_part = cand.part_id or default_part_id
            part_ok = (not part_i and not cand_part) or (part_i == cand_part)
            time_ok = (
                eff_dl_i >= 0
                and cand.expected_arrival_hour <= eff_dl_i
                and cand.worst_case_arrival_hour <= eff_dl_i
            )
            ub = min(
                shortage_i,
                cand.available_quantity,
                cand.supplier_capacity_units,
                cand.action_capacity_units,
            )
            if shortage_i > 0 and part_ok and time_ok and ub > 0:
                var = model.NewIntVar(0, ub, f"alloc_{i}_{k}")
                alloc_vars[(i, k)] = var
                incoming.append(var)

        model.Add(sum(incoming) + rem_vars[i] == shortage_i)
        if require_full_shortage_recovery:
            model.Add(rem_vars[i] == 0)

    if not alloc_vars and not require_full_shortage_recovery:
        return _empty_split_result(
            solver_status="NOT_SOLVED",
            feasible=False,
            reason_code=RecoveryRejectionCode.ARRIVAL_AFTER_ORDER_DEADLINE.value,
            units_requested=total_requested,
            orders=orders,
            resolved_shortages=resolved_shortages,
        )

    # Supplier-level capacity shared across modes, parts, and orders;
    # stock shared across modes and orders per (supplier_id, part_id).
    supplier_to_cand_indices: dict[str, list[int]] = defaultdict(list)
    supplier_part_to_cand_indices: dict[tuple[str, str], list[int]] = defaultdict(list)
    for k, cand in enumerate(candidates):
        supplier_to_cand_indices[cand.supplier_id].append(k)
        supplier_part_to_cand_indices[(cand.supplier_id, cand.part_id or default_part_id)].append(k)

    for _supplier_id, cand_indices in supplier_to_cand_indices.items():
        supplier_vars = [
            alloc_vars[(i, k)]
            for k in cand_indices
            for i in range(len(orders))
            if (i, k) in alloc_vars
        ]
        if supplier_vars:
            shared_cap = min(
                candidates[k].supplier_capacity_units for k in cand_indices
            )
            model.Add(sum(supplier_vars) <= shared_cap)

    for _sp_key, cand_indices in supplier_part_to_cand_indices.items():
        sp_vars = [
            alloc_vars[(i, k)]
            for k in cand_indices
            for i in range(len(orders))
            if (i, k) in alloc_vars
        ]
        if sp_vars:
            shared_stock = min(
                candidates[k].available_quantity for k in cand_indices
            )
            model.Add(sum(sp_vars) <= shared_stock)

    # Per-action transport capacity constraint across all orders.
    for k, cand in enumerate(candidates):
        action_vars = [
            alloc_vars[(i, k)]
            for i in range(len(orders))
            if (i, k) in alloc_vars
        ]
        if action_vars:
            model.Add(sum(action_vars) <= cand.action_capacity_units)

    solver: cp_model.CpSolver | None = None
    status = cp_model.UNKNOWN

    # Stage 1: minimize unmet shortage strictly per priority tier descending.
    present_priorities = sorted(
        {
            order.priority
            for i, order in enumerate(orders)
            if resolved_shortages[i] > 0
        },
        reverse=True,
    )
    for priority in present_priorities:
        tier_indices = [
            i
            for i, order in enumerate(orders)
            if order.priority == priority and resolved_shortages[i] > 0
        ]
        tier_rem_expr = sum(rem_vars[i] for i in tier_indices)
        status, solver = _solve_lex_stage(
            model,
            tier_rem_expr,
            minimize=True,
            time_limit_seconds=time_limit_seconds,
        )
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return _empty_split_result(
                solver_status=solver.StatusName(status),
                feasible=False,
                reason_code=(
                    RecoveryRejectionCode.INSUFFICIENT_RECOVERY_QUANTITY.value
                    if status == cp_model.INFEASIBLE
                    else solver.StatusName(status)
                ),
                units_requested=total_requested,
                orders=orders,
                resolved_shortages=resolved_shortages,
            )
        best_tier_rem = sum(solver.Value(rem_vars[i]) for i in tier_indices)
        model.Add(tier_rem_expr == best_tier_rem)

    # Stage 2: minimize total remaining shortage across all orders.
    total_rem_expr = sum(rem_vars[i] for i in range(len(orders)))
    status, solver = _solve_lex_stage(
        model,
        total_rem_expr,
        minimize=True,
        time_limit_seconds=time_limit_seconds,
    )
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return _empty_split_result(
            solver_status=solver.StatusName(status),
            feasible=False,
            reason_code=RecoveryRejectionCode.INSUFFICIENT_RECOVERY_QUANTITY.value,
            units_requested=total_requested,
            orders=orders,
            resolved_shortages=resolved_shortages,
        )
    best_total_rem = sum(solver.Value(rem_vars[i]) for i in range(len(orders)))
    model.Add(total_rem_expr == best_total_rem)

    if total_requested - best_total_rem <= 0:
        return _empty_split_result(
            solver_status=solver.StatusName(status),
            feasible=False,
            reason_code=RecoveryRejectionCode.INSUFFICIENT_RECOVERY_QUANTITY.value,
            units_requested=total_requested,
            orders=orders,
            resolved_shortages=resolved_shortages,
        )

    # Stage 3a: minimize normalized recovery cost + arrival speed penalty.
    max_cost_ref = max((c.unit_cost for c in candidates), default=1.0) or 1.0
    max_arrival_ref = (
        max((c.expected_arrival_hour for c in candidates), default=1.0) or 1.0
    )
    weight_total = cost_weight + speed_weight
    cw = (cost_weight / weight_total) if weight_total > 0 else 0.5
    sw = (speed_weight / weight_total) if weight_total > 0 else 0.5

    cost_speed_coeffs = {
        k: int(
            round(
                (
                    cw * (cand.unit_cost / max_cost_ref)
                    + sw * (cand.expected_arrival_hour / max_arrival_ref)
                )
                * 1_000_000
            )
        )
        for k, cand in enumerate(candidates)
    }

    if alloc_vars:
        cs_expr = sum(
            cost_speed_coeffs[k] * var for (_, k), var in alloc_vars.items()
        )
        status, solver = _solve_lex_stage(
            model,
            cs_expr,
            minimize=True,
            time_limit_seconds=time_limit_seconds,
        )
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return _empty_split_result(
                solver_status=solver.StatusName(status),
                feasible=False,
                reason_code=solver.StatusName(status),
                units_requested=total_requested,
                orders=orders,
            )
        best_cs = sum(
            cost_speed_coeffs[k] * solver.Value(var)
            for (_, k), var in alloc_vars.items()
        )
        model.Add(cs_expr == best_cs)

        # Stage 3b: deterministic tie-breaker on worst-case arrival, candidate
        # index, and order deadline rank.
        order_dl_rank = {
            idx: rank
            for rank, idx in enumerate(
                sorted(
                    range(len(orders)),
                    key=lambda idx: (orders[idx].deadline_hours, idx),
                )
            )
        }
        tie_stride = len(orders) + 1
        cand_stride = (len(candidates) + 1) * tie_stride
        tiebreak_expr = sum(
            (
                int(round(candidates[k].worst_case_arrival_hour * 100)) * cand_stride
                + k * tie_stride
                + order_dl_rank[i]
            )
            * var
            for (i, k), var in alloc_vars.items()
        )
        status, solver = _solve_lex_stage(
            model,
            tiebreak_expr,
            minimize=True,
            time_limit_seconds=time_limit_seconds,
        )
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return _empty_split_result(
                solver_status=solver.StatusName(status),
                feasible=False,
                reason_code=solver.StatusName(status),
                units_requested=total_requested,
                orders=orders,
            )

    # Extract allocations deterministically.
    allocations = []
    order_fulfilled: dict[str, int] = defaultdict(int)
    order_remaining: dict[str, int] = {}
    priority_recovered: dict[int, int] = defaultdict(int)
    total_cost = 0.0
    total_fulfilled = 0

    for i, order in enumerate(orders):
        rem_val = solver.Value(rem_vars[i]) if solver is not None else resolved_shortages[i]
        order_remaining[order.order_id] = order_remaining.get(order.order_id, 0) + rem_val
        order_fulfilled.setdefault(order.order_id, 0)
        for k, cand in enumerate(candidates):
            var = alloc_vars.get((i, k))
            if var is None or solver is None:
                continue
            qty = solver.Value(var)
            if qty > 0:
                line_cost = round(qty * cand.unit_cost, 2)
                allocations.append(
                    {
                        "order_id": order.order_id,
                        "part_id": resolved_parts[i] or None,
                        "supplier_id": cand.supplier_id,
                        "transport_mode": cand.transport_mode,
                        "allocated_quantity": qty,
                        "unit_cost": cand.unit_cost,
                        "total_cost": line_cost,
                        "expected_arrival_hour": cand.expected_arrival_hour,
                        "worst_case_arrival_hour": cand.worst_case_arrival_hour,
                    }
                )
                order_fulfilled[order.order_id] += qty
                priority_recovered[order.priority] += qty
                total_cost += qty * cand.unit_cost
                total_fulfilled += qty

    return {
        "feasible": True,
        "solver_status": solver.StatusName(status) if solver is not None else "OPTIMAL",
        "reason_code": None,
        "units_requested": total_requested,
        "units_fulfilled": total_fulfilled,
        "remaining_shortage": total_requested - total_fulfilled,
        "total_cost": round(total_cost, 2),
        "allocations": allocations,
        "order_fulfilled_quantities": dict(order_fulfilled),
        "order_remaining_shortages": order_remaining,
        "priority_shortage_recovered": {
            p: priority_recovered[p]
            for p in sorted(priority_recovered.keys(), reverse=True)
        },
    }
