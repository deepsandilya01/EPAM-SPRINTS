"""Feasibility validation and business-rule checks for Sprint 3 recovery."""

from dataclasses import dataclass
from enum import Enum

from backend.app.models.recovery import (
    RecoveryOption,
    RecoveryOrder,
    RecoveryRequest,
    RejectedCandidate,
    SupplierOption,
)


class FeasibilityReasonCode(str, Enum):
    """Standardized rejection and constraint reason codes."""

    NO_AVAILABLE_STOCK = "NO_AVAILABLE_STOCK"
    NO_SUPPLIER_CAPACITY = "NO_SUPPLIER_CAPACITY"
    ARRIVAL_AFTER_STOCKOUT = "ARRIVAL_AFTER_STOCKOUT"
    DEADLINE_CONSTRAINT = "DEADLINE_CONSTRAINT"
    INSUFFICIENT_CAPACITY = "INSUFFICIENT_CAPACITY"
    INCOMPLETE_EXPRESS_DATA = "INCOMPLETE_EXPRESS_DATA"
    MISSING_REQUIRED_DATA = "MISSING_REQUIRED_DATA"
    CAPACITY_LIMITED = "CAPACITY_LIMITED"
    DISRUPTED_SUPPLIER_EXCLUDED = "DISRUPTED_SUPPLIER_EXCLUDED"


@dataclass(frozen=True)
class CandidateEvaluation:
    """Pre-solver feasibility evaluation outcome for a supplier + transport mode."""

    is_feasible: bool
    arrival_hour: float
    usable_capacity: int
    eligible_orders: list[RecoveryOrder]
    rejection: RejectedCandidate | None = None


def is_alternate_supplier(
    supplier: SupplierOption,
    current_supplier_id: str | None,
) -> bool:
    """Exclude the currently disrupted supplier from alternate sourcing."""
    if not current_supplier_id:
        return True
    return supplier.supplier_id != current_supplier_id


def get_valid_transport_modes(
    supplier: SupplierOption,
) -> tuple[list[dict], list[RejectedCandidate]]:
    """Return valid transport modes and reject incomplete express configurations."""
    modes: list[dict] = [
        {
            "mode": "STANDARD",
            "lead_time": supplier.lead_time_hours,
            "unit_cost": supplier.unit_cost,
        }
    ]
    rejected: list[RejectedCandidate] = []

    if supplier.express_available:
        # Missing-data policy: express freight requires both lead time and unit cost
        if (
            supplier.express_lead_time_hours is not None
            and supplier.express_unit_cost is not None
        ):
            modes.append(
                {
                    "mode": "EXPRESS",
                    "lead_time": supplier.express_lead_time_hours,
                    "unit_cost": supplier.express_unit_cost,
                }
            )
        else:
            rejected.append(
                RejectedCandidate(
                    supplier_id=supplier.supplier_id,
                    transport_mode="EXPRESS",
                    reason_codes=[
                        FeasibilityReasonCode.INCOMPLETE_EXPRESS_DATA.value
                    ],
                    message=(
                        "Express freight is enabled, but express lead time "
                        "or express unit cost is missing."
                    ),
                )
            )

    return modes, rejected


