"""Tier 3 manufacturing ORM models: products, boms, bom_items, and production_units."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base
from backend.app.database.models.mixins import TimestampMixin, new_uuid

if TYPE_CHECKING:
    from backend.app.database.models.inventory import Inventory
    from backend.app.database.models.network import Material
    from backend.app.database.models.orders import OrderLine


class Product(TimestampMixin, Base):
    """Tier-3 finished manufactured assembly."""

    __tablename__ = "products"
    __table_args__ = (Index("ix_products_name", "name"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    product_code: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    parts_needed: Mapped[Optional[str ]] = mapped_column(Text, nullable=True)

    boms: Mapped[List[BOM]] = relationship(
        "BOM",
        back_populates="product",
        lazy="select",
        passive_deletes=True,
    )
    order_lines: Mapped[List[OrderLine]] = relationship(
        "OrderLine",
        back_populates="product",
        lazy="select",
        passive_deletes=True,
    )
    inventory_records: Mapped[List[Inventory]] = relationship(
        "Inventory",
        back_populates="product",
        lazy="select",
        passive_deletes=True,
    )


class BOM(TimestampMixin, Base):
    """Versioned Bill of Materials header for a finished product.

    Enforces at most one active BOM version per product using a partial unique
    index compatible with both PostgreSQL and SQLite.
    """

    __tablename__ = "boms"
    __table_args__ = (
        UniqueConstraint("product_id", "version", name="uq_boms_product_version"),
        Index(
            "uq_boms_one_active_per_product",
            "product_id",
            unique=True,
            postgresql_where=text("is_active IS TRUE"),
            sqlite_where=text("is_active = 1"),
        ),
        Index("ix_boms_product_id", "product_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    bom_code: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version: Mapped[str] = mapped_column(
        String(32), nullable=False, default="v1", server_default="v1"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )

    product: Mapped[Product] = relationship(
        "Product", back_populates="boms", lazy="joined"
    )
    items: Mapped[List[BOMItem]] = relationship(
        "BOMItem",
        back_populates="bom",
        lazy="selectin",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class BOMItem(TimestampMixin, Base):
    """Component requirement belonging to a BOM version (USED_IN edge)."""

    __tablename__ = "bom_items"
    __table_args__ = (
        UniqueConstraint("bom_id", "material_id", name="uq_bom_items_bom_material"),
        CheckConstraint("quantity_per_unit > 0", name="quantity_per_unit_positive"),
        Index("ix_bom_items_bom_id", "bom_id"),
        Index("ix_bom_items_material_id", "material_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    bom_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("boms.id", ondelete="CASCADE"),
        nullable=False,
    )
    material_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("materials.id", ondelete="RESTRICT"),
        nullable=False,
    )
    quantity_per_unit: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )

    bom: Mapped[BOM] = relationship(
        "BOM", back_populates="items", lazy="select"
    )
    material: Mapped[Material] = relationship(
        "Material", back_populates="bom_items", lazy="joined"
    )


class ProductionUnit(TimestampMixin, Base):
    """Manufacturing facility or production line."""

    __tablename__ = "production_units"
    __table_args__ = (
        CheckConstraint(
            "capacity_per_hour IS NULL OR capacity_per_hour >= 0",
            name="capacity_per_hour_non_negative",
        ),
        Index("ix_production_units_name", "name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    unit_code: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[Optional[str ]] = mapped_column(String(255), nullable=True)
    capacity_per_hour: Mapped[Optional[float ]] = mapped_column(
        Float, nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )


__all__ = ["BOM", "BOMItem", "Product", "ProductionUnit"]
