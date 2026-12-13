
"""Recovery candidate generation and coordination engine."""

from backend.app.domain.recovery.feasibility import (
    FeasibilityReasonCode,
    get_valid_transport_modes,
    is_alternate_supplier,
    validate_option_feasibility,
    validate_solved_option,
)
from backend.app.domain.recovery.optimizer import optimize_order_allocation
from backend.app.models.recovery import (
    RecoveryLever,
    RecoveryOption,
    RecoveryRequest,
    RecoveryResult,
    RecoveryStatus,
    RejectedCandidate,
)


class RecoveryEngine:
    """Generate feasible recovery candidates from scenario data."""

    def generate_options(
        self,
        request: RecoveryRequest,
    ) -> RecoveryResult:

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

        total_requested = sum(
            order.required_quantity
            for order in request.affected_orders
        )
        orders_by_id = {
            order.order_id: order for order in request.affected_orders
        }

        options = []
        rejected = []

        for supplier in request.supplier_options:

            # Do not use the disrupted supplier as an alternate source.
            if not is_alternate_supplier(supplier, request.current_supplier_id):
                continue

            transport_modes, mode_rejections = get_valid_transport_modes(supplier)
            rejected.extend(mode_rejections)

            for transport in transport_modes:
                mode = transport["mode"]
                lead_time = transport["lead_time"]
                unit_cost = transport["unit_cost"]

                evaluation = validate_option_feasibility(
                    request=request,
                    supplier=supplier,
                    transport_mode=mode,
                    lead_time_hours=lead_time,
                )
                if not evaluation.is_feasible:
                    if evaluation.rejection is not None:
                        rejected.append(evaluation.rejection)
                    continue

                allocation = optimize_order_allocation(
                    orders=evaluation.eligible_orders,
                    capacity_units=evaluation.usable_capacity,
                )

                selected_orders = allocation["selected_orders"]

                if not selected_orders:
                    rejected.append(
                        RejectedCandidate(
                            supplier_id=supplier.supplier_id,
                            transport_mode=mode,
                            reason_codes=[
                                FeasibilityReasonCode.INSUFFICIENT_CAPACITY.value
                            ],
                            message=(
                                "Available capacity cannot fulfil "
                                "any eligible order completely."
                            ),
                        )
                    )
                    continue

                fulfilled_ids = [
                    order.order_id for order in selected_orders
                ]

                fulfilled_quantity = sum(
                    order.required_quantity
                    for order in selected_orders
                )

                at_risk_ids = [
                    order.order_id
                    for order in request.affected_orders
                    if order.order_id not in fulfilled_ids
                ]

                total_cost = round(
                    fulfilled_quantity * unit_cost,
                    2,
                )

                levers = [
                    RecoveryLever.ALTERNATE_SOURCING,
                    RecoveryLever.ORDER_PRIORITIZATION,
                ]

                if mode == "EXPRESS":
                    levers.append(RecoveryLever.EXPRESS_FREIGHT)

                option_status = (
                    "FEASIBLE"
                    if not at_risk_ids
                    else "FEASIBLE_PARTIAL"
                )

                rationale = [
                    f"{supplier.supplier_id} is the alternate supplier.",
                    f"{mode} transport lead time is {lead_time} hours.",
                    (
                        f"{fulfilled_quantity} of {total_requested} "
                        "requested units can be allocated."
                    ),
                    (
                        "Orders were selected by priority, then "
                        "earlier deadline."
                    ),
                ]

                if at_risk_ids:
                    rationale.append(
                        "Some orders remain at risk because of "
                        "capacity or deadline constraints."
                    )

                candidate = RecoveryOption(
                    option_id=f"{supplier.supplier_id}-{mode}",
                    supplier_id=supplier.supplier_id,
                    transport_mode=mode,
                    levers=levers,
                    feasible=True,
                    status=option_status,
                    solver_status=allocation["solver_status"],
                    expected_arrival_hour=evaluation.arrival_hour,
                    units_requested=total_requested,
                    units_fulfilled=fulfilled_quantity,
                    total_cost=total_cost,
                    fulfilled_order_ids=fulfilled_ids,
                    at_risk_order_ids=at_risk_ids,
                    reason_codes=(
                        [FeasibilityReasonCode.CAPACITY_LIMITED.value]
                        if at_risk_ids
                        else []
                    ),
                    rationale=rationale,
                )

                is_compliant, violations = validate_solved_option(
                    option=candidate,
                    supplier=supplier,
                    orders_by_id=orders_by_id,
                )
                if not is_compliant:
                    rejected.append(
                        RejectedCandidate(
                            supplier_id=supplier.supplier_id,
                            transport_mode=mode,
                            reason_codes=violations,
                            message=(
                                "Candidate violated hard feasibility "
                                "constraints during post-solver audit."
                            ),
                        )
                    )
                    continue

                options.append(candidate)

        if options:
            return RecoveryResult(
                disruption_id=request.disruption_id,
                part_id=request.part_id,
                status=RecoveryStatus.SUCCESS,
                options=options,
                rejected_candidates=rejected,
                message=(
                    f"Generated {len(options)} feasible recovery option(s). "
                    "Options are ready for comparison and ranking."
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
                "Review supplier, capacity, stock and deadline data."
            ),
        )
