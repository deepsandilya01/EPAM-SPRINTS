"""Repositories for Tier 3 manufacturing entities: products, BOMs, production units."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.app.database.models import BOM, BOMItem, Product, ProductionUnit
from backend.app.database.repositories.base import BaseRepository
from backend.app.database.repositories.exceptions import (
    DuplicateEntityError,
    EntityNotFoundError,
)


class ProductRepository(BaseRepository[Product]):
    """CRUD and BOM queries for ``products``."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, Product)

    def get_by_code(self, product_code: str) -> Product | None:
        stmt = select(Product).where(Product.product_code == product_code.strip())
        return self.session.scalar(stmt)

    def get_with_boms(self, product_code: str) -> Product | None:
        stmt = (
            select(Product)
            .where(Product.product_code == product_code.strip())
            .options(selectinload(Product.boms).selectinload(BOM.items))
        )
        return self.session.scalar(stmt)

    def create(
        self,
        *,
        product_code: str,
        name: str,
        label: str | None = None,
        parts_needed: str | None = None,
    ) -> Product:
        code = product_code.strip()
        if self.get_by_code(code) is not None:
            raise DuplicateEntityError("Product", code)
        product = Product(
            product_code=code,
            name=name.strip(),
            label=(label or name).strip(),
            parts_needed=parts_needed,
        )
        return self.add_and_flush(product, identifier=code)

    def update_by_code(self, product_code: str, **fields: Any) -> Product:
        product = self.get_by_code(product_code)
        if product is None:
            raise EntityNotFoundError("Product", product_code)
        for key, value in fields.items():
            if hasattr(product, key):
                setattr(product, key, value)
        self._flush_with_translation(identifier=product_code)
        return product

    def delete_by_code(self, product_code: str) -> None:
        product = self.get_by_code(product_code)
        if product is None:
            raise EntityNotFoundError("Product", product_code)
        self.delete_instance(product, identifier=product_code)


class BOMRepository(BaseRepository[BOM]):
    """CRUD and active-version management for ``boms`` and ``bom_items``."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, BOM)

    def get_by_code(self, bom_code: str) -> BOM | None:
        stmt = (
            select(BOM)
            .where(BOM.bom_code == bom_code.strip())
            .options(selectinload(BOM.items).joinedload(BOMItem.material))
        )
        return self.session.scalar(stmt)

    def get_active_for_product(self, product_id: uuid.UUID) -> BOM | None:
        stmt = (
            select(BOM)
            .where(BOM.product_id == product_id, BOM.is_active.is_(True))
            .options(selectinload(BOM.items).joinedload(BOMItem.material))
        )
        return self.session.scalar(stmt)

    def list_active_with_items(
        self, *, offset: int = 0, limit: int = 500
    ) -> list[BOM]:
        """Return active BOMs with product, items, and materials eager-loaded."""
        stmt = (
            select(BOM)
            .where(BOM.is_active.is_(True))
            .options(
                joinedload(BOM.product),
                selectinload(BOM.items).joinedload(BOMItem.material),
            )
            .order_by(BOM.bom_code.asc())
            .offset(max(0, offset))
            .limit(max(1, min(limit, 500)))
        )
        return list(self.session.scalars(stmt).unique().all())

    def list_for_product(
        self, product_id: uuid.UUID, *, offset: int = 0, limit: int = 50
    ) -> list[BOM]:
        stmt = (
            select(BOM)
            .where(BOM.product_id == product_id)
            .options(selectinload(BOM.items))
            .order_by(BOM.created_at.desc())
            .offset(max(0, offset))
            .limit(max(1, min(limit, 200)))
        )
        return list(self.session.scalars(stmt).all())

    def create(
        self,
        *,
        bom_code: str,
        product_id: uuid.UUID,
        version: str = "v1",
        is_active: bool = True,
        deactivate_previous: bool = False,
    ) -> BOM:
        code = bom_code.strip()
        if self.get_by_code(code) is not None:
            raise DuplicateEntityError("BOM", code)

        if is_active and deactivate_previous:
            current_active = self.get_active_for_product(product_id)
            if current_active is not None:
                current_active.is_active = False
                self._flush_with_translation(identifier=current_active.bom_code)

        bom = BOM(
            bom_code=code,
            product_id=product_id,
            version=version.strip(),
            is_active=is_active,
        )
        return self.add_and_flush(bom, identifier=code)

    def upsert_item(
        self,
        *,
        bom_id: uuid.UUID,
        material_id: uuid.UUID,
        quantity_per_unit: int,
    ) -> tuple[BOMItem, bool]:
        stmt = select(BOMItem).where(
            BOMItem.bom_id == bom_id,
            BOMItem.material_id == material_id,
        )
        existing = self.session.scalar(stmt)
        if existing is None:
            item = BOMItem(
                bom_id=bom_id,
                material_id=material_id,
                quantity_per_unit=quantity_per_unit,
            )
            self.session.add(item)
            self._flush_with_translation(identifier=f"{bom_id}:{material_id}")
            return item, True

        existing.quantity_per_unit = quantity_per_unit
        self._flush_with_translation(identifier=f"{bom_id}:{material_id}")
        return existing, False


class ProductionUnitRepository(BaseRepository[ProductionUnit]):
    """CRUD operations for ``production_units``."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, ProductionUnit)

    def get_by_code(self, unit_code: str) -> ProductionUnit | None:
        stmt = select(ProductionUnit).where(
            ProductionUnit.unit_code == unit_code.strip()
        )
        return self.session.scalar(stmt)

    def create(
        self,
        *,
        unit_code: str,
        name: str,
        location: str | None = None,
        capacity_per_hour: float | None = None,
        is_active: bool = True,
    ) -> ProductionUnit:
        code = unit_code.strip()
        if self.get_by_code(code) is not None:
            raise DuplicateEntityError("ProductionUnit", code)
        unit = ProductionUnit(
            unit_code=code,
            name=name.strip(),
            location=location,
            capacity_per_hour=capacity_per_hour,
            is_active=is_active,
        )
        return self.add_and_flush(unit, identifier=code)

    def update_by_code(self, unit_code: str, **fields: Any) -> ProductionUnit:
        unit = self.get_by_code(unit_code)
        if unit is None:
            raise EntityNotFoundError("ProductionUnit", unit_code)
        for key, value in fields.items():
            if hasattr(unit, key):
                setattr(unit, key, value)
        self._flush_with_translation(identifier=unit_code)
        return unit

    def delete_by_code(self, unit_code: str) -> None:
        unit = self.get_by_code(unit_code)
        if unit is None:
            raise EntityNotFoundError("ProductionUnit", unit_code)
        self.delete_instance(unit, identifier=unit_code)


__all__ = ["BOMRepository", "ProductRepository", "ProductionUnitRepository"]
