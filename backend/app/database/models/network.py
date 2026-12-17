"""Tier 1 & Tier 2 supply-network ORM models: suppliers, materials, and supplier_materials."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional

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
from backend.app.database.models.mixins import TimestampMixin, new_uuid

if TYPE_CHECKING:
    from backend.app.database.models.inventory import Inventory
    from backend.app.database.models.manufacturing import BOMItem
    from backend.app.database.models.recovery import RecoveryOption, RecoveryPlan


class Supplier(TimestampMixin, Base):
    """Tier-1 vendor supplying raw materials or BOM components."""

    __tablename__ = "suppliers"
    __table_args__ = (
        CheckConstraint(
            "recovery_lead_time_hours IS NULL OR recovery_lead_time_hours >= 0",
            name="recovery_lead_time_non_negative",
        ),
        Index("ix_suppliers_name", "name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    supplier_code: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[str] = mapped_column(
        String(255), nullable=False, default="", server_default=""
    )
    note: Mapped[Optional[str ]] = mapped_column(Text, nullable=True)
    recovery_lead_time_hours: Mapped[Optional[float ]] = mapped_column(
        Float, nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )

    supplier_materials: Mapped[List[SupplierMaterial]] = relationship(
        "SupplierMaterial",
        back_populates="supplier",
        lazy="select",
        passive_deletes=True,
    )
    recovery_options: Mapped[List[RecoveryOption]] = relationship(
        "RecoveryOption",
        back_populates="supplier",
        lazy="select",
        passive_deletes=True,
    )
    recovery_plans: Mapped[List[RecoveryPlan]] = relationship(
        "RecoveryPlan",
        back_populates="supplier",
        lazy="select",
        passive_deletes=True,
    )


class Material(TimestampMixin, Base):
    """Tier-2 raw material or BOM component part."""

    __tablename__ = "materials"
    __table_args__ = (
        CheckConstraint("stock_on_hand >= 0", name="stock_on_hand_non_negative"),
        CheckConstraint(
            "daily_consumption >= 0", name="daily_consumption_non_negative"
        ),
        CheckConstraint("days_of_supply >= 0", name="days_of_supply_non_negative"),
        CheckConstraint(
            "initial_stock_units >= 0", name="initial_stock_units_non_negative"
        ),
        CheckConstraint(
            "hourly_consumption_units >= 0",
            name="hourly_consumption_units_non_negative",
        ),
        Index("ix_materials_name", "name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    material_code: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    unit: Mapped[Optional[str ]] = mapped_column(String(32), nullable=True)
    stock_on_hand: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    daily_consumption: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    days_of_supply: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    initial_stock_units: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    hourly_consumption_units: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )

    supplier_materials: Mapped[List[SupplierMaterial]] = relationship(
        "SupplierMaterial",
        back_populates="material",
        lazy="select",
        passive_deletes=True,
    )
    bom_items: Mapped[List[BOMItem]] = relationship(
        "BOMItem",
        back_populates="material",
        lazy="select",
        passive_deletes=True,
    )
    inventory_records: Mapped[List[Inventory]] = relationship(
        "Inventory",
        back_populates="material",
        lazy="select",
        passive_deletes=True,
    )
    recovery_options: Mapped[List[RecoveryOption]] = relationship(
        "RecoveryOption",
        back_populates="material",
        lazy="select",
        passive_deletes=True,
    )
    recovery_plans: Mapped[List[RecoveryPlan]] = relationship(
        "RecoveryPlan",
        back_populates="material",
        lazy="select",
        passive_deletes=True,
    )


class SupplierMaterial(TimestampMixin, Base):
    """Many-to-many sourcing link between suppliers and materials (SUPPLIES edge)."""

    __tablename__ = "supplier_materials"
    __table_args__ = (
        UniqueConstraint(
            "supplier_id",
            "material_id",
            name="uq_supplier_materials_supplier_material",
        ),
        CheckConstraint(
            "lead_time_hours IS NULL OR lead_time_hours >= 0",
            name="lead_time_hours_non_negative",
        ),
        CheckConstraint(
            "max_capacity_units_per_day IS NULL OR max_capacity_units_per_day >= 0",
            name="max_capacity_non_negative",
        ),
        CheckConstraint(
            "unit_cost IS NULL OR unit_cost >= 0",
            name="unit_cost_non_negative",
        ),
        CheckConstraint(
            "min_order_qty IS NULL OR min_order_qty >= 0",
            name="min_order_qty_non_negative",
        ),
        CheckConstraint(
            "available_quantity IS NULL OR available_quantity >= 0",
            name="available_quantity_non_negative",
        ),
        CheckConstraint(
            "capacity_units IS NULL OR capacity_units >= 0",
            name="capacity_units_non_negative",
        ),
        CheckConstraint(
            "recovery_unit_cost IS NULL OR recovery_unit_cost >= 0",
            name="recovery_unit_cost_non_negative",
        ),
        CheckConstraint(
            "express_lead_time_hours IS NULL OR express_lead_time_hours >= 0",
            name="express_lead_time_hours_non_negative",
        ),
        CheckConstraint(
            "express_unit_cost IS NULL OR express_unit_cost >= 0",
            name="express_unit_cost_non_negative",
        ),
        Index("ix_supplier_materials_supplier_id", "supplier_id"),
        Index("ix_supplier_materials_material_id", "material_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    material_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("materials.id", ondelete="RESTRICT"),
        nullable=False,
    )
    lead_time_hours: Mapped[Optional[float ]] = mapped_column(Float, nullable=True)
    max_capacity_units_per_day: Mapped[Optional[int ]] = mapped_column(
        Integer, nullable=True
    )
    unit_cost: Mapped[Optional[Decimal ]] = mapped_column(
        Numeric(12, 4), nullable=True
    )
    min_order_qty: Mapped[Optional[int ]] = mapped_column(Integer, nullable=True)
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    available_quantity: Mapped[Optional[int ]] = mapped_column(Integer, nullable=True)
    capacity_units: Mapped[Optional[int ]] = mapped_column(Integer, nullable=True)
    recovery_unit_cost: Mapped[Optional[Decimal ]] = mapped_column(
        Numeric(12, 4), nullable=True
    )
    express_available: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    express_lead_time_hours: Mapped[Optional[float ]] = mapped_column(
        Float, nullable=True
    )
    express_unit_cost: Mapped[Optional[Decimal ]] = mapped_column(
        Numeric(12, 4), nullable=True
    )

    supplier: Mapped[Supplier] = relationship(
        "Supplier", back_populates="supplier_materials", lazy="joined"
    )
    material: Mapped[Material] = relationship(
        "Material", back_populates="supplier_materials", lazy="joined"
    )


__all__ = ["Material", "Supplier", "SupplierMaterial"]
