"""Recovery candidate generation, feasibility validation, and ranking engine."""

import math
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

_PRODUCTION_STATUS_REJECTION = {
    "NOT_CONFIGURED": RecoveryRejectionCode.PRODUCTION_NOT_CONFIGURED.value,
    "INACTIVE": RecoveryRejectionCode.PRODUCTION_INACTIVE.value,
    "INCOMPATIBLE": RecoveryRejectionCode.PRODUCTION_INCOMPATIBLE.value,
    "INSUFFICIENT_CAPACITY": RecoveryRejectionCode.PRODUCTION_INSUFFICIENT_CAPACITY.value,
    "INSUFFICIENT_DATA": RecoveryRejectionCode.PRODUCTION_INSUFFICIENT_DATA.value,
}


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


def _apportion_integer_total(
    orders: list[RecoveryOrder],
    weights: list[int],
    target_total: int,
) -> list[int]:
    """Deterministically scale/apportion an integer total across orders."""
    if target_total <= 0 or not orders:
        return [0 for _ in orders]
    total_weight = sum(weights)
    if total_weight <= 0:
        weights = [1 for _ in orders]
        total_weight = len(orders)

    exact_shares = [(w * target_total) / total_weight for w in weights]
    allocated = [int(math.floor(share)) for share in exact_shares]
    remainder = target_total - sum(allocated)

    ranked_indices = sorted(
        range(len(orders)),
        key=lambda idx: (
            -(exact_shares[idx] - allocated[idx]),
            -orders[idx].priority,
            orders[idx].deadline_hours,
            orders[idx].order_id,
            idx,
        ),
    )
    for idx in ranked_indices[:remainder]:
        allocated[idx] += 1
    return allocated


