"""Pydantic serialization schemas for disruption simulation requests and responses."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class DisruptionRequest(BaseModel):
    """Request payload for triggering disruption simulation."""
    model_config = ConfigDict(populate_by_name=True)

    supplier_id: str = Field(
        default="SUP-01",
        description="Tier-1 Supplier identifier (e.g. 'SUP-01')",
        json_schema_extra={"example": "SUP-01"}
    )
    disruption_type: str = Field(
        default="SUPPLIER_DELAY",
        description="Category of disruption (e.g. 'SUPPLIER_DELAY')",
        json_schema_extra={"example": "SUPPLIER_DELAY"}
    )
    delay_duration_hours: float = Field(
        default=8.0,
        gt=0,
        description="Duration of supply delay in hours (must be > 0)",
        json_schema_extra={"example": 8.0}
    )
    description: str = Field(
        default="",
        description="Optional narrative describing disruption scenario",
        json_schema_extra={"example": "Benchmark test disruption"}
    )
    recovery_lead_time_hours: Optional[float] = Field(
        default=None,
        ge=0,
        description="Optional explicit recovery lead time override in hours (>= 0)",
    )
    current_hour: float = Field(
        default=0.0,
        ge=0,
        description="Current elapsed simulation hour (>= 0.0)",
    )
    production_duration_hours: Optional[float] = Field(
        default=None,
        ge=0,
        description="Optional explicit production duration override in hours (>= 0.0)",
    )
    at_risk_threshold_hours: float = Field(
        default=2.0,
        ge=0,
        description="Remaining intervention window threshold in hours for AT_RISK classification",
    )


class SimulationResponse(BaseModel):
    """Complete simulation response schema."""
    model_config = ConfigDict(populate_by_name=True)

    status: str = Field(default="success", description="Status string: 'success'")
    current_hour: float = Field(default=0.0, description="Simulation evaluation start hour")
    event: Dict[str, Any] = Field(description="DisruptionEvent details")
    impact: Dict[str, Any] = Field(description="RippleImpactSummary details")
    depletion_timeline: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        description="Hourly stock timeline"
    )
    stockout: Dict[str, Any] = Field(description="StockoutPredictionResult details")
    intervention: Dict[str, Any] = Field(description="InterventionWindowResult details")
    material_intervention_windows: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        description="Stage 4 per-material intervention windows using alternate supplier lead times",
    )
    order_intervention_windows: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        description="Stage 4 per-order delivery deadline & BOM intervention windows",
    )
    intervention_summary: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Aggregate Stage 4 intervention feasibility summary across orders",
    )
    critical_part: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Critical part metadata"
    )
    recovery_lead_time_hours: Optional[float] = Field(
        default=None,
        description="Effective recovery lead time propagated into depletion simulations",
    )
    material_impacts: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        description="Per-material simulation outcomes for all affected BOM parts",
    )
    aggregate_impact: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Aggregate multi-part simulation summary",
    )
    production_unit_feasibility: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Production-unit active status, compatibility, and capacity feasibility summary",
    )
    execution_time_ms: float = Field(
        description="End-to-end pipeline execution time in milliseconds (<25ms SLA)"
    )


__all__ = ["DisruptionRequest", "SimulationResponse"]
