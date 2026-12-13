"""Generic SQLAlchemy 2.x base repository with transaction-safe flush helpers."""

from __future__ import annotations

import uuid
from typing import Generic, TypeVar

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.database.base import Base
from backend.app.database.repositories.exceptions import (
    DuplicateEntityError,
    ForeignKeyConstraintError,
)

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """Shared persistence operations for SQLAlchemy 2.x ORM models.

    Low-level repositories never call ``session.commit()`` directly so the
    calling service or ``session_scope()`` retains explicit transaction ownership.
    """

    model: type[ModelT]

    def __init__(self, session: Session, model: type[ModelT]) -> None:
        self.session = session
        self.model = model

    def get_by_id(self, entity_id: uuid.UUID) -> ModelT | None:
        """Fetch an entity by its UUID primary key."""
        return self.session.get(self.model, entity_id)

    def list_paginated(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        order_by=None,
    ) -> list[ModelT]:
        """Return a bounded page of entities to avoid unbounded queries."""
        safe_offset = max(0, offset)
        safe_limit = max(1, min(limit, 500))
        stmt = select(self.model).offset(safe_offset).limit(safe_limit)
        if order_by is not None:
            stmt = stmt.order_by(order_by)
        return list(self.session.scalars(stmt).all())

    def count(self) -> int:
        """Return total persisted rows for this entity."""
        return int(
            self.session.scalar(select(func.count()).select_from(self.model)) or 0
        )

    def add_and_flush(self, instance: ModelT, *, identifier: str = "") -> ModelT:
        """Add an ORM instance and flush inside the active transaction."""
        self.session.add(instance)
        self._flush_with_translation(identifier=identifier)
        return instance

    def delete_instance(self, instance: ModelT, *, identifier: str = "") -> None:
        """Delete an ORM instance, translating FK/RESTRICT integrity errors cleanly."""
        self.session.delete(instance)
        self._flush_with_translation(identifier=identifier, on_delete=True)

    def _flush_with_translation(
        self,
        *,
        identifier: str = "",
        on_delete: bool = False,
    ) -> None:
        try:
            self.session.flush()
        except IntegrityError as exc:
            detail_msg = str(exc.orig).lower() if exc.orig is not None else str(exc).lower()
            if on_delete or "foreign key" in detail_msg:
                raise ForeignKeyConstraintError(
                    f"Referential integrity constraint violated on {self.model.__tablename__}.",
                    details={"table": self.model.__tablename__, "identifier": identifier},
                ) from exc
            if "unique" in detail_msg or "duplicate" in detail_msg:
                raise DuplicateEntityError(
                    self.model.__tablename__,
                    identifier or "<unique_constraint>",
                ) from exc
            raise ForeignKeyConstraintError(
                f"Database constraint violation on {self.model.__tablename__}.",
                details={"table": self.model.__tablename__, "identifier": identifier},
            ) from exc


__all__ = ["BaseRepository"]
