
"""Pydantic domain models for recovery planning."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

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
    express_lead_time_hours: Optional[float] = Field(default=None, ge=0)
    express_unit_cost: Optional[float] = Field(default=None, ge=0)


class RecoveryRequest(BaseModel):
    """Input received by the recovery engine."""

    disruption_id: str
    part_id: str
    current_supplier_id: Optional[str] = None

    current_hour: float = Field(default=0.0, ge=0)
    stockout_hour: Optional[float] = Field(default=None, ge=0)

    affected_orders: List[RecoveryOrder] = Field(default_factory=list)
    supplier_options: List[SupplierOption] = Field(default_factory=list)

    # Optional structured Stage 2-4 context propagated by Core Recovery Engine for downstream optimization & audit
    shortage_summary: Optional[Dict[str, Any]] = None
    material_impacts: Optional[List[Dict[str, Any]]] = None
    production_unit_feasibility: Optional[Dict[str, Any]] = None
    material_intervention_windows: Optional[List[Dict[str, Any]]] = None
    order_intervention_windows: Optional[List[Dict[str, Any]]] = None
    intervention_summary: Optional[Dict[str, Any]] = None
    missing_data_warnings: List[str] = Field(default_factory=list)


class RecoveryOption(BaseModel):
    """A generated recovery option."""

    option_id: str
    supplier_id: str
    transport_mode: str
    levers: List[RecoveryLever]

    feasible: bool
    status: str
    solver_status: str

    expected_arrival_hour: float
    units_requested: int
    units_fulfilled: int
    total_cost: float

    fulfilled_order_ids: List[str]
    at_risk_order_ids: List[str]
    reason_codes: List[str] = Field(default_factory=list)
    rationale: List[str] = Field(default_factory=list)


class RejectedCandidate(BaseModel):
    """A candidate rejected during feasibility checking."""

    supplier_id: str
    transport_mode: str
    reason_codes: List[str]
    message: str


class RecoveryResult(BaseModel):
    """Final result returned by the recovery engine."""

    disruption_id: str
    part_id: str
    status: RecoveryStatus
    options: List[RecoveryOption] = Field(default_factory=list)
    rejected_candidates: List[RejectedCandidate] = Field(default_factory=list)
    message: str
