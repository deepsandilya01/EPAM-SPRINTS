
"""Pydantic contracts for Sprint 3 recovery planning."""

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class RecoveryLever(str, Enum):
    ALTERNATE_SOURCING = "ALTERNATE_SOURCING"
    EXPRESS_FREIGHT = "EXPRESS_FREIGHT"
    ORDER_PRIORITIZATION = "ORDER_PRIORITIZATION"
    SPLIT_SUPPLY = "SPLIT_SUPPLY"


class RecoveryStatus(str, Enum):
    SUCCESS = "SUCCESS"
    NO_FEASIBLE_SOLUTION = "NO_FEASIBLE_SOLUTION"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class RecoveryRejectionCode(str, Enum):
    """Structured rejection reason codes for recovery candidate validation."""

    INSUFFICIENT_SUPPLIER_STOCK = "INSUFFICIENT_SUPPLIER_STOCK"
    SUPPLIER_CAPACITY_EXCEEDED = "SUPPLIER_CAPACITY_EXCEEDED"
    ARRIVAL_AFTER_ORDER_DEADLINE = "ARRIVAL_AFTER_ORDER_DEADLINE"
    ARRIVAL_AFTER_STOCKOUT = "ARRIVAL_AFTER_STOCKOUT"
    WORST_CASE_DELAY_INFEASIBLE = "WORST_CASE_DELAY_INFEASIBLE"
    INSUFFICIENT_RECOVERY_QUANTITY = "INSUFFICIENT_RECOVERY_QUANTITY"
    INVALID_RECOVERY_CANDIDATE = "INVALID_RECOVERY_CANDIDATE"
    MATERIAL_INTERVENTION_WINDOW_EXCEEDED = "MATERIAL_INTERVENTION_WINDOW_EXCEEDED"
    ORDER_INTERVENTION_WINDOW_EXCEEDED = "ORDER_INTERVENTION_WINDOW_EXCEEDED"
    PRODUCTION_NOT_CONFIGURED = "PRODUCTION_NOT_CONFIGURED"
    PRODUCTION_INACTIVE = "PRODUCTION_INACTIVE"
    PRODUCTION_INCOMPATIBLE = "PRODUCTION_INCOMPATIBLE"
    PRODUCTION_INSUFFICIENT_CAPACITY = "PRODUCTION_INSUFFICIENT_CAPACITY"
    PRODUCTION_INSUFFICIENT_DATA = "PRODUCTION_INSUFFICIENT_DATA"
    DISRUPTED_SUPPLIER_EXCLUDED = "DISRUPTED_SUPPLIER_EXCLUDED"
    MISSING_REQUIRED_DATA = "MISSING_REQUIRED_DATA"


class RecoveryOrder(BaseModel):
    """An affected customer order."""

    order_id: str
    required_quantity: int = Field(gt=0)
    shortage_quantity: int | None = Field(default=None, ge=0)
    deadline_hours: float = Field(ge=0)
    priority: int = Field(default=3, ge=1, le=5)
    part_id: str | None = None

    @property
    def effective_shortage(self) -> int:
        """Return the shortage quantity to recover for this order."""
        if self.shortage_quantity is not None:
            return self.shortage_quantity
        return self.required_quantity


class SupplierOption(BaseModel):
    """Supplier information available for recovery."""

    supplier_id: str
    available_quantity: int | None = Field(default=None, ge=0)
    capacity_units: int | None = Field(default=None, ge=0)
    action_capacity_units: int | None = Field(default=None, ge=0)
    lead_time_hours: float | None = Field(default=None, ge=0)
    worst_case_delay_hours: float = Field(default=0.0, ge=0)
    unit_cost: float | None = Field(default=None, ge=0)
    is_available: bool = True
    is_disrupted: bool = False
    part_id: str | None = None

    express_available: bool = False
    express_lead_time_hours: float | None = Field(default=None, ge=0)
    express_worst_case_delay_hours: float | None = Field(default=None, ge=0)
    express_unit_cost: float | None = Field(default=None, ge=0)
    express_action_capacity_units: int | None = Field(default=None, ge=0)


