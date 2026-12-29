"""Recovery candidate generation, feasibility validation, and ranking engine."""

from collections import defaultdict

from backend.app.models.recovery import (
    AllocationDetail,
    RecoveryLever,
    RecoveryOption,
    RecoveryOrder,
    RecoveryRejectionCode,
    RecoveryRequest,
    RecoveryResult,
    RecoveryStatus,
    RejectedCandidate,
    SupplierAllocationSummary,
)
from backend.app.recovery.optimizer import (
    CandidateAction,
    optimize_split_supply_allocation,
)


def rank_recovery_options(
    options: list[RecoveryOption],
    cost_weight: float = 0.5,
    speed_weight: float = 0.5,
) -> list[RecoveryOption]:
    """Filter infeasible options and deterministically rank feasible plans.

    Ranking criteria:
    1. Highest-priority shortage recovery (priority 5 down to 1).
    2. Lowest total remaining shortage.
    3. Best normalized cost/speed score (lower is better).
    """
    feasible_options = [
        opt
        for opt in options
        if opt.feasible and opt.solver_status in ("OPTIMAL", "FEASIBLE")
    ]
    if not feasible_options:
        return []

    max_cost = max((opt.total_cost for opt in feasible_options), default=1.0) or 1.0
    max_arrival = (
        max((opt.expected_arrival_hour for opt in feasible_options), default=1.0)
        or 1.0
    )
    weight_total = cost_weight + speed_weight
    cw = (cost_weight / weight_total) if weight_total > 0 else 0.5
    sw = (speed_weight / weight_total) if weight_total > 0 else 0.5

    scored: list[RecoveryOption] = []
    for opt in feasible_options:
        score = round(
            cw * (opt.total_cost / max_cost)
            + sw * (opt.expected_arrival_hour / max_arrival),
            6,
        )
        scored.append(opt.model_copy(update={"cost_speed_score": score}))

    scored.sort(
        key=lambda opt: (
            tuple(
                -opt.priority_shortage_recovered.get(priority, 0)
                for priority in (5, 4, 3, 2, 1)
            )
            + (
                opt.remaining_shortage,
                opt.cost_speed_score if opt.cost_speed_score is not None else 0.0,
                opt.total_cost,
                opt.expected_arrival_hour,
                (
                    opt.worst_case_arrival_hour
                    if opt.worst_case_arrival_hour is not None
                    else opt.expected_arrival_hour
                ),
                1 if opt.is_split_supply else 0,
                len(opt.supplier_allocations),
                opt.option_id,
            )
        )
    )

    return [
        opt.model_copy(update={"rank": rank_idx})
        for rank_idx, opt in enumerate(scored, start=1)
    ]


