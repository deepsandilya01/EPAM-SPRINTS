"""Repositories for Tier 1 & Tier 2 supply-network entities."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.app.database.models import Material, Supplier, SupplierMaterial
from backend.app.database.repositories.base import BaseRepository
from backend.app.database.repositories.exceptions import (
    DuplicateEntityError,
    EntityNotFoundError,
)


class SupplierRepository(BaseRepository[Supplier]):
    """CRUD and relationship queries for ``suppliers``."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, Supplier)

    def get_by_code(self, supplier_code: str) -> Supplier | None:
        stmt = select(Supplier).where(Supplier.supplier_code == supplier_code.strip())
        return self.session.scalar(stmt)

    def get_with_materials(self, supplier_code: str) -> Supplier | None:
        stmt = (
            select(Supplier)
            .where(Supplier.supplier_code == supplier_code.strip())
            .options(
                selectinload(Supplier.supplier_materials).joinedload(
                    SupplierMaterial.material
                )
            )
        )
        return self.session.scalar(stmt)

    def create(
        self,
        *,
        supplier_code: str,
        name: str,
        label: str | None = None,
        location: str = "",
        note: str | None = None,
        recovery_lead_time_hours: float | None = None,
        is_active: bool = True,
    ) -> Supplier:
        code = supplier_code.strip()
        if self.get_by_code(code) is not None:
            raise DuplicateEntityError("Supplier", code)
        supplier = Supplier(
            supplier_code=code,
            name=name.strip(),
            label=(label or name).strip(),
            location=location.strip(),
            note=note,
            recovery_lead_time_hours=recovery_lead_time_hours,
            is_active=is_active,
        )
        return self.add_and_flush(supplier, identifier=code)

    def update_by_code(self, supplier_code: str, **fields: Any) -> Supplier:
        supplier = self.get_by_code(supplier_code)
        if supplier is None:
            raise EntityNotFoundError("Supplier", supplier_code)
        for key, value in fields.items():
            if hasattr(supplier, key):
                setattr(supplier, key, value)
        self._flush_with_translation(identifier=supplier_code)
        return supplier

    def delete_by_code(self, supplier_code: str) -> None:
        supplier = self.get_by_code(supplier_code)
        if supplier is None:
            raise EntityNotFoundError("Supplier", supplier_code)
        self.delete_instance(supplier, identifier=supplier_code)


