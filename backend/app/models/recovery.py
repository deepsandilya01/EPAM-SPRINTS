
"""Pydantic contracts for Sprint 3 recovery planning."""

from enum import Enum

from pydantic import BaseModel, Field


class RecoveryLever(str, Enum):
    ALTERNATE_SOURCING = "ALTERNATE_SOURCING"
    EXPRESS_FREIGHT = "EXPRESS_FREIGHT"
    ORDER_PRIORITIZATION = "ORDER_PRIORITIZATION"


class RecoveryStatus(str, Enum):
    SUCCESS = "SUCCESS"
    NO_FEASIBLE_SOLUTION = "NO_FEASIBLE_SOLUTION"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class RecoveryOrder(BaseModel):
    """An affected customer order."""

    order_id: str
    required_quantity: int = Field(gt=0)
    deadline_hours: float = Field(ge=0)
    priority: int = Field(default=3, ge=1, le=5)


class SupplierOption(BaseModel):
    """Supplier information available for recovery."""

    supplier_id: str
    available_quantity: int = Field(ge=0)
    capacity_units: int = Field(ge=0)
    lead_time_hours: float = Field(ge=0)
    unit_cost: float = Field(ge=0)

    express_available: bool = False
    express_lead_time_hours: float | None = Field(default=None, ge=0)
    express_unit_cost: float | None = Field(default=None, ge=0)


class RecoveryRequest(BaseModel):
    """Input received by the recovery engine."""

    disruption_id: str
    part_id: str
    current_supplier_id: str | None = None

    current_hour: float = Field(default=0.0, ge=0)
    stockout_hour: float | None = Field(default=None, ge=0)

    affected_orders: list[RecoveryOrder] = Field(default_factory=list)
    supplier_options: list[SupplierOption] = Field(default_factory=list)


class RecoveryOption(BaseModel):
    """A generated recovery option."""

    option_id: str
    supplier_id: str
    transport_mode: str
    levers: list[RecoveryLever]

    feasible: bool
    status: str
    solver_status: str

    expected_arrival_hour: float
    units_requested: int
    units_fulfilled: int
    total_cost: float

    fulfilled_order_ids: list[str]
    at_risk_order_ids: list[str]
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
    options: list[RecoveryOption] = Field(default_factory=list)
    rejected_candidates: list[RejectedCandidate] = Field(default_factory=list)
    message: str
