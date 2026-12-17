"""Recovery sourcing options and recovery plan persistence ORM models."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base
from backend.app.database.models.mixins import JSONVariant, TimestampMixin, new_uuid

if TYPE_CHECKING:
    from backend.app.database.models.network import Material, Supplier


class RecoveryOption(TimestampMixin, Base):
    """Relational alternate supplier sourcing and express freight quotation for recovery."""

    __tablename__ = "recovery_options"
    __table_args__ = (
        UniqueConstraint(
            "material_id",
            "supplier_code",
            name="uq_recovery_options_material_supplier",
        ),
        CheckConstraint(
            "available_quantity >= 0", name="available_quantity_non_negative"
        ),
        CheckConstraint("capacity_units >= 0", name="capacity_units_non_negative"),
        CheckConstraint("lead_time_hours >= 0", name="lead_time_hours_non_negative"),
        CheckConstraint("unit_cost >= 0", name="unit_cost_non_negative"),
        CheckConstraint(
            "express_lead_time_hours IS NULL OR express_lead_time_hours >= 0",
            name="express_lead_time_hours_non_negative",
        ),
        CheckConstraint(
            "express_unit_cost IS NULL OR express_unit_cost >= 0",
            name="express_unit_cost_non_negative",
        ),
        Index("ix_recovery_options_material_id", "material_id"),
        Index("ix_recovery_options_supplier_id", "supplier_id"),
        Index("ix_recovery_options_supplier_code", "supplier_code"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    material_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("materials.id", ondelete="RESTRICT"),
        nullable=False,
    )
    supplier_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=True,
    )
    supplier_code: Mapped[str] = mapped_column(String(64), nullable=False)
    available_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    capacity_units: Mapped[int] = mapped_column(Integer, nullable=False)
    lead_time_hours: Mapped[float] = mapped_column(Float, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    express_available: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    express_lead_time_hours: Mapped[Optional[float]] = mapped_column(
        Float, nullable=True
    )
    express_unit_cost: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(12, 4), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )

    material: Mapped[Material] = relationship(
        "Material", back_populates="recovery_options", lazy="joined"
    )
    supplier: Mapped[Optional[Supplier]] = relationship(
        "Supplier", back_populates="recovery_options", lazy="joined"
    )
    plan_options: Mapped[List[RecoveryPlanOption]] = relationship(
        "RecoveryPlanOption",
        back_populates="recovery_option",
        lazy="select",
        passive_deletes=True,
    )


class RecoveryPlan(TimestampMixin, Base):
    """Persisted recovery optimization plan generated for a disruption scenario."""

    __tablename__ = "recovery_plans"
    __table_args__ = (
        CheckConstraint(
            "status IN ('SUCCESS', 'NO_FEASIBLE_SOLUTION', 'INSUFFICIENT_DATA')",
            name="status_valid",
        ),
        CheckConstraint("current_hour >= 0", name="current_hour_non_negative"),
        CheckConstraint(
            "stockout_hour IS NULL OR stockout_hour >= 0",
            name="stockout_hour_non_negative",
        ),
        CheckConstraint(
            "delay_duration_hours IS NULL OR delay_duration_hours > 0",
            name="delay_duration_hours_positive",
        ),
        CheckConstraint(
            "cost_weight >= 0 AND cost_weight <= 1",
            name="cost_weight_range",
        ),
        CheckConstraint(
            "delay_weight >= 0 AND delay_weight <= 1",
            name="delay_weight_range",
        ),
        CheckConstraint(
            "total_feasible_options >= 0",
            name="total_feasible_options_non_negative",
        ),
        CheckConstraint(
            "execution_time_ms >= 0",
            name="execution_time_ms_non_negative",
        ),
        Index("ix_recovery_plans_material_id", "material_id"),
        Index("ix_recovery_plans_supplier_id", "supplier_id"),
        Index("ix_recovery_plans_part_code", "part_code"),
        Index("ix_recovery_plans_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    plan_code: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    disruption_id: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )
    material_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("materials.id", ondelete="SET NULL"),
        nullable=True,
    )
    part_code: Mapped[str] = mapped_column(String(64), nullable=False)
    supplier_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="SET NULL"),
        nullable=True,
    )
    current_supplier_code: Mapped[Optional[str]] = mapped_column(
        String(64), nullable=True
    )
    current_hour: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    stockout_hour: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    delay_duration_hours: Mapped[Optional[float]] = mapped_column(
        Float, nullable=True
    )
    cost_weight: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.5, server_default="0.5"
    )
    delay_weight: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.5, server_default="0.5"
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    recommended_option_code: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True
    )
    total_feasible_options: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    execution_time_ms: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    message: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    simulation_summary_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONVariant, nullable=True
    )
    request_context_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONVariant, nullable=True
    )

    material: Mapped[Optional[Material]] = relationship(
        "Material", back_populates="recovery_plans", lazy="joined"
    )
    supplier: Mapped[Optional[Supplier]] = relationship(
        "Supplier", back_populates="recovery_plans", lazy="joined"
    )
    options: Mapped[List[RecoveryPlanOption]] = relationship(
        "RecoveryPlanOption",
        back_populates="plan",
        lazy="selectin",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="RecoveryPlanOption.sequence_order",
    )


class RecoveryPlanOption(TimestampMixin, Base):
    """Ranked feasible option or rejected candidate persisted under a recovery plan."""

    __tablename__ = "recovery_plan_options"
    __table_args__ = (
        UniqueConstraint(
            "plan_id",
            "sequence_order",
            name="uq_recovery_plan_options_plan_sequence",
        ),
        CheckConstraint("sequence_order >= 1", name="sequence_order_positive"),
        CheckConstraint(
            "expected_arrival_hour IS NULL OR expected_arrival_hour >= 0",
            name="expected_arrival_hour_non_negative",
        ),
        CheckConstraint(
            "units_requested IS NULL OR units_requested >= 0",
            name="units_requested_non_negative",
        ),
        CheckConstraint(
            "units_fulfilled IS NULL OR units_fulfilled >= 0",
            name="units_fulfilled_non_negative",
        ),
        CheckConstraint(
            "total_cost IS NULL OR total_cost >= 0",
            name="total_cost_non_negative",
        ),
        CheckConstraint("rank IS NULL OR rank >= 1", name="rank_positive"),
        CheckConstraint(
            "delivery_delay_hours IS NULL OR delivery_delay_hours >= 0",
            name="delivery_delay_hours_non_negative",
        ),
        CheckConstraint(
            "fulfillment_rate IS NULL OR (fulfillment_rate >= 0 AND fulfillment_rate <= 1)",
            name="fulfillment_rate_range",
        ),
        Index("ix_recovery_plan_options_plan_id", "plan_id"),
        Index("ix_recovery_plan_options_recovery_option_id", "recovery_option_id"),
        Index("ix_recovery_plan_options_supplier_id", "supplier_id"),
        Index("ix_recovery_plan_options_supplier_code", "supplier_code"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("recovery_plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    recovery_option_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("recovery_options.id", ondelete="SET NULL"),
        nullable=True,
    )
    supplier_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="SET NULL"),
        nullable=True,
    )
    sequence_order: Mapped[int] = mapped_column(Integer, nullable=False)
    option_code: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    supplier_code: Mapped[str] = mapped_column(String(64), nullable=False)
    transport_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    feasible: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    option_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    solver_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    expected_arrival_hour: Mapped[Optional[float]] = mapped_column(
        Float, nullable=True
    )
    units_requested: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    units_fulfilled: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_cost: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(14, 4), nullable=True
    )
    rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    delivery_delay_hours: Mapped[Optional[float]] = mapped_column(
        Float, nullable=True
    )
    fulfillment_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    cost_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    delay_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    final_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ranking_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    ranking_rationale: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recommended: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    levers_json: Mapped[Optional[List[str]]] = mapped_column(
        JSONVariant, nullable=True
    )
    fulfilled_order_ids_json: Mapped[Optional[List[str]]] = mapped_column(
        JSONVariant, nullable=True
    )
    at_risk_order_ids_json: Mapped[Optional[List[str]]] = mapped_column(
        JSONVariant, nullable=True
    )
    reason_codes_json: Mapped[Optional[List[str]]] = mapped_column(
        JSONVariant, nullable=True
    )
    rationale_json: Mapped[Optional[List[str]]] = mapped_column(
        JSONVariant, nullable=True
    )

    plan: Mapped[RecoveryPlan] = relationship(
        "RecoveryPlan", back_populates="options", lazy="select"
    )
    recovery_option: Mapped[Optional[RecoveryOption]] = relationship(
        "RecoveryOption", back_populates="plan_options", lazy="select"
    )
    supplier: Mapped[Optional[Supplier]] = relationship("Supplier", lazy="select")


__all__ = ["RecoveryOption", "RecoveryPlan", "RecoveryPlanOption"]
