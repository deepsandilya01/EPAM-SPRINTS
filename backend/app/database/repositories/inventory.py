"""Repositories for warehouses and non-polymorphic inventory balances."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.app.database.models import Inventory, Material, Warehouse
from backend.app.database.repositories.base import BaseRepository
from backend.app.database.repositories.exceptions import (
    DuplicateEntityError,
    EntityNotFoundError,
    InvalidRepositoryInputError,
)


class WarehouseRepository(BaseRepository[Warehouse]):
    """CRUD operations for ``warehouses``."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, Warehouse)

    def get_by_code(self, warehouse_code: str) -> Warehouse | None:
        stmt = select(Warehouse).where(
            Warehouse.warehouse_code == warehouse_code.strip()
        )
        return self.session.scalar(stmt)

    def create(
        self,
        *,
        warehouse_code: str,
        name: str,
        location: str | None = None,
        is_active: bool = True,
    ) -> Warehouse:
        code = warehouse_code.strip()
        if self.get_by_code(code) is not None:
            raise DuplicateEntityError("Warehouse", code)
        wh = Warehouse(
            warehouse_code=code,
            name=name.strip(),
            location=location,
            is_active=is_active,
        )
        return self.add_and_flush(wh, identifier=code)

    def update_by_code(self, warehouse_code: str, **fields: Any) -> Warehouse:
        wh = self.get_by_code(warehouse_code)
        if wh is None:
            raise EntityNotFoundError("Warehouse", warehouse_code)
        for key, value in fields.items():
            if hasattr(wh, key):
                setattr(wh, key, value)
        self._flush_with_translation(identifier=warehouse_code)
        return wh

    def delete_by_code(self, warehouse_code: str) -> None:
        wh = self.get_by_code(warehouse_code)
        if wh is None:
            raise EntityNotFoundError("Warehouse", warehouse_code)
        self.delete_instance(wh, identifier=warehouse_code)


class InventoryRepository(BaseRepository[Inventory]):
    """CRUD and lookup operations for non-polymorphic ``inventory`` records."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, Inventory)

    @staticmethod
    def _validate_single_target(
        material_id: uuid.UUID | None, product_id: uuid.UUID | None
    ) -> None:
        has_mat = material_id is not None
        has_prod = product_id is not None
        if has_mat == has_prod:
            raise InvalidRepositoryInputError(
                "Inventory must target exactly one of material_id or product_id."
            )

    def get_for_item(
        self,
        *,
        warehouse_id: uuid.UUID,
        material_id: uuid.UUID | None = None,
        product_id: uuid.UUID | None = None,
    ) -> Inventory | None:
        self._validate_single_target(material_id, product_id)
        if material_id is not None:
            stmt = select(Inventory).where(
                Inventory.warehouse_id == warehouse_id,
                Inventory.material_id == material_id,
            )
        else:
            stmt = select(Inventory).where(
                Inventory.warehouse_id == warehouse_id,
                Inventory.product_id == product_id,
            )
        return self.session.scalar(stmt)

    def list_by_warehouse(
        self, warehouse_id: uuid.UUID, *, offset: int = 0, limit: int = 100
    ) -> list[Inventory]:
        stmt = (
            select(Inventory)
            .where(Inventory.warehouse_id == warehouse_id)
            .options(
                joinedload(Inventory.material),
                joinedload(Inventory.product),
            )
            .offset(max(0, offset))
            .limit(max(1, min(limit, 500)))
        )
        return list(self.session.scalars(stmt).all())

    def list_by_material(
        self,
        material_id: uuid.UUID,
        *,
        active_warehouses_only: bool = True,
        offset: int = 0,
        limit: int = 500,
    ) -> list[Inventory]:
        """Return inventory records for ``material_id`` across warehouses."""
        stmt = (
            select(Inventory)
            .join(Warehouse, Inventory.warehouse_id == Warehouse.id)
            .where(Inventory.material_id == material_id)
        )
        if active_warehouses_only:
            stmt = stmt.where(Warehouse.is_active.is_(True))
        stmt = (
            stmt.options(
                joinedload(Inventory.warehouse),
                joinedload(Inventory.material),
            )
            .order_by(Warehouse.warehouse_code.asc())
            .offset(max(0, offset))
            .limit(max(1, min(limit, 500)))
        )
        return list(self.session.scalars(stmt).unique().all())

    def list_by_material_code(
        self,
        material_code: str,
        *,
        active_warehouses_only: bool = True,
        offset: int = 0,
        limit: int = 500,
    ) -> list[Inventory]:
        """Return inventory records for ``material_code`` across warehouses."""
        code = material_code.strip()
        stmt = (
            select(Inventory)
            .join(Material, Inventory.material_id == Material.id)
            .join(Warehouse, Inventory.warehouse_id == Warehouse.id)
            .where(Material.material_code == code)
        )
        if active_warehouses_only:
            stmt = stmt.where(Warehouse.is_active.is_(True))
        stmt = (
            stmt.options(
                joinedload(Inventory.warehouse),
                joinedload(Inventory.material),
            )
            .order_by(Warehouse.warehouse_code.asc())
            .offset(max(0, offset))
            .limit(max(1, min(limit, 500)))
        )
        return list(self.session.scalars(stmt).unique().all())

    def list_material_inventory_with_relations(
        self,
        *,
        active_warehouses_only: bool = True,
        offset: int = 0,
        limit: int = 500,
    ) -> list[Inventory]:
        """Return material inventory rows across warehouses in deterministic order."""
        stmt = (
            select(Inventory)
            .join(Warehouse, Inventory.warehouse_id == Warehouse.id)
            .where(Inventory.material_id.is_not(None))
        )
        if active_warehouses_only:
            stmt = stmt.where(Warehouse.is_active.is_(True))
        stmt = (
            stmt.options(
                joinedload(Inventory.warehouse),
                joinedload(Inventory.material),
            )
            .order_by(Warehouse.warehouse_code.asc(), Inventory.id.asc())
            .offset(max(0, offset))
            .limit(max(1, min(limit, 500)))
        )
        return list(self.session.scalars(stmt).unique().all())

    def upsert_balance(
        self,
        *,
        warehouse_id: uuid.UUID,
        material_id: uuid.UUID | None = None,
        product_id: uuid.UUID | None = None,
        physical_qty: float = 0.0,
        reserved_qty: float = 0.0,
        damaged_qty: float = 0.0,
    ) -> tuple[Inventory, bool]:
        self._validate_single_target(material_id, product_id)
        existing = self.get_for_item(
            warehouse_id=warehouse_id,
            material_id=material_id,
            product_id=product_id,
        )
        target_id = material_id or product_id
        if existing is None:
            record = Inventory(
                warehouse_id=warehouse_id,
                material_id=material_id,
                product_id=product_id,
                physical_qty=physical_qty,
                reserved_qty=reserved_qty,
                damaged_qty=damaged_qty,
            )
            return (
                self.add_and_flush(record, identifier=f"{warehouse_id}:{target_id}"),
                True,
            )

        existing.physical_qty = physical_qty
        existing.reserved_qty = reserved_qty
        existing.damaged_qty = damaged_qty
        self._flush_with_translation(identifier=f"{warehouse_id}:{target_id}")
        return existing, False


__all__ = ["InventoryRepository", "WarehouseRepository"]