class MaterialRepository(BaseRepository[Material]):
    """CRUD and relationship queries for ``materials``."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, Material)

    def get_by_code(self, material_code: str) -> Material | None:
        stmt = select(Material).where(Material.material_code == material_code.strip())
        return self.session.scalar(stmt)

    def get_with_suppliers(self, material_code: str) -> Material | None:
        stmt = (
            select(Material)
            .where(Material.material_code == material_code.strip())
            .options(
                selectinload(Material.supplier_materials).joinedload(
                    SupplierMaterial.supplier
                )
            )
        )
        return self.session.scalar(stmt)

    def create(
        self,
        *,
        material_code: str,
        name: str,
        label: str | None = None,
        unit: str | None = None,
        stock_on_hand: int = 0,
        daily_consumption: int = 0,
        days_of_supply: float = 0.0,
        initial_stock_units: float | None = None,
        hourly_consumption_units: float | None = None,
    ) -> Material:
        code = material_code.strip()
        if self.get_by_code(code) is not None:
            raise DuplicateEntityError("Material", code)
        material = Material(
            material_code=code,
            name=name.strip(),
            label=(label or name).strip(),
            unit=unit,
            stock_on_hand=stock_on_hand,
            daily_consumption=daily_consumption,
            days_of_supply=days_of_supply,
            initial_stock_units=(
                float(stock_on_hand)
                if initial_stock_units is None
                else initial_stock_units
            ),
            hourly_consumption_units=(
                round(daily_consumption / 24.0, 4)
                if hourly_consumption_units is None
                else hourly_consumption_units
            ),
        )
        return self.add_and_flush(material, identifier=code)

    def update_by_code(self, material_code: str, **fields: Any) -> Material:
        material = self.get_by_code(material_code)
        if material is None:
            raise EntityNotFoundError("Material", material_code)
        for key, value in fields.items():
            if hasattr(material, key):
                setattr(material, key, value)
        self._flush_with_translation(identifier=material_code)
        return material

    def delete_by_code(self, material_code: str) -> None:
        material = self.get_by_code(material_code)
        if material is None:
            raise EntityNotFoundError("Material", material_code)
        self.delete_instance(material, identifier=material_code)


class SupplierMaterialRepository(BaseRepository[SupplierMaterial]):
    """CRUD and lookup operations for ``supplier_materials`` links."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, SupplierMaterial)

    def get_link(
        self, supplier_id: uuid.UUID, material_id: uuid.UUID
    ) -> SupplierMaterial | None:
        stmt = select(SupplierMaterial).where(
            SupplierMaterial.supplier_id == supplier_id,
            SupplierMaterial.material_id == material_id,
        )
        return self.session.scalar(stmt)

    def list_for_supplier(
        self, supplier_id: uuid.UUID, *, offset: int = 0, limit: int = 100
    ) -> list[SupplierMaterial]:
        stmt = (
            select(SupplierMaterial)
            .where(SupplierMaterial.supplier_id == supplier_id)
            .options(joinedload_material := selectinload(SupplierMaterial.material))
            .offset(max(0, offset))
            .limit(max(1, min(limit, 500)))
        )
        _ = joinedload_material
        return list(self.session.scalars(stmt).all())

    def list_with_relations(
        self, *, offset: int = 0, limit: int = 500
    ) -> list[SupplierMaterial]:
        """Return supplier-material edges with supplier and material eager-loaded."""
        stmt = (
            select(SupplierMaterial)
            .options(
                joinedload(SupplierMaterial.supplier),
                joinedload(SupplierMaterial.material),
            )
            .order_by(SupplierMaterial.created_at.asc())
            .offset(max(0, offset))
            .limit(max(1, min(limit, 500)))
        )
        return list(self.session.scalars(stmt).unique().all())

    def create_or_update_link(
        self,
        *,
        supplier_id: uuid.UUID,
        material_id: uuid.UUID,
        lead_time_hours: float | int | None = None,
        max_capacity_units_per_day: int | None = None,
        unit_cost: Decimal | None = None,
        min_order_qty: int | None = None,
        is_primary: bool = True,
        available_quantity: int | None = None,
        capacity_units: int | None = None,
        recovery_unit_cost: Decimal | None = None,
        express_available: bool = False,
        express_lead_time_hours: float | None = None,
        express_unit_cost: Decimal | None = None,
    ) -> tuple[SupplierMaterial, bool]:
        existing = self.get_link(supplier_id, material_id)
        if existing is None:
            link = SupplierMaterial(
                supplier_id=supplier_id,
                material_id=material_id,
                lead_time_hours=float(lead_time_hours) if lead_time_hours is not None else None,
                max_capacity_units_per_day=max_capacity_units_per_day,
                unit_cost=unit_cost,
                min_order_qty=min_order_qty,
                is_primary=is_primary,
                available_quantity=available_quantity,
                capacity_units=capacity_units,
                recovery_unit_cost=recovery_unit_cost,
                express_available=express_available,
                express_lead_time_hours=express_lead_time_hours,
                express_unit_cost=express_unit_cost,
            )
            return (
                self.add_and_flush(link, identifier=f"{supplier_id}:{material_id}"),
                True,
            )

        existing.lead_time_hours = float(lead_time_hours) if lead_time_hours is not None else None
        existing.max_capacity_units_per_day = max_capacity_units_per_day
        existing.unit_cost = unit_cost
        existing.min_order_qty = min_order_qty
        existing.is_primary = is_primary
        existing.available_quantity = available_quantity
        existing.capacity_units = capacity_units
        existing.recovery_unit_cost = recovery_unit_cost
        existing.express_available = express_available
        existing.express_lead_time_hours = express_lead_time_hours
        existing.express_unit_cost = express_unit_cost
        self._flush_with_translation(identifier=f"{supplier_id}:{material_id}")
        return existing, False


__all__ = [
    "MaterialRepository",
    "SupplierMaterialRepository",
    "SupplierRepository",
]
