from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from typing import Optional, Set
from uuid import uuid4

from backend.app.data.loader import load_scenario_dataset
from backend.app.models.disruption import DisruptionEvent, DisruptionType


@lru_cache(maxsize=1)
def _load_valid_supplier_ids() -> frozenset[str]:
    """Read configured supplier IDs from the canonical scenario dataset."""
    scenario = load_scenario_dataset()
    suppliers = scenario.get("nodes", {}).get("suppliers", [])
    ids: Set[str] = set()
    for sup in suppliers:
        sid = sup.get("id") or sup.get("supplier_id")
        if sid:
            ids.add(str(sid))
    return frozenset(ids)


def create_disruption_event(
    supplier_id: str,
    disruption_type: DisruptionType = DisruptionType.SUPPLIER_DELAY,
    delay_duration_hours: float = 8.0,
    description: str = "",
    *,
    valid_supplier_ids: Optional[Set[str]] = None,
) -> DisruptionEvent:
    """Validate inputs and construct a DisruptionEvent.

    Raises ``ValueError`` for unknown supplier IDs. Non-positive
    ``delay_duration_hours`` fails Pydantic's ``gt=0`` validation, raising
    ``pydantic.ValidationError`` (which is a ``ValueError`` subclass).
    """
    valid_suppliers = (
        valid_supplier_ids if valid_supplier_ids is not None else _load_valid_supplier_ids()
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