def validate_option_feasibility(
    request: RecoveryRequest,
    supplier: SupplierOption,
    transport_mode: str = "STANDARD",
    lead_time_hours: float | None = None,
) -> CandidateEvaluation:
    """Validate material stock, capacity, lead time, stockout window, and deadlines."""
    effective_lead_time = (
        supplier.lead_time_hours if lead_time_hours is None else lead_time_hours
    )

    # Missing-data policy: reject if core request/supplier inputs are absent or negative
    if (
        not request.affected_orders
        or effective_lead_time is None
        or effective_lead_time < 0
    ):
        return CandidateEvaluation(
            is_feasible=False,
            arrival_hour=0.0,
            usable_capacity=0,
            eligible_orders=[],
            rejection=RejectedCandidate(
                supplier_id=supplier.supplier_id,
                transport_mode=transport_mode,
                reason_codes=[
                    FeasibilityReasonCode.MISSING_REQUIRED_DATA.value
                ],
                message=(
                    "Missing affected orders or valid lead-time data for "
                    "feasibility validation."
                ),
            ),
        )

    arrival_hour = round(request.current_hour + effective_lead_time, 2)
    reason_codes: list[str] = []

    # Check material stock availability
    if supplier.available_quantity <= 0:
        reason_codes.append(FeasibilityReasonCode.NO_AVAILABLE_STOCK.value)

    # Check supplier production/shipping capacity
    if supplier.capacity_units <= 0:
        reason_codes.append(FeasibilityReasonCode.NO_SUPPLIER_CAPACITY.value)

    # Check stockout timing window when stockout_hour is provided
    if (
        request.stockout_hour is not None
        and arrival_hour > request.stockout_hour
    ):
        reason_codes.append(FeasibilityReasonCode.ARRIVAL_AFTER_STOCKOUT.value)

    if reason_codes:
        return CandidateEvaluation(
            is_feasible=False,
            arrival_hour=arrival_hour,
            usable_capacity=0,
            eligible_orders=[],
            rejection=RejectedCandidate(
                supplier_id=supplier.supplier_id,
                transport_mode=transport_mode,
                reason_codes=reason_codes,
                message="Candidate failed material, capacity, or timing checks.",
            ),
        )

    # Filter orders whose delivery deadlines can still be met
    eligible_orders = [
        order
        for order in request.affected_orders
        if arrival_hour <= order.deadline_hours
    ]

    if not eligible_orders:
        return CandidateEvaluation(
            is_feasible=False,
            arrival_hour=arrival_hour,
            usable_capacity=0,
            eligible_orders=[],
            rejection=RejectedCandidate(
                supplier_id=supplier.supplier_id,
                transport_mode=transport_mode,
                reason_codes=[FeasibilityReasonCode.DEADLINE_CONSTRAINT.value],
                message=(
                    "Arrival time exceeds all affected order delivery deadlines."
                ),
            ),
        )

    # Ensure usable capacity can satisfy at least the smallest eligible order
    usable_capacity = min(supplier.available_quantity, supplier.capacity_units)
    smallest_order_qty = min(
        order.required_quantity for order in eligible_orders
    )

    if usable_capacity < smallest_order_qty:
        return CandidateEvaluation(
            is_feasible=False,
            arrival_hour=arrival_hour,
            usable_capacity=usable_capacity,
            eligible_orders=eligible_orders,
            rejection=RejectedCandidate(
                supplier_id=supplier.supplier_id,
                transport_mode=transport_mode,
                reason_codes=[
                    FeasibilityReasonCode.INSUFFICIENT_CAPACITY.value
                ],
                message=(
                    "Available stock/capacity cannot fulfill any eligible "
                    "order completely."
                ),
            ),
        )

    return CandidateEvaluation(
        is_feasible=True,
        arrival_hour=arrival_hour,
        usable_capacity=usable_capacity,
        eligible_orders=eligible_orders,
        rejection=None,
    )


def validate_solved_option(
    option: RecoveryOption,
    supplier: SupplierOption,
    orders_by_id: dict[str, RecoveryOrder],
) -> tuple[bool, list[str]]:
    """Post-solver hard-constraint audit to guarantee REC-04 compliance."""
    violations: list[str] = []
    usable_capacity = min(supplier.available_quantity, supplier.capacity_units)

    if option.units_fulfilled <= 0:
        violations.append(FeasibilityReasonCode.INSUFFICIENT_CAPACITY.value)

    if option.units_fulfilled > usable_capacity:
        violations.append(FeasibilityReasonCode.NO_SUPPLIER_CAPACITY.value)

    for order_id in option.fulfilled_order_ids:
        order = orders_by_id.get(order_id)
        if order and option.expected_arrival_hour > order.deadline_hours:
            violations.append(FeasibilityReasonCode.DEADLINE_CONSTRAINT.value)
            break

    return len(violations) == 0, violations
