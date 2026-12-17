from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Set
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.database.connection import (
    DatabaseConfigError,
    DatabaseConnectionError,
    DatabaseEmptyError,
)
from backend.app.database.models import Supplier
from backend.app.database.repositories import SupplierRepository
from backend.app.database.session import session_scope
from backend.app.models.disruption import DisruptionEvent, DisruptionType


def _load_valid_supplier_ids(
    *,
    session: Session | None = None,
) -> frozenset[str]:
    """Retrieve authoritative active supplier IDs from PostgreSQL (or active fixture mode)."""
    if session is not None:
        sup_repo = SupplierRepository(session)
        rows = sup_repo.list_paginated(limit=500, order_by=Supplier.supplier_code.asc())
        ids = frozenset(s.supplier_code for s in rows if s.is_active)
        if not ids:
            raise DatabaseEmptyError("No active suppliers found in PostgreSQL.")
        return ids

    from backend.app.services.graph_service import service_instance

    # Explicit test fixture mode initialized by conftest / from_fixture(): use loaded graph suppliers
    if getattr(service_instance, "_initialized", False) and not service_instance.use_database:
        return frozenset(
            str(n)
            for n, attrs in service_instance.graph.nodes(data=True)
            if attrs.get("kind") == "supplier"
        )

    try:
        with session_scope() as db_session:
            sup_repo = SupplierRepository(db_session)
            rows = sup_repo.list_paginated(limit=500, order_by=Supplier.supplier_code.asc())
            ids = frozenset(s.supplier_code for s in rows if s.is_active)
            if not ids:
                raise DatabaseEmptyError("No active suppliers found in PostgreSQL.")
            return ids
    except (DatabaseConfigError, DatabaseConnectionError, DatabaseEmptyError):
        raise
    except SQLAlchemyError as exc:
        raise DatabaseConnectionError(
            "Unable to query supplier IDs from PostgreSQL.",
            details={"reason": type(exc).__name__},
        ) from exc


def create_disruption_event(
    supplier_id: str,
    disruption_type: DisruptionType = DisruptionType.SUPPLIER_DELAY,
    delay_duration_hours: float = 8.0,
    description: str = "",
    *,
    valid_supplier_ids: Optional[Set[str] | frozenset[str]] = None,
    session: Session | None = None,
) -> DisruptionEvent:
    """Validate inputs and construct a DisruptionEvent.

    Raises ``ValueError`` for unknown supplier IDs. Non-positive
    ``delay_duration_hours`` fails Pydantic's ``gt=0`` validation, raising
    ``pydantic.ValidationError`` (which is a ``ValueError`` subclass).
    """
    valid_suppliers = (
        valid_supplier_ids
        if valid_supplier_ids is not None
        else _load_valid_supplier_ids(session=session)
    )
    if supplier_id not in valid_suppliers:
        raise ValueError(f"Unknown supplier ID: {supplier_id}")

    return DisruptionEvent(
        event_id=str(uuid4()),
        supplier_id=supplier_id,
        disruption_type=disruption_type,
        delay_duration_hours=delay_duration_hours,
        created_at=datetime.now(timezone.utc),
        description=description,
    )