class RecoveryRequest(BaseModel):
    """Input received by the recovery engine."""

    disruption_id: str
    part_id: str
    current_supplier_id: str | None = None

    current_hour: float = Field(default=0.0, ge=0)
    stockout_hour: float | None = Field(default=None, ge=0)
    cost_weight: float = Field(default=0.5, ge=0)
    speed_weight: float = Field(default=0.5, ge=0)
    require_full_shortage_recovery: bool = False

    affected_orders: list[RecoveryOrder] = Field(default_factory=list)
    supplier_options: list[SupplierOption] = Field(default_factory=list)

    # Optional structured context propagated by Core Recovery Engine.
    shortage_summary: dict[str, Any] | None = None
    material_impacts: list[dict[str, Any]] | None = None
    production_unit_feasibility: dict[str, Any] | None = None
    material_intervention_windows: list[dict[str, Any]] | None = None
    order_intervention_windows: list[dict[str, Any]] | None = None
    intervention_summary: dict[str, Any] | None = None
    missing_data_warnings: list[str] = Field(default_factory=list)


class AllocationDetail(BaseModel):
    """Per-order, per-supplier-action allocated recovery quantity."""

    order_id: str
    part_id: str | None = None
    supplier_id: str
    transport_mode: str
    allocated_quantity: int = Field(ge=0)
    unit_cost: float = Field(ge=0)
    total_cost: float = Field(ge=0)
    expected_arrival_hour: float = Field(ge=0)
    worst_case_arrival_hour: float = Field(ge=0)


class SupplierAllocationSummary(BaseModel):
    """Aggregated allocation summary for a supplier transport candidate."""

    supplier_id: str
    part_id: str | None = None
    transport_mode: str
    allocated_quantity: int = Field(ge=0)
    available_quantity: int = Field(ge=0)
    capacity_units: int = Field(ge=0)
    action_capacity_units: int | None = Field(default=None, ge=0)
    expected_arrival_hour: float = Field(ge=0)
    worst_case_arrival_hour: float = Field(ge=0)
    total_cost: float = Field(ge=0)


class RecoveryOption(BaseModel):
    """A generated recovery option."""

    option_id: str
    supplier_id: str
    transport_mode: str
    levers: list[RecoveryLever]

    feasible: bool
    status: str
    solver_status: str
    rank: int | None = None
    is_split_supply: bool = False

    expected_arrival_hour: float
    worst_case_arrival_hour: float | None = None
    units_requested: int
    units_fulfilled: int
    remaining_shortage: int = 0
    total_cost: float
    cost_speed_score: float | None = None
    priority_shortage_recovered: dict[int, int] = Field(default_factory=dict)

    fulfilled_order_ids: list[str]
    partially_fulfilled_order_ids: list[str] = Field(default_factory=list)
    at_risk_order_ids: list[str]
    order_fulfilled_quantities: dict[str, int] = Field(default_factory=dict)
    order_remaining_shortages: dict[str, int] = Field(default_factory=dict)
    supplier_allocations: list[SupplierAllocationSummary] = Field(
        default_factory=list
    )
    allocations: list[AllocationDetail] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list)
    rationale: list[str] = Field(default_factory=list)


class RejectedCandidate(BaseModel):
    """A candidate rejected during feasibility checking."""

    supplier_id: str
    transport_mode: str
    reason_codes: list[str]
    message: str


class RecoveryResult(BaseModel):
    """Final result returned by the recovery engine."""

    disruption_id: str
    part_id: str
    status: RecoveryStatus
    net_shortage_requested: int | None = None
    options: list[RecoveryOption] = Field(default_factory=list)
    rejected_candidates: list[RejectedCandidate] = Field(default_factory=list)
    shortage_summary: dict[str, Any] | None = None
    production_unit_feasibility: dict[str, Any] | None = None
    intervention_summary: dict[str, Any] | None = None
    missing_data_warnings: list[str] = Field(default_factory=list)
    message: str
