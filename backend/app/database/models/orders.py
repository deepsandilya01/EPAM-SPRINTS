"""Tier 4 customer and order commitment ORM models: customers, orders, order_lines."""

from __future__ import annotations

import uuid
from datetime import date
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base
from backend.app.database.models.mixins import TimestampMixin, new_uuid

if TYPE_CHECKING:
    from backend.app.database.models.manufacturing import Product


class Customer(TimestampMixin, Base):
    """Buyer organization placing product orders."""

    __tablename__ = "customers"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    customer_code: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    name: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )

    orders: Mapped[List[Order]] = relationship(
        "Order",
        back_populates="customer",
        lazy="select",
        passive_deletes=True,
    )


class Order(TimestampMixin, Base):
    """Customer purchase order header holding default priority and commitment targets."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "delivery_deadline_hours IS NULL OR delivery_deadline_hours > 0",
            name="delivery_deadline_hours_positive",
        ),
        CheckConstraint(
            "priority IS NULL OR priority >= 1",
            name="priority_positive",
        ),
        Index("ix_orders_customer_id", "customer_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    order_code: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    label: Mapped[Optional[str ]] = mapped_column(String(255), nullable=True)
    deadline_date: Mapped[Optional[date ]] = mapped_column(Date, nullable=True)
    delivery_deadline_hours: Mapped[Optional[float ]] = mapped_column(
        Float, nullable=True
    )
    priority: Mapped[Optional[int ]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDING", server_default="PENDING"
    )

    customer: Mapped[Customer] = relationship(
        "Customer", back_populates="orders", lazy="joined"
    )
    lines: Mapped[List[OrderLine]] = relationship(
        "OrderLine",
        back_populates="order",
        lazy="selectin",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class OrderLine(TimestampMixin, Base):
    """Individual line item on a customer order (maps to Product -> Order FULFILLS edge).

    Supports both stable external line identifiers (`order_line_code`) and
    composite uniqueness (`order_id`, `line_number`), plus optional line-level
    priority and delivery commitment overrides that fall back to the parent
    order header when omitted.
    """

    __tablename__ = "order_lines"
    __table_args__ = (
        UniqueConstraint(
            "order_id", "line_number", name="uq_order_lines_order_line_number"
        ),
        CheckConstraint("line_number >= 1", name="line_number_positive"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint(
            "priority IS NULL OR priority >= 1",
            name="line_priority_positive",
        ),
        CheckConstraint(
            "delivery_deadline_hours IS NULL OR delivery_deadline_hours > 0",
            name="line_delivery_deadline_hours_positive",
        ),
        Index("ix_order_lines_order_id", "order_id"),
        Index("ix_order_lines_product_id", "product_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    order_line_code: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    line_number: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    priority: Mapped[Optional[int ]] = mapped_column(Integer, nullable=True)
    deadline_date: Mapped[Optional[date ]] = mapped_column(Date, nullable=True)
    delivery_deadline_hours: Mapped[Optional[float ]] = mapped_column(
        Float, nullable=True
    )

    order: Mapped[Order] = relationship(
        "Order", back_populates="lines", lazy="select"
    )
    product: Mapped[Product] = relationship(
        "Product", back_populates="order_lines", lazy="joined"
    )

    @property
    def effective_priority(self) -> int | None:
        """Return line priority override or parent order priority."""
        if self.priority is not None:
            return self.priority
        return self.order.priority if self.order is not None else None

    @property
    def effective_deadline_date(self) -> date | None:
        """Return line deadline date or parent order deadline date."""
        if self.deadline_date is not None:
            return self.deadline_date
        return self.order.deadline_date if self.order is not None else None

    @property
    def effective_delivery_deadline_hours(self) -> float | None:
        """Return line delivery deadline hours or parent order commitment hours."""
        if self.delivery_deadline_hours is not None:
            return self.delivery_deadline_hours
        return (
            self.order.delivery_deadline_hours
            if self.order is not None
            else None
        )


__all__ = ["Customer", "Order", "OrderLine"]
