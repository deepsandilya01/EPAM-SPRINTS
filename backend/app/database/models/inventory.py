"""Warehouse and inventory ORM models with non-polymorphic XOR integrity."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    String,
    Uuid,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base
from backend.app.database.models.mixins import TimestampMixin, new_uuid

if TYPE_CHECKING:
    from backend.app.database.models.manufacturing import Product
    from backend.app.database.models.network import Material


class Warehouse(TimestampMixin, Base):
    """Physical storage site holding raw materials or finished products."""

    __tablename__ = "warehouses"
    __table_args__ = (Index("ix_warehouses_name", "name"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    warehouse_code: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[Optional[str ]] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )

    inventory_records: Mapped[List[Inventory]] = relationship(
        "Inventory",
        back_populates="warehouse",
        lazy="select",
        passive_deletes=True,
    )


class Inventory(TimestampMixin, Base):
    """Warehouse stock balance for either a raw material OR a finished product.

    Uses separate nullable foreign keys (`material_id`, `product_id`) with an
    XOR CHECK constraint and partial unique indexes instead of an invalid
    polymorphic foreign key.
    """

    __tablename__ = "inventory"
    __table_args__ = (
        CheckConstraint(
            "(material_id IS NOT NULL AND product_id IS NULL) OR "
            "(material_id IS NULL AND product_id IS NOT NULL)",
            name="single_item_target",
        ),
        CheckConstraint("physical_qty >= 0", name="physical_qty_non_negative"),
        CheckConstraint("reserved_qty >= 0", name="reserved_qty_non_negative"),
        CheckConstraint("damaged_qty >= 0", name="damaged_qty_non_negative"),
        Index(
            "uq_inventory_warehouse_material",
            "warehouse_id",
            "material_id",
            unique=True,
            postgresql_where=text("material_id IS NOT NULL"),
            sqlite_where=text("material_id IS NOT NULL"),
        ),
        Index(
            "uq_inventory_warehouse_product",
            "warehouse_id",
            "product_id",
            unique=True,
            postgresql_where=text("product_id IS NOT NULL"),
            sqlite_where=text("product_id IS NOT NULL"),
        ),
        Index("ix_inventory_warehouse_id", "warehouse_id"),
        Index("ix_inventory_material_id", "material_id"),
        Index("ix_inventory_product_id", "product_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("warehouses.id", ondelete="RESTRICT"),
        nullable=False,
    )
    material_id: Mapped[Optional[uuid.UUID ]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("materials.id", ondelete="RESTRICT"),
        nullable=True,
    )
    product_id: Mapped[Optional[uuid.UUID ]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=True,
    )
    physical_qty: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    reserved_qty: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    damaged_qty: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )

    warehouse: Mapped[Warehouse] = relationship(
        "Warehouse", back_populates="inventory_records", lazy="joined"
    )
    material: Mapped[Optional[Material ]] = relationship(
        "Material", back_populates="inventory_records", lazy="joined"
    )
    product: Mapped[Optional[Product ]] = relationship(
        "Product", back_populates="inventory_records", lazy="joined"
    )

    @property
    def available_qty(self) -> float:
        """Compute net unallocated stock available for consumption."""
        return max(0.0, self.physical_qty - self.reserved_qty - self.damaged_qty)


__all__ = ["Inventory", "Warehouse"]