class RecoveryEngine:
    """Generate, validate, optimize, and rank feasible recovery plans."""

    def _validate_orders(
        self, orders: list[RecoveryOrder]
    ) -> str | None:
        seen_ids: set[str] = set()
        for order in orders:
            if (
                not order.order_id
                or order.order_id in seen_ids
                or order.required_quantity <= 0
                or order.effective_shortage < 0
                or order.deadline_hours < 0
                or not (1 <= order.priority <= 5)
            ):
                return f"Invalid order specification for '{order.order_id}'."
            seen_ids.add(order.order_id)
        return None

    def _build_option_from_solution(
        self,
        option_id: str,
        supplier_id: str,
        transport_mode: str,
        is_split_supply: bool,
        levers: list[RecoveryLever],
        solution: dict,
        orders: list[RecoveryOrder],
        candidate_lookup: dict[tuple[str, str], CandidateAction],
        rationale_extra: list[str] | None = None,
    ) -> RecoveryOption:
        alloc_models = [
            AllocationDetail(**alloc) for alloc in solution["allocations"]
        ]

        # Summarize allocations per (supplier_id, transport_mode).
        supplier_totals: dict[tuple[str, str], dict] = defaultdict(
            lambda: {"qty": 0, "cost": 0.0}
        )
        for alloc in alloc_models:
            key = (alloc.supplier_id, alloc.transport_mode)
            supplier_totals[key]["qty"] += alloc.allocated_quantity
            supplier_totals[key]["cost"] += alloc.total_cost

        supplier_summaries: list[SupplierAllocationSummary] = []
        for (sup_id, mode), agg in sorted(supplier_totals.items()):
            cand = candidate_lookup[(sup_id, mode)]
            supplier_summaries.append(
                SupplierAllocationSummary(
                    supplier_id=sup_id,
                    transport_mode=mode,
                    allocated_quantity=agg["qty"],
                    available_quantity=cand.available_quantity,
                    capacity_units=cand.supplier_capacity_units,
                    action_capacity_units=cand.action_capacity_units,
                    expected_arrival_hour=round(cand.expected_arrival_hour, 2),
                    worst_case_arrival_hour=round(cand.worst_case_arrival_hour, 2),
                    total_cost=round(agg["cost"], 2),
                )
            )

        fulfilled_ids: list[str] = []
        partial_ids: list[str] = []
        at_risk_ids: list[str] = []
        order_fulfilled = solution["order_fulfilled_quantities"]
        order_remaining = solution["order_remaining_shortages"]

        for order in orders:
            shortage = order.effective_shortage
            if shortage == 0:
                continue
            rem = order_remaining.get(order.order_id, shortage)
            got = order_fulfilled.get(order.order_id, 0)
            if rem == 0:
                fulfilled_ids.append(order.order_id)
            else:
                at_risk_ids.append(order.order_id)
                if got > 0:
                    partial_ids.append(order.order_id)

        units_requested = solution["units_requested"]
        units_fulfilled = solution["units_fulfilled"]
        remaining_shortage = solution["remaining_shortage"]
        expected_arrival = round(
            max(
                (a.expected_arrival_hour for a in alloc_models),
                default=0.0,
            ),
            2,
        )
        worst_case_arrival = round(
            max(
                (a.worst_case_arrival_hour for a in alloc_models),
                default=expected_arrival,
            ),
            2,
        )

        option_status = (
            "FEASIBLE" if remaining_shortage == 0 and not at_risk_ids else "FEASIBLE_PARTIAL"
        )

        rationale = [
            (
                f"Allocated {units_fulfilled} of {units_requested} requested "
                f"shortage units ({remaining_shortage} remaining)."
            ),
            (
                "Allocated lexicographically by order priority tier, minimum "
                "remaining shortage, then recovery cost and arrival speed."
            ),
        ]
        if rationale_extra:
            rationale.extend(rationale_extra)
        if at_risk_ids:
            rationale.append(
                "Some orders remain unfulfilled or partially fulfilled due to "
                "stock, capacity, or deadline constraints."
            )

        return RecoveryOption(
            option_id=option_id,
            supplier_id=supplier_id,
            transport_mode=transport_mode,
            levers=levers,
            feasible=True,
            status=option_status,
            solver_status=solution["solver_status"],
            is_split_supply=is_split_supply,
            expected_arrival_hour=expected_arrival,
            worst_case_arrival_hour=worst_case_arrival,
            units_requested=units_requested,
            units_fulfilled=units_fulfilled,
            remaining_shortage=remaining_shortage,
            total_cost=solution["total_cost"],
            priority_shortage_recovered=solution["priority_shortage_recovered"],
            fulfilled_order_ids=fulfilled_ids,
            partially_fulfilled_order_ids=partial_ids,
            at_risk_order_ids=at_risk_ids,
            order_fulfilled_quantities=order_fulfilled,
            order_remaining_shortages=order_remaining,
            supplier_allocations=supplier_summaries,
            allocations=alloc_models,
            reason_codes=(["CAPACITY_LIMITED"] if at_risk_ids else []),
            rationale=rationale,
        )

    def generate_options(
        self,
        request: RecoveryRequest,
    ) -> RecoveryResult:
        """Validate candidates, solve single and split-supply plans, and rank."""
        if not request.affected_orders or not request.supplier_options:
            return RecoveryResult(
                disruption_id=request.disruption_id,
                part_id=request.part_id,
                status=RecoveryStatus.INSUFFICIENT_DATA,
                message=(
                    "Affected orders and supplier options are required. "
                    "No recommendation was generated."
                ),
            )

        order_error = self._validate_orders(request.affected_orders)
        if order_error is not None:
            return RecoveryResult(
                disruption_id=request.disruption_id,
                part_id=request.part_id,
                status=RecoveryStatus.NO_FEASIBLE_SOLUTION,
                options=[],
                rejected_candidates=[
                    RejectedCandidate(
                        supplier_id="REQUEST_ORDERS",
                        transport_mode="N/A",
                        reason_codes=[
                            RecoveryRejectionCode.INVALID_RECOVERY_CANDIDATE.value
                        ],
                        message=order_error,
                    )
                ],
                message=order_error,
            )

        orders_with_shortage = [
            order
            for order in request.affected_orders
            if order.effective_shortage > 0
        ]
        total_requested = sum(
            order.effective_shortage for order in orders_with_shortage
        )
        if total_requested == 0:
            return RecoveryResult(
                disruption_id=request.disruption_id,
                part_id=request.part_id,
                status=RecoveryStatus.SUCCESS,
                options=[],
                rejected_candidates=[],
                message="Total order shortage is zero; no recovery allocation required.",
            )

        rejected: list[RejectedCandidate] = []
        eligible_candidates: list[CandidateAction] = []
        seen_candidate_keys: set[tuple[str, str]] = set()

        for supplier in request.supplier_options:
            # Do not use the disrupted supplier as an alternate source.
            if (
                request.current_supplier_id
                and supplier.supplier_id == request.current_supplier_id
            ):
                continue

            if not supplier.is_available:
                rejected.append(
                    RejectedCandidate(
                        supplier_id=supplier.supplier_id,
                        transport_mode="STANDARD",
                        reason_codes=[
                            RecoveryRejectionCode.INVALID_RECOVERY_CANDIDATE.value
                        ],
                        message="Supplier is unavailable for recovery.",
                    )
                )
                continue

            transport_specs: list[dict] = [
                {
                    "mode": "STANDARD",
                    "lead_time": supplier.lead_time_hours,
                    "worst_delay": supplier.worst_case_delay_hours,
                    "unit_cost": supplier.unit_cost,
                    "action_capacity": (
                        supplier.action_capacity_units
                        if supplier.action_capacity_units is not None
                        else supplier.capacity_units
                    ),
                }
            ]

            if supplier.express_available:
                if (
                    supplier.express_lead_time_hours is None
                    or supplier.express_unit_cost is None
                ):
                    rejected.append(
                        RejectedCandidate(
                            supplier_id=supplier.supplier_id,
                            transport_mode="EXPRESS",
                            reason_codes=[
                                RecoveryRejectionCode.INVALID_RECOVERY_CANDIDATE.value
                            ],
                            message=(
                                "Express mode is marked available but lacks "
                                "lead time or unit cost."
                            ),
                        )
                    )
                else:
                    transport_specs.append(
                        {
                            "mode": "EXPRESS",
                            "lead_time": supplier.express_lead_time_hours,
                            "worst_delay": (
                                supplier.express_worst_case_delay_hours
                                if supplier.express_worst_case_delay_hours is not None
                                else supplier.worst_case_delay_hours
                            ),
                            "unit_cost": supplier.express_unit_cost,
                            "action_capacity": (
                                supplier.express_action_capacity_units
                                if supplier.express_action_capacity_units is not None
                                else supplier.capacity_units
                            ),
                        }
                    )

            for spec in transport_specs:
                mode = spec["mode"]
                cand_key = (supplier.supplier_id, mode)
                if cand_key in seen_candidate_keys:
                    rejected.append(
                        RejectedCandidate(
                            supplier_id=supplier.supplier_id,
                            transport_mode=mode,
                            reason_codes=[
                                RecoveryRejectionCode.INVALID_RECOVERY_CANDIDATE.value
                            ],
                            message="Duplicate supplier transport candidate.",
                        )
                    )
                    continue
                seen_candidate_keys.add(cand_key)

                if (
                    supplier.available_quantity < 0
                    or supplier.capacity_units < 0
                    or spec["action_capacity"] < 0
                    or spec["lead_time"] < 0
                    or spec["worst_delay"] < 0
                    or spec["unit_cost"] < 0
                ):
                    rejected.append(
                        RejectedCandidate(
                            supplier_id=supplier.supplier_id,
                            transport_mode=mode,
                            reason_codes=[
                                RecoveryRejectionCode.INVALID_RECOVERY_CANDIDATE.value
                            ],
                            message="Candidate contains negative quantity, cost, or time.",
                        )
                    )
                    continue

                expected_arrival = request.current_hour + spec["lead_time"]
                worst_case_arrival = expected_arrival + spec["worst_delay"]
                reason_codes: list[str] = []

                if supplier.available_quantity <= 0:
                    reason_codes.append(
                        RecoveryRejectionCode.INSUFFICIENT_SUPPLIER_STOCK.value
                    )

                if supplier.capacity_units <= 0 or spec["action_capacity"] <= 0:
                    reason_codes.append(
                        RecoveryRejectionCode.SUPPLIER_CAPACITY_EXCEEDED.value
                    )

                if request.stockout_hour is not None:
                    if expected_arrival > request.stockout_hour:
                        reason_codes.append(
                            RecoveryRejectionCode.ARRIVAL_AFTER_STOCKOUT.value
                        )
                    elif worst_case_arrival > request.stockout_hour:
                        reason_codes.append(
                            RecoveryRejectionCode.WORST_CASE_DELAY_INFEASIBLE.value
                        )

                orders_meeting_expected = [
                    o
                    for o in orders_with_shortage
                    if expected_arrival <= o.deadline_hours
                ]
                orders_meeting_worst_case = [
                    o
                    for o in orders_with_shortage
                    if worst_case_arrival <= o.deadline_hours
                ]

                if not orders_meeting_expected:
                    reason_codes.append(
                        RecoveryRejectionCode.ARRIVAL_AFTER_ORDER_DEADLINE.value
                    )
                elif not orders_meeting_worst_case:
                    reason_codes.append(
                        RecoveryRejectionCode.WORST_CASE_DELAY_INFEASIBLE.value
                    )

                if reason_codes:
                    rejected.append(
                        RejectedCandidate(
                            supplier_id=supplier.supplier_id,
                            transport_mode=mode,
                            reason_codes=reason_codes,
                            message="Candidate failed feasibility validation.",
                        )
                    )
                    continue

                eligible_candidates.append(
                    CandidateAction(
                        supplier_id=supplier.supplier_id,
                        transport_mode=mode,
                        available_quantity=supplier.available_quantity,
                        supplier_capacity_units=supplier.capacity_units,
                        action_capacity_units=spec["action_capacity"],
                        expected_arrival_hour=expected_arrival,
                        worst_case_arrival_hour=worst_case_arrival,
                        unit_cost=spec["unit_cost"],
                    )
                )

        candidate_lookup = {
            (cand.supplier_id, cand.transport_mode): cand
            for cand in eligible_candidates
        }

        raw_options: list[RecoveryOption] = []

        # 1. Solve single-candidate options for transparent per-supplier visibility.
        for cand in eligible_candidates:
            sol = optimize_split_supply_allocation(
                orders=orders_with_shortage,
                candidates=[cand],
                cost_weight=request.cost_weight,
                speed_weight=request.speed_weight,
                require_full_shortage_recovery=request.require_full_shortage_recovery,
            )
            if not sol["feasible"] or sol["solver_status"] not in (
                "OPTIMAL",
                "FEASIBLE",
            ):
                reason = (
                    sol["reason_code"]
                    or RecoveryRejectionCode.INSUFFICIENT_RECOVERY_QUANTITY.value
                )
                rejected.append(
                    RejectedCandidate(
                        supplier_id=cand.supplier_id,
                        transport_mode=cand.transport_mode,
                        reason_codes=[reason],
                        message=(
                            f"Optimization status {sol['solver_status']}: "
                            "candidate could not produce a feasible allocation."
                        ),
                    )
                )
                continue

            levers = [
                RecoveryLever.ALTERNATE_SOURCING,
                RecoveryLever.ORDER_PRIORITIZATION,
            ]
            if cand.transport_mode == "EXPRESS":
                levers.append(RecoveryLever.EXPRESS_FREIGHT)

            raw_options.append(
                self._build_option_from_solution(
                    option_id=f"{cand.supplier_id}-{cand.transport_mode}",
                    supplier_id=cand.supplier_id,
                    transport_mode=cand.transport_mode,
                    is_split_supply=False,
                    levers=levers,
                    solution=sol,
                    orders=orders_with_shortage,
                    candidate_lookup=candidate_lookup,
                    rationale_extra=[
                        f"{cand.supplier_id} ({cand.transport_mode}) arrival at "
                        f"{round(cand.expected_arrival_hour, 2)}h "
                        f"(worst-case {round(cand.worst_case_arrival_hour, 2)}h)."
                    ],
                )
            )

        # 2. Solve joint split-supply optimization across all eligible actions.
        if len(eligible_candidates) >= 2:
            split_sol = optimize_split_supply_allocation(
                orders=orders_with_shortage,
                candidates=eligible_candidates,
                cost_weight=request.cost_weight,
                speed_weight=request.speed_weight,
                require_full_shortage_recovery=request.require_full_shortage_recovery,
            )
            if split_sol["feasible"] and split_sol["solver_status"] in (
                "OPTIMAL",
                "FEASIBLE",
            ):
                used_keys = {
                    (a["supplier_id"], a["transport_mode"])
                    for a in split_sol["allocations"]
                    if a["allocated_quantity"] > 0
                }
                if len(used_keys) >= 2:
                    used_suppliers = sorted({s for s, _ in used_keys})
                    used_modes = sorted({m for _, m in used_keys})
                    levers = [
                        RecoveryLever.ALTERNATE_SOURCING,
                        RecoveryLever.ORDER_PRIORITIZATION,
                        RecoveryLever.SPLIT_SUPPLY,
                    ]
                    if "EXPRESS" in used_modes:
                        levers.append(RecoveryLever.EXPRESS_FREIGHT)

                    raw_options.append(
                        self._build_option_from_solution(
                            option_id="SPLIT_SUPPLY-" + "+".join(used_suppliers),
                            supplier_id="SPLIT_SUPPLY",
                            transport_mode=(
                                "MULTI_MODE"
                                if len(used_modes) > 1
                                else used_modes[0]
                            ),
                            is_split_supply=True,
                            levers=levers,
                            solution=split_sol,
                            orders=orders_with_shortage,
                            candidate_lookup=candidate_lookup,
                            rationale_extra=[
                                f"Split supply across {len(used_keys)} supplier "
                                f"action(s): {', '.join(f'{s}({m})' for s, m in sorted(used_keys))}."
                            ],
                        )
                    )
            elif not raw_options:
                reason = (
                    split_sol["reason_code"]
                    or RecoveryRejectionCode.INSUFFICIENT_RECOVERY_QUANTITY.value
                )
                rejected.append(
                    RejectedCandidate(
                        supplier_id="SPLIT_SUPPLY",
                        transport_mode="MULTI_MODE",
                        reason_codes=[reason],
                        message=(
                            f"Joint split-supply status {split_sol['solver_status']}: "
                            "no feasible recovery allocation found."
                        ),
                    )
                )

        ranked_options = rank_recovery_options(
            raw_options,
            cost_weight=request.cost_weight,
            speed_weight=request.speed_weight,
        )

        if ranked_options:
            return RecoveryResult(
                disruption_id=request.disruption_id,
                part_id=request.part_id,
                status=RecoveryStatus.SUCCESS,
                options=ranked_options,
                rejected_candidates=rejected,
                message=(
                    f"Generated and ranked {len(ranked_options)} feasible "
                    "recovery option(s)."
                ),
            )

        final_status = (
            RecoveryStatus.NO_FEASIBLE_SOLUTION
            if rejected
            else RecoveryStatus.INSUFFICIENT_DATA
        )
        return RecoveryResult(
            disruption_id=request.disruption_id,
            part_id=request.part_id,
            status=final_status,
            options=[],
            rejected_candidates=rejected,
            message=(
                "No feasible recovery option was found. "
                "Review supplier, capacity, stock, delay, and deadline data."
            ),
        )
