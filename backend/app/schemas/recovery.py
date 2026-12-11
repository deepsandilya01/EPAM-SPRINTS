"""
Project: RE:Flow
Sprint: 3
File: backend/app/schemas/recovery.py

Primary Owner: Ansh
Role: Backend API Development & Service Orchestration Lead

Purpose:
Pydantic v2 request and response schemas for Sprint 3 OR-Tools Recovery Engine
endpoints (/api/recovery/*), connecting simulation outputs with ranked recovery plans
and option comparison views.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.models.recovery import (
    RecoveryLever,
    RecoveryOption,
    RecoveryOrder,
    RecoveryStatus,
    RejectedCandidate,
    SupplierOption,
)


class RecoveryRecommendRequest(BaseModel):
    """Request payload for POST /api/recovery/recommend and /generate.

    Supports both:
    1. Explicit RecoveryRequest payloads (affected_orders + supplier_options), and
    2. Direct simulation-driven requests supplying supplier_id + delay_duration_hours
       so the service resolves stockout context and alternate suppliers automatically.
    """

    model_config = ConfigDict(populate_by_name=True)

    disruption_id: Optional[str] = Field(
        default=None,
        description="Optional disruption/event identifier; generated automatically if omitted",
    )
    supplier_id: Optional[str] = Field(
        default=None,
        description="Disrupted supplier ID (e.g. 'SUP-01') used to pull live simulation & graph context",
    )
    delay_duration_hours: float = Field(
        default=8.0,
        gt=0,
        description="Supplier disruption duration in hours when running simulation context lookup",
    )
    part_id: Optional[str] = Field(
        default=None,
        description="Critical BOM part identifier (auto-resolved from critical part if omitted)",
    )
    current_supplier_id: Optional[str] = Field(
        default=None,
        description="Disrupted supplier excluded from alternate sourcing candidates",
    )
    current_hour: float = Field(default=0.0, ge=0)
    stockout_hour: Optional[float] = Field(default=None, ge=0)

    affected_orders: List[RecoveryOrder] = Field(default_factory=list)
    supplier_options: List[SupplierOption] = Field(default_factory=list)

    cost_weight: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Weight applied to normalized total cost during option ranking",
    )
    delay_weight: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Weight applied to normalized arrival delay during option ranking",
    )
    top_k: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of ranked feasible options to return",
    )

    @model_validator(mode="after")
    def _sync_supplier_ids(self) -> RecoveryRecommendRequest:
        if self.current_supplier_id is None and self.supplier_id is not None:
            self.current_supplier_id = self.supplier_id
        elif self.supplier_id is None and self.current_supplier_id is not None:
            self.supplier_id = self.current_supplier_id
        return self


class RankedRecoveryOptionSchema(RecoveryOption):
    """Feasible recovery option enriched with ranking score and comparison metrics."""

    model_config = ConfigDict(populate_by_name=True)

    rank: int = Field(ge=1)
    score: float = Field(description="Lower composite penalty score ranks higher (1st)")
    delivery_delay_hours: float = Field(ge=0.0)
    fulfillment_rate: float = Field(ge=0.0, le=1.0)
    ranking_rationale: Optional[str] = None
    # Sonal's ranking.py (PR #38) normalized comparison scores (0..100, higher is better)
    cost_score: Optional[float] = None
    delay_score: Optional[float] = None
    final_score: Optional[float] = None
    ranking_status: Optional[str] = None
    recommended: bool = False


class RecoveryPlanResponseSchema(BaseModel):
    """Complete ranked recovery plan returned by POST /api/recovery/recommend and GET /{plan_id}."""

    model_config = ConfigDict(populate_by_name=True)

    plan_id: str
    disruption_id: str
    part_id: str
    current_supplier_id: Optional[str] = None
    stockout_hour: Optional[float] = None
    status: RecoveryStatus
    recommended_option_id: Optional[str] = None
    total_feasible_options: int = Field(default=0, ge=0)
    options: List[RankedRecoveryOptionSchema] = Field(default_factory=list)
    rejected_candidates: List[RejectedCandidate] = Field(default_factory=list)
    simulation_summary: Optional[Dict[str, Any]] = None
    execution_time_ms: float = Field(ge=0.0)
    created_at: str
    message: str


class RecoveryCompareResponseSchema(BaseModel):
    """Structured cost vs. delivery comparison view for a generated recovery plan."""

    model_config = ConfigDict(populate_by_name=True)

    plan_id: str
    disruption_id: str
    part_id: str
    status: RecoveryStatus
    recommended_option_id: Optional[str] = None
    cost_range: Dict[str, float] = Field(default_factory=dict)
    arrival_range_hours: Dict[str, float] = Field(default_factory=dict)
    options: List[RankedRecoveryOptionSchema] = Field(default_factory=list)
    rejected_candidates: List[RejectedCandidate] = Field(default_factory=list)


__all__ = [
    "RecoveryLever",
    "RecoveryOrder",
    "RecoveryOption",
    "RecoveryStatus",
    "RejectedCandidate",
    "SupplierOption",
    "RecoveryRecommendRequest",
    "RankedRecoveryOptionSchema",
    "RecoveryPlanResponseSchema",
    "RecoveryCompareResponseSchema",
]
