
"""Recovery candidate generation and coordination engine."""

from backend.app.models.recovery import (
    RecoveryLever,
    RecoveryOption,
    RecoveryRequest,
    RecoveryResult,
    RecoveryStatus,
    RejectedCandidate,
)
from backend.app.recovery.optimizer import optimize_order_allocation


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

        options = []
        rejected = []

        for supplier in request.supplier_options:

            # Do not use the disrupted supplier as an alternate source.
            if (
                request.current_supplier_id
                and supplier.supplier_id == request.current_supplier_id
            ):
                continue

            transport_modes = [
                {
                    "mode": "STANDARD",
                    "lead_time": supplier.lead_time_hours,
                    "unit_cost": supplier.unit_cost,
                }
            ]

            # Add express only when its details are available.
            if (
                supplier.express_available
                and supplier.express_lead_time_hours is not None
                and supplier.express_unit_cost is not None
            ):
                transport_modes.append(
                    {
                        "mode": "EXPRESS",
                        "lead_time": supplier.express_lead_time_hours,
                        "unit_cost": supplier.express_unit_cost,
                    }
                )

            for transport in transport_modes:
                mode = transport["mode"]
                lead_time = transport["lead_time"]
                unit_cost = transport["unit_cost"]

                arrival_hour = request.current_hour + lead_time
                reason_codes = []

                if supplier.available_quantity <= 0:
                    reason_codes.append("NO_AVAILABLE_STOCK")

                if supplier.capacity_units <= 0:
                    reason_codes.append("NO_SUPPLIER_CAPACITY")

                if (
                    request.stockout_hour is not None
                    and arrival_hour > request.stockout_hour
                ):
                    reason_codes.append("ARRIVAL_AFTER_STOCKOUT")

                if reason_codes:
                    rejected.append(
                        RejectedCandidate(
                            supplier_id=supplier.supplier_id,
                            transport_mode=mode,
                            reason_codes=reason_codes,
                            message="Candidate failed a feasibility check.",
                        )
                    )
                    continue

                # Only consider orders whose deadlines can be met.
                eligible_orders = [
                    order
                    for order in request.affected_orders
                    if arrival_hour <= order.deadline_hours
                ]

                if not eligible_orders:
                    rejected.append(
                        RejectedCandidate(
                            supplier_id=supplier.supplier_id,
                            transport_mode=mode,
                            reason_codes=["DEADLINE_CONSTRAINT"],
                            message=(
                                "Arrival time exceeds all affected "
                                "order deadlines."
                            ),
                        )
                    )
                    continue

                usable_capacity = min(
                    supplier.available_quantity,
                    supplier.capacity_units,
                )

                allocation = optimize_order_allocation(
                    orders=eligible_orders,
                    capacity_units=usable_capacity,
                )

                selected_orders = allocation["selected_orders"]

                if not selected_orders:
                    rejected.append(
                        RejectedCandidate(
                            supplier_id=supplier.supplier_id,
                            transport_mode=mode,
                            reason_codes=["INSUFFICIENT_CAPACITY"],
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

                options.append(
                    RecoveryOption(
                        option_id=f"{supplier.supplier_id}-{mode}",
                        supplier_id=supplier.supplier_id,
                        transport_mode=mode,
                        levers=levers,
                        feasible=True,
                        status=option_status,
                        solver_status=allocation["solver_status"],
                        expected_arrival_hour=round(arrival_hour, 2),
                        units_requested=total_requested,
                        units_fulfilled=fulfilled_quantity,
                        total_cost=total_cost,
                        fulfilled_order_ids=fulfilled_ids,
                        at_risk_order_ids=at_risk_ids,
                        reason_codes=(
                            ["CAPACITY_LIMITED"] if at_risk_ids else []
                        ),
                        rationale=rationale,
                    )
                )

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
