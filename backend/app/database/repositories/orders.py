"""Repositories for Tier 4 customers, orders, and reconciled order lines."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.app.database.models import Customer, Order, OrderLine
from backend.app.database.repositories.base import BaseRepository
from backend.app.database.repositories.exceptions import (
    DuplicateEntityError,
    EntityNotFoundError,
)
from backend.app.database.seeds.scenario_seeder import derive_customer_code


class CustomerRepository(BaseRepository[Customer]):
    """CRUD and lookup operations for ``customers``."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, Customer)

    def get_by_code(self, customer_code: str) -> Customer | None:
        stmt = select(Customer).where(Customer.customer_code == customer_code.strip())
        return self.session.scalar(stmt)

    def get_by_name(self, name: str) -> Customer | None:
        stmt = select(Customer).where(Customer.name == name.strip())
        return self.session.scalar(stmt)

    def create(self, *, customer_code: str | None = None, name: str) -> Customer:
        cleaned_name = name.strip()
        code = (customer_code or derive_customer_code(cleaned_name)).strip()
        if self.get_by_code(code) is not None or self.get_by_name(cleaned_name) is not None:
            raise DuplicateEntityError("Customer", code)
        customer = Customer(customer_code=code, name=cleaned_name)
        return self.add_and_flush(customer, identifier=code)

    def get_or_create(
        self, *, name: str, customer_code: str | None = None
    ) -> tuple[Customer, bool]:
        cleaned_name = name.strip()
        existing_by_name = self.get_by_name(cleaned_name)
        if existing_by_name is not None:
            return existing_by_name, False
        code = (customer_code or derive_customer_code(cleaned_name)).strip()
        existing_by_code = self.get_by_code(code)
        if existing_by_code is not None:
            return existing_by_code, False
        customer = Customer(customer_code=code, name=cleaned_name)
        return self.add_and_flush(customer, identifier=code), True

    def delete_by_code(self, customer_code: str) -> None:
        customer = self.get_by_code(customer_code)
        if customer is None:
            raise EntityNotFoundError("Customer", customer_code)
        self.delete_instance(customer, identifier=customer_code)


class OrderRepository(BaseRepository[Order]):
    """CRUD and relationship queries for ``orders``."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, Order)

    def get_by_code(self, order_code: str) -> Order | None:
        stmt = select(Order).where(Order.order_code == order_code.strip())
        return self.session.scalar(stmt)

    def get_with_lines(self, order_code: str) -> Order | None:
        stmt = (
            select(Order)
            .where(Order.order_code == order_code.strip())
            .options(
                joinedload(Order.customer),
                selectinload(Order.lines).joinedload(OrderLine.product),
            )
        )
        return self.session.scalar(stmt)

    def list_with_details(
        self, *, offset: int = 0, limit: int = 500
    ) -> list[Order]:
        """Return orders with customer, lines, and line products eager-loaded."""
        stmt = (
            select(Order)
            .options(
                joinedload(Order.customer),
                selectinload(Order.lines).joinedload(OrderLine.product),
            )
            .order_by(Order.order_code.asc())
            .offset(max(0, offset))
            .limit(max(1, min(limit, 500)))
        )
        return list(self.session.scalars(stmt).unique().all())

    def list_by_customer(
        self, customer_id: uuid.UUID, *, offset: int = 0, limit: int = 100
    ) -> list[Order]:
        stmt = (
            select(Order)
            .where(Order.customer_id == customer_id)
            .options(selectinload(Order.lines))
            .order_by(Order.order_code.asc())
            .offset(max(0, offset))
            .limit(max(1, min(limit, 500)))
        )
        return list(self.session.scalars(stmt).all())

    def create(
        self,
        *,
        order_code: str,
        customer_id: uuid.UUID,
        label: str | None = None,
        deadline_date: date | None = None,
        delivery_deadline_hours: float | None = None,
        priority: int | None = None,
        status: str = "PENDING",
    ) -> Order:
        code = order_code.strip()
        if self.get_by_code(code) is not None:
            raise DuplicateEntityError("Order", code)
        order = Order(
            order_code=code,
            customer_id=customer_id,
            label=label or code,
            deadline_date=deadline_date,
            delivery_deadline_hours=delivery_deadline_hours,
            priority=priority,
            status=status,
        )
        return self.add_and_flush(order, identifier=code)

    def update_by_code(self, order_code: str, **fields: Any) -> Order:
        order = self.get_by_code(order_code)
        if order is None:
            raise EntityNotFoundError("Order", order_code)
        for key, value in fields.items():
            if hasattr(order, key):
                setattr(order, key, value)
        self._flush_with_translation(identifier=order_code)
        return order

    def delete_by_code(self, order_code: str) -> None:
        order = self.get_by_code(order_code)
        if order is None:
            raise EntityNotFoundError("Order", order_code)
        self.delete_instance(order, identifier=order_code)


class OrderLineRepository(BaseRepository[OrderLine]):
    """CRUD and lookup operations for reconciled ``order_lines``."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, OrderLine)

    def get_by_code(self, order_line_code: str) -> OrderLine | None:
        stmt = (
            select(OrderLine)
            .where(OrderLine.order_line_code == order_line_code.strip())
            .options(joinedload(OrderLine.order), joinedload(OrderLine.product))
        )
        return self.session.scalar(stmt)

    def get_by_order_and_line_number(
        self, order_id: uuid.UUID, line_number: int
    ) -> OrderLine | None:
        stmt = select(OrderLine).where(
            OrderLine.order_id == order_id,
            OrderLine.line_number == line_number,
        )
        return self.session.scalar(stmt)

    def create(
        self,
        *,
        order_line_code: str,
        order_id: uuid.UUID,
        product_id: uuid.UUID,
        line_number: int,
        quantity: int,
        priority: int | None = None,
        deadline_date: date | None = None,
        delivery_deadline_hours: float | None = None,
    ) -> OrderLine:
        code = order_line_code.strip()
        if self.get_by_code(code) is not None:
            raise DuplicateEntityError("OrderLine", code)
        if self.get_by_order_and_line_number(order_id, line_number) is not None:
            raise DuplicateEntityError("OrderLine", f"{order_id}:L{line_number}")
        line = OrderLine(
            order_line_code=code,
            order_id=order_id,
            product_id=product_id,
            line_number=line_number,
            quantity=quantity,
            priority=priority,
            deadline_date=deadline_date,
            delivery_deadline_hours=delivery_deadline_hours,
        )
        return self.add_and_flush(line, identifier=code)

    def update_by_code(self, order_line_code: str, **fields: Any) -> OrderLine:
        line = self.get_by_code(order_line_code)
        if line is None:
            raise EntityNotFoundError("OrderLine", order_line_code)
        for key, value in fields.items():
            if hasattr(line, key):
                setattr(line, key, value)
        self._flush_with_translation(identifier=order_line_code)
        return line


__all__ = ["CustomerRepository", "OrderLineRepository", "OrderRepository"]