class RecoveryEngine:
    """Generate, validate, optimize, and rank feasible recovery plans."""

    def _validate_orders(
        self, orders: list[RecoveryOrder], default_part_id: str
    ) -> str | None:
        seen_keys: set[tuple[str, str]] = set()
        for order in orders:
            key = (order.order_id, order.part_id or default_part_id)
            if (
                not order.order_id
                or key in seen_keys
                or order.required_quantity <= 0
                or order.effective_shortage < 0
                or order.deadline_hours < 0
                or not (1 <= order.priority <= 5)
            ):
                return f"Invalid order specification for '{order.order_id}'."
            seen_keys.add(key)
        return None

    def _resolve_order_shortages(
        self,
        request: RecoveryRequest,
        warnings: list[str],
    ) -> tuple[dict[tuple[str, str], int], str | None]:
        """Reconcile Core Engine BOM-scaled net shortages without double subtraction."""
        shortages: dict[tuple[str, str], int] = {}
        orders_by_part: dict[str, list[RecoveryOrder]] = defaultdict(list)

        for order in request.affected_orders:
            part_key = order.part_id or request.part_id
            shortages[(order.order_id, part_key)] = order.effective_shortage
            orders_by_part[part_key].append(order)

        ss = request.shortage_summary
        if ss is not None:
            ss_status = str(ss.get("status") or "").strip().upper()
            if ss_status in {"MISSING_INVENTORY", "INVALID_DATA"} or (
                "net_shortage" in ss and ss["net_shortage"] is None
            ):
                w = f"INVENTORY_MISSING:{request.part_id}"
                if w not in warnings:
                    warnings.append(w)
                return (
                    shortages,
                    "Core Recovery Engine reported missing inventory or invalid shortage data.",
                )

            raw_net = ss.get("net_shortage")
            if raw_net is not None:
                net_val = float(raw_net)
                if not math.isfinite(net_val) or net_val < 0:
                    return shortages, f"Invalid net_shortage {raw_net!r} in shortage_summary."
                engine_net = int(math.ceil(net_val))
                primary_orders = orders_by_part.get(request.part_id, [])
                if primary_orders:
                    current_sum = sum(
                        shortages[(o.order_id, request.part_id)] for o in primary_orders
                    )
                    has_explicit_order_shortage = any(
                        o.shortage_quantity is not None for o in primary_orders
                    )
                    if engine_net == 0:
                        for o in primary_orders:
                            shortages[(o.order_id, request.part_id)] = 0
                    elif current_sum != engine_net and not has_explicit_order_shortage:
                        # Reconcile un-netted or finished-unit order quantities to Core Engine net_shortage.
                        weights = [
                            shortages[(o.order_id, request.part_id)]
                            for o in primary_orders
                        ]
                        apportioned = _apportion_integer_total(
                            primary_orders, weights, engine_net
                        )
                        for o, val in zip(primary_orders, apportioned):
                            shortages[(o.order_id, request.part_id)] = val

        # Check secondary/multi-part shortage & missing inventory signals from material_impacts.
        for impact in request.material_impacts or []:
            mat_id = str(
                impact.get("part_id") or impact.get("material_id") or ""
            ).strip()
            if not mat_id:
                continue
            mat_status = str(impact.get("status") or "").strip().upper()
            if mat_id in orders_by_part and mat_status in {
                "MISSING_INVENTORY",
                "MISSING_CONSUMPTION",
                "INVALID_DATA",
            }:
                w = f"SIMULATION:{mat_id}:{mat_status}"
                if w not in warnings:
                    warnings.append(w)
                return (
                    shortages,
                    f"Core Engine reported missing or invalid data for part '{mat_id}' ({mat_status}).",
                )
            if (
                mat_id != request.part_id
                and mat_id in orders_by_part
                and impact.get("net_shortage") is not None
            ):
                mat_net = int(math.ceil(max(0.0, float(impact["net_shortage"]))))
                mat_orders = orders_by_part[mat_id]
                cur_mat_sum = sum(shortages[(o.order_id, mat_id)] for o in mat_orders)
                if cur_mat_sum != mat_net and not any(
                    o.shortage_quantity is not None for o in mat_orders
                ):
                    apportioned = _apportion_integer_total(
                        mat_orders,
                        [shortages[(o.order_id, mat_id)] for o in mat_orders],
                        mat_net,
                    )
                    for o, val in zip(mat_orders, apportioned):
                        shortages[(o.order_id, mat_id)] = val

        return shortages, None

    def _extract_intervention_constraints(
        self,
        request: RecoveryRequest,
        orders: list[RecoveryOrder],
        warnings: list[str],
    ) -> tuple[dict[str, dict], dict[tuple[str, str], dict]]:
        """Build per-material and per-order intervention window limits."""
        mat_constraints: dict[str, dict] = {}
        for mw in request.material_intervention_windows or []:
            mat_id = str(
                mw.get("material_id") or mw.get("part_id") or request.part_id
            ).strip()
            if not mat_id:
                continue
            f_status = str(mw.get("feasibility_status") or "").strip().upper()
            if f_status in {
                "MISSING_RECOVERY_LEAD_TIME",
                "INSUFFICIENT_PRODUCTION_DATA",
                "INSUFFICIENT_DATA",
            }:
                w = f"INTERVENTION:{mat_id}:{f_status}"
                if w not in warnings:
                    warnings.append(w)

            explicit_max_lead = mw.get("max_recovery_lead_time_hours")
            if explicit_max_lead is None:
                explicit_max_lead = mw.get("intervention_window_hours")
            mat_constraints[mat_id] = {
                "stockout_hour": mw.get("stockout_hour"),
                "feasibility_status": f_status,
                "explicit_max_lead": (
                    float(explicit_max_lead) if explicit_max_lead is not None else None
                ),
                "ref_alt_lead": (
                    float(mw["alternate_supplier_lead_time_hours"])
                    if mw.get("alternate_supplier_lead_time_hours") is not None
                    else None
                ),
            }

        summary = request.intervention_summary or {}
        breached_set = set(summary.get("already_breached_orders") or [])

        ow_by_order: dict[str, dict] = {}
        for ow in request.order_intervention_windows or []:
            oid = str(ow.get("order_id") or "").strip()
            if oid:
                ow_by_order[oid] = ow

        order_constraints: dict[tuple[str, str], dict] = {}
        for order in orders:
            part_key = order.part_id or request.part_id
            ow = ow_by_order.get(order.order_id, {})
            f_status = str(ow.get("feasibility_status") or "").strip().upper()
            eff_dl = order.deadline_hours
            window_tightened = False
            breached = order.order_id in breached_set or f_status == "ALREADY_BREACHED"

            dl_from_win = ow.get("delivery_deadline_hour")
            if dl_from_win is not None:
                eff_dl = min(eff_dl, float(dl_from_win))

            prod_dur = ow.get("production_duration_hours")
            if prod_dur is not None:
                prod_cap_dl = (
                    float(dl_from_win) if dl_from_win is not None else order.deadline_hours
                ) - float(prod_dur)
                if prod_cap_dl < eff_dl:
                    eff_dl = prod_cap_dl
                    window_tightened = True

            explicit_win = ow.get("intervention_window_hours")
            if explicit_win is None:
                explicit_win = ow.get("max_recovery_lead_time_hours")
            if explicit_win is not None:
                max_arr = request.current_hour + float(explicit_win)
                if max_arr < eff_dl:
                    eff_dl = max_arr
                    window_tightened = True

            if breached:
                eff_dl = -1.0
                window_tightened = True

            ref_leads = [
                float(mt["alternate_supplier_lead_time_hours"])
                for mt in (ow.get("material_timelines") or [])
                if mt.get("alternate_supplier_lead_time_hours") is not None
            ]
            min_ref_lead = min(ref_leads) if ref_leads else None
            infeasible_rem = (
                f_status == "INFEASIBLE"
                and ow.get("remaining_intervention_window_hours") is not None
                and float(ow["remaining_intervention_window_hours"]) < 0.0
            )

            order_constraints[(order.order_id, part_key)] = {
                "effective_deadline": eff_dl,
                "window_tightened": window_tightened,
                "breached": breached,
                "infeasible_rem": infeasible_rem,
                "min_ref_lead": min_ref_lead,
                "raw_deadline": order.deadline_hours,
            }

        return mat_constraints, order_constraints

    def _build_option_from_solution(
        self,
        option_id: str,
        supplier_id: str,
        transport_mode: str,
        is_split_supply: bool,
        levers: list[RecoveryLever],
        solution: dict,
        orders: list[RecoveryOrder],
        order_shortages: dict[tuple[str, str], int],
        default_part_id: str,
        candidate_lookup: dict[tuple[str, str, str], CandidateAction],
        rationale_extra: list[str] | None = None,
    ) -> RecoveryOption:
        alloc_models = [
            AllocationDetail(**alloc) for alloc in solution["allocations"]
        ]

        # Summarize allocations per (supplier_id, transport_mode, part_id).
        supplier_totals: dict[tuple[str, str, str], dict] = defaultdict(
            lambda: {"qty": 0, "cost": 0.0}
        )
        for alloc in alloc_models:
            alloc_part = alloc.part_id or default_part_id
            key = (alloc.supplier_id, alloc.transport_mode, alloc_part)
            supplier_totals[key]["qty"] += alloc.allocated_quantity
            supplier_totals[key]["cost"] += alloc.total_cost

        supplier_summaries: list[SupplierAllocationSummary] = []
        for (sup_id, mode, part_key), agg in sorted(supplier_totals.items()):
            cand = candidate_lookup[(sup_id, mode, part_key)]
            supplier_summaries.append(
                SupplierAllocationSummary(
                    supplier_id=sup_id,
                    part_id=part_key or None,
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
            part_key = order.part_id or default_part_id
            shortage = order_shortages.get((order.order_id, part_key), 0)
            if shortage == 0:
                continue
            rem = order_remaining.get(order.order_id, shortage)
            got = order_fulfilled.get(order.order_id, 0)
            if rem == 0:
                if order.order_id not in fulfilled_ids:
                    fulfilled_ids.append(order.order_id)
            else:
                if order.order_id not in at_risk_ids:
                    at_risk_ids.append(order.order_id)
                if got > 0 and order.order_id not in partial_ids:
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
            "FEASIBLE"
            if remaining_shortage == 0 and not at_risk_ids
            else "FEASIBLE_PARTIAL"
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
                "stock, capacity, deadline, or intervention-window constraints."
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

    def _result_with_context(
        self,
        request: RecoveryRequest,
        *,
        status: RecoveryStatus,
        options: list[RecoveryOption],
        rejected_candidates: list[RejectedCandidate],
        warnings: list[str],
        net_shortage_requested: int | None,
        message: str,
    ) -> RecoveryResult:
        return RecoveryResult(
            disruption_id=request.disruption_id,
            part_id=request.part_id,
            status=status,
            net_shortage_requested=net_shortage_requested,
            options=options,
            rejected_candidates=rejected_candidates,
            shortage_summary=request.shortage_summary,
            production_unit_feasibility=request.production_unit_feasibility,
            intervention_summary=request.intervention_summary,
            missing_data_warnings=list(dict.fromkeys(warnings)),
            message=message,
        )

    def generate_options(
        self,
        request: RecoveryRequest,
    ) -> RecoveryResult:
        """Validate Core Engine context + candidates, solve split-supply CP-SAT, and rank."""
        warnings: list[str] = list(dict.fromkeys(request.missing_data_warnings))

        if not request.affected_orders or not request.supplier_options:
            return self._result_with_context(
                request,
                status=RecoveryStatus.INSUFFICIENT_DATA,
                options=[],
                rejected_candidates=[],
                warnings=warnings,
                net_shortage_requested=0,
                message=(
                    "Affected orders and supplier options are required. "
                    "No recommendation was generated."
                ),
            )

        order_error = self._validate_orders(request.affected_orders, request.part_id)
        if order_error is not None:
            return self._result_with_context(
                request,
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
                warnings=warnings,
                net_shortage_requested=None,
                message=order_error,
            )

        order_shortages, shortage_error = self._resolve_order_shortages(
            request, warnings
        )
        if shortage_error is not None:
            return self._result_with_context(
                request,
                status=RecoveryStatus.NO_FEASIBLE_SOLUTION,
                options=[],
                rejected_candidates=[
                    RejectedCandidate(
                        supplier_id="CORE_ENGINE_SHORTAGE",
                        transport_mode="N/A",
                        reason_codes=[
                            RecoveryRejectionCode.MISSING_REQUIRED_DATA.value
                        ],
                        message=shortage_error,
                    )
                ],
                warnings=warnings,
                net_shortage_requested=None,
                message=shortage_error,
            )

        orders_with_shortage = [
            order
            for order in request.affected_orders
            if order_shortages.get(
                (order.order_id, order.part_id or request.part_id), 0
            )
            > 0
        ]
        total_requested = sum(
            order_shortages[(o.order_id, o.part_id or request.part_id)]
            for o in orders_with_shortage
        )
        if total_requested == 0:
            return self._result_with_context(
                request,
                status=RecoveryStatus.SUCCESS,
                options=[],
                rejected_candidates=[],
                warnings=warnings,
                net_shortage_requested=0,
                message="Total order shortage is zero; no recovery allocation required.",
            )

        # Gate on Core Engine production unit feasibility when explicitly supplied.
        pu_feas = request.production_unit_feasibility
        if pu_feas is not None:
            pu_status = str(pu_feas.get("status") or "").strip().upper()
            blocked_code = _PRODUCTION_STATUS_REJECTION.get(pu_status)
            if blocked_code is None and pu_feas.get("feasible") is False:
                blocked_code = RecoveryRejectionCode.PRODUCTION_INSUFFICIENT_CAPACITY.value
            if blocked_code is not None:
                warn_entry = f"PRODUCTION_UNIT:{pu_status or 'BLOCKED'}"
                if warn_entry not in warnings:
                    warnings.append(warn_entry)
                pu_rejected = [
                    RejectedCandidate(
                        supplier_id=sup.supplier_id,
                        transport_mode="STANDARD",
                        reason_codes=[blocked_code],
                        message=(
                            f"Production unit feasibility status is '{pu_status}'; "
                            "recovery plan cannot be executed."
                        ),
                    )
                    for sup in request.supplier_options
                    if not (
                        (
                            request.current_supplier_id
                            and sup.supplier_id == request.current_supplier_id
                        )
                        or sup.is_disrupted
                    )
                ]
                if not pu_rejected:
                    pu_rejected.append(
                        RejectedCandidate(
                            supplier_id="PRODUCTION_UNIT",
                            transport_mode="N/A",
                            reason_codes=[blocked_code],
                            message=(
                                f"Production unit feasibility status is '{pu_status}'."
                            ),
                        )
                    )
                return self._result_with_context(
                    request,
                    status=RecoveryStatus.NO_FEASIBLE_SOLUTION,
                    options=[],
                    rejected_candidates=pu_rejected,
                    warnings=warnings,
                    net_shortage_requested=total_requested,
                    message=(
                        f"Production feasibility check blocked recovery ({pu_status})."
                    ),
                )

        mat_constraints, order_constraints = self._extract_intervention_constraints(
            request, orders_with_shortage, warnings
        )
        order_effective_deadlines = {
            key: cfg["effective_deadline"]
            for key, cfg in order_constraints.items()
        }

        rejected: list[RejectedCandidate] = []
        eligible_candidates: list[CandidateAction] = []
        seen_candidate_keys: set[tuple[str, str, str]] = set()

        for supplier in request.supplier_options:
            cand_part = supplier.part_id or request.part_id

            # Do not use the disrupted supplier as an alternate source.
            if (
                request.current_supplier_id
                and supplier.supplier_id == request.current_supplier_id
            ):
                continue

            if supplier.is_disrupted:
                rejected.append(
                    RejectedCandidate(
                        supplier_id=supplier.supplier_id,
                        transport_mode="STANDARD",
                        reason_codes=[
                            RecoveryRejectionCode.DISRUPTED_SUPPLIER_EXCLUDED.value
                        ],
                        message="Disrupted supplier is excluded from alternate sourcing.",
                    )
                )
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

            if (
                supplier.available_quantity is None
                or supplier.capacity_units is None
                or supplier.lead_time_hours is None
                or supplier.unit_cost is None
            ):
                warn_entry = f"SUPPLIER_MISSING_DATA:{supplier.supplier_id}"
                if warn_entry not in warnings:
                    warnings.append(warn_entry)
                rejected.append(
                    RejectedCandidate(
                        supplier_id=supplier.supplier_id,
                        transport_mode="STANDARD",
                        reason_codes=[
                            RecoveryRejectionCode.MISSING_REQUIRED_DATA.value
                        ],
                        message=(
                            "Missing supplier stock, capacity, lead time, or cost; "
                            "feasibility cannot be fabricated."
                        ),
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

            mat_win = mat_constraints.get(cand_part, {})
            part_orders = [
                o
                for o in orders_with_shortage
                if (o.part_id or request.part_id) == cand_part
            ]
            if not part_orders:
                continue

            for spec in transport_specs:
                mode = spec["mode"]
                cand_key = (supplier.supplier_id, mode, cand_part)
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

                effective_stockout = (
                    request.stockout_hour
                    if request.stockout_hour is not None
                    else mat_win.get("stockout_hour")
                )
                if effective_stockout is not None:
                    if expected_arrival > effective_stockout:
                        reason_codes.append(
                            RecoveryRejectionCode.ARRIVAL_AFTER_STOCKOUT.value
                        )
                    elif worst_case_arrival > effective_stockout:
                        reason_codes.append(
                            RecoveryRejectionCode.WORST_CASE_DELAY_INFEASIBLE.value
                        )

                # Material intervention window checks.
                mat_status = mat_win.get("feasibility_status") or ""
                if mat_status in {"INSUFFICIENT_DATA", "MISSING_RECOVERY_LEAD_TIME"} and (
                    mat_win.get("explicit_max_lead") is not None
                ):
                    reason_codes.append(
                        RecoveryRejectionCode.MISSING_REQUIRED_DATA.value
                    )
                if mat_status == "ALREADY_BREACHED":
                    reason_codes.append(
                        RecoveryRejectionCode.MATERIAL_INTERVENTION_WINDOW_EXCEEDED.value
                    )
                elif (
                    mat_status == "INFEASIBLE"
                    and (
                        mat_win.get("ref_alt_lead") is None
                        or spec["lead_time"] >= mat_win["ref_alt_lead"]
                    )
                ):
                    reason_codes.append(
                        RecoveryRejectionCode.MATERIAL_INTERVENTION_WINDOW_EXCEEDED.value
                    )
                elif mat_win.get("explicit_max_lead") is not None:
                    if (
                        spec["lead_time"] + spec["worst_delay"]
                        > mat_win["explicit_max_lead"]
                    ):
                        reason_codes.append(
                            RecoveryRejectionCode.MATERIAL_INTERVENTION_WINDOW_EXCEEDED.value
                        )

                # Order deadline and order intervention window checks.
                raw_dl_ok = any(
                    expected_arrival <= o.deadline_hours for o in part_orders
                )
                win_ok = False
                wc_ok = False
                for o in part_orders:
                    ocfg = order_constraints[(o.order_id, cand_part)]
                    infeasible_ref = (
                        ocfg["infeasible_rem"]
                        and (
                            ocfg["min_ref_lead"] is None
                            or spec["lead_time"] >= ocfg["min_ref_lead"]
                        )
                    )
                    if (
                        not ocfg["breached"]
                        and not infeasible_ref
                        and expected_arrival <= ocfg["effective_deadline"]
                    ):
                        win_ok = True
                        if worst_case_arrival <= ocfg["effective_deadline"]:
                            wc_ok = True

                if not raw_dl_ok:
                    reason_codes.append(
                        RecoveryRejectionCode.ARRIVAL_AFTER_ORDER_DEADLINE.value
                    )
                elif not win_ok:
                    reason_codes.append(
                        RecoveryRejectionCode.ORDER_INTERVENTION_WINDOW_EXCEEDED.value
                    )
                elif not wc_ok:
                    reason_codes.append(
                        RecoveryRejectionCode.WORST_CASE_DELAY_INFEASIBLE.value
                    )

                if reason_codes:
                    rejected.append(
                        RejectedCandidate(
                            supplier_id=supplier.supplier_id,
                            transport_mode=mode,
                            reason_codes=list(dict.fromkeys(reason_codes)),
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
                        part_id=cand_part,
                    )
                )

        candidate_lookup = {
            (cand.supplier_id, cand.transport_mode, cand.part_id or request.part_id): cand
            for cand in eligible_candidates
        }

        # Tighten deadlines for any order marked breached or infeasible without prod duration.
        solver_deadlines: dict[tuple[str, str], float] = dict(order_effective_deadlines)
        for o in orders_with_shortage:
            ok_key = (o.order_id, o.part_id or request.part_id)
            ocfg = order_constraints[ok_key]
            if ocfg["breached"] or (
                ocfg["infeasible_rem"] and ocfg["min_ref_lead"] is None
            ):
                solver_deadlines[ok_key] = -1.0

        raw_options: list[RecoveryOption] = []

        # 1. Solve single-candidate options for transparent per-supplier visibility.
        for cand in eligible_candidates:
            sol = optimize_split_supply_allocation(
                orders=orders_with_shortage,
                candidates=[cand],
                cost_weight=request.cost_weight,
                speed_weight=request.speed_weight,
                require_full_shortage_recovery=request.require_full_shortage_recovery,
                order_shortages=order_shortages,
                order_effective_deadlines=solver_deadlines,
                default_part_id=request.part_id,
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
                    option_id=(
                    f"{cand.supplier_id}-{cand.transport_mode}"
                    if (cand.part_id or request.part_id) == request.part_id
                    else f"{cand.supplier_id}-{cand.part_id}-{cand.transport_mode}"
                ),
                    supplier_id=cand.supplier_id,
                    transport_mode=cand.transport_mode,
                    is_split_supply=False,
                    levers=levers,
                    solution=sol,
                    orders=orders_with_shortage,
                    order_shortages=order_shortages,
                    default_part_id=request.part_id,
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
                order_shortages=order_shortages,
                order_effective_deadlines=solver_deadlines,
                default_part_id=request.part_id,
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
                            order_shortages=order_shortages,
                            default_part_id=request.part_id,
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
            return self._result_with_context(
                request,
                status=RecoveryStatus.SUCCESS,
                options=ranked_options,
                rejected_candidates=rejected,
                warnings=warnings,
                net_shortage_requested=total_requested,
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
        return self._result_with_context(
            request,
            status=final_status,
            options=[],
            rejected_candidates=rejected,
            warnings=warnings,
            net_shortage_requested=total_requested,
            message=(
                "No feasible recovery option was found. "
                "Review supplier, capacity, stock, delay, intervention-window, "
                "and deadline data."
            ),
        )
