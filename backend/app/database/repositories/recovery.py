"""Repositories for relational recovery options and persisted recovery plans."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.app.database.models import (
    Material,
    RecoveryOption,
    RecoveryPlan,
    RecoveryPlanOption,
)
from backend.app.database.repositories.base import BaseRepository
from backend.app.database.repositories.exceptions import DuplicateEntityError


class RecoveryOptionRepository(BaseRepository[RecoveryOption]):
    """CRUD and material-indexed lookups for ``recovery_options``."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, RecoveryOption)

    def get_by_material_and_supplier(
        self, material_id: uuid.UUID, supplier_code: str
    ) -> RecoveryOption | None:
        stmt = select(RecoveryOption).where(
            RecoveryOption.material_id == material_id,
            RecoveryOption.supplier_code == supplier_code.strip(),
        )
        return self.session.scalar(stmt)

    def list_for_material_code(
        self, material_code: str, *, active_only: bool = True
    ) -> list[RecoveryOption]:
        stmt = (
            select(RecoveryOption)
            .join(Material, RecoveryOption.material_id == Material.id)
            .where(Material.material_code == material_code.strip())
            .options(
                joinedload(RecoveryOption.material),
                joinedload(RecoveryOption.supplier),
            )
            .order_by(RecoveryOption.supplier_code.asc())
        )
        if active_only:
            stmt = stmt.where(RecoveryOption.is_active.is_(True))
        return list(self.session.scalars(stmt).unique().all())

    def list_with_relations(
        self, *, offset: int = 0, limit: int = 500
    ) -> list[RecoveryOption]:
        stmt = (
            select(RecoveryOption)
            .options(
                joinedload(RecoveryOption.material),
                joinedload(RecoveryOption.supplier),
            )
            .order_by(RecoveryOption.supplier_code.asc())
            .offset(max(0, offset))
            .limit(max(1, min(limit, 500)))
        )
        return list(self.session.scalars(stmt).unique().all())

    def upsert_option(
        self,
        *,
        material_id: uuid.UUID,
        supplier_code: str,
        supplier_id: uuid.UUID | None = None,
        available_quantity: int,
        capacity_units: int,
        lead_time_hours: float,
        unit_cost: Decimal,
        express_available: bool = False,
        express_lead_time_hours: float | None = None,
        express_unit_cost: Decimal | None = None,
        is_active: bool = True,
    ) -> tuple[RecoveryOption, bool]:
        code = supplier_code.strip()
        existing = self.get_by_material_and_supplier(material_id, code)
        if existing is None:
            option = RecoveryOption(
                material_id=material_id,
                supplier_id=supplier_id,
                supplier_code=code,
                available_quantity=available_quantity,
                capacity_units=capacity_units,
                lead_time_hours=lead_time_hours,
                unit_cost=unit_cost,
                express_available=express_available,
                express_lead_time_hours=express_lead_time_hours,
                express_unit_cost=express_unit_cost,
                is_active=is_active,
            )
            return (
                self.add_and_flush(option, identifier=f"{material_id}:{code}"),
                True,
            )

        existing.supplier_id = supplier_id
        existing.available_quantity = available_quantity
        existing.capacity_units = capacity_units
        existing.lead_time_hours = lead_time_hours
        existing.unit_cost = unit_cost
        existing.express_available = express_available
        existing.express_lead_time_hours = express_lead_time_hours
        existing.express_unit_cost = express_unit_cost
        existing.is_active = is_active
        self._flush_with_translation(identifier=f"{material_id}:{code}")
        return existing, False


class RecoveryPlanRepository(BaseRepository[RecoveryPlan]):
    """CRUD and eager option queries for ``recovery_plans``."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, RecoveryPlan)

    def get_by_plan_code(self, plan_code: str) -> RecoveryPlan | None:
        stmt = (
            select(RecoveryPlan)
            .where(RecoveryPlan.plan_code == plan_code.strip())
            .options(
                joinedload(RecoveryPlan.material),
                joinedload(RecoveryPlan.supplier),
                selectinload(RecoveryPlan.options),
            )
        )
        return self.session.scalar(stmt)

    def list_recent(
        self, *, offset: int = 0, limit: int = 50
    ) -> list[RecoveryPlan]:
        stmt = (
            select(RecoveryPlan)
            .order_by(RecoveryPlan.created_at.desc())
            .options(selectinload(RecoveryPlan.options))
            .offset(max(0, offset))
            .limit(max(1, min(limit, 500)))
        )
        return list(self.session.scalars(stmt).unique().all())

    def create_with_options(
        self,
        *,
        plan: RecoveryPlan,
        options: list[RecoveryPlanOption] | None = None,
    ) -> RecoveryPlan:
        if self.get_by_plan_code(plan.plan_code) is not None:
            raise DuplicateEntityError("RecoveryPlan", plan.plan_code)
        for item in options or []:
            plan.options.append(item)
        return self.add_and_flush(plan, identifier=plan.plan_code)


__all__ = ["RecoveryOptionRepository", "RecoveryPlanRepository"]
