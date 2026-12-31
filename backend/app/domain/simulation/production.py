"""Deterministic production-unit status, compatibility, and capacity feasibility checks."""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence


def _validate_optional_non_negative(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numeric) or numeric < 0.0:
        return None
    return numeric


def evaluate_production_unit_feasibility(
    production_units: Sequence[Mapping[str, Any]],
    *,
    required_product_quantities: Mapping[str, float] | None = None,
    available_hours: float | None = None,
    unit_assignments: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate active status, product compatibility, and free capacity across production units.

    Statuses:
    - ``NOT_CONFIGURED``: ``production_units`` is empty (e.g. canonical Sprint-1 DB baseline).
    - ``FEASIBLE``: At least one active compatible unit (or compatible active unit pool) has
      enough free capacity (after existing assignments) for the required demand and window.
    - ``INSUFFICIENT_CAPACITY``: Active compatible units exist with known capacity, but free
      capacity is insufficient for required demand within ``available_hours`` (or ``<= 0``).
    - ``INACTIVE``: Production units exist, but all are inactive.
    - ``INCOMPATIBLE``: Active units exist, but none support the required products.
    - ``INSUFFICIENT_DATA``: Active compatible units lack valid ``capacity_per_hour``.
    """
    if not production_units:
        return {
            "status": "NOT_CONFIGURED",
            "feasible": None,
            "configured": False,
            "total_units": 0,
            "active_units": 0,
            "compatible_units": 0,
            "total_capacity_per_hour": None,
            "usable_capacity_per_hour": None,
            "required_product_quantities": dict(required_product_quantities or {}),
            "available_hours": available_hours,
            "unit_evaluations": [],
            "assumptions": [
                "No production_units configured in database or scenario; plant capacity was not fabricated."
            ],
        }

    req_products = {
        str(k).strip(): float(v)
        for k, v in (required_product_quantities or {}).items()
        if str(k).strip()
    }
    target_products = set(req_products.keys())
    total_required_units = sum(max(0.0, v) for v in req_products.values())

    assigned_rate_by_unit: dict[str, float] = {}
    for assign in unit_assignments or ():
        ucode = str(assign.get("unit_code") or assign.get("production_unit_id") or "").strip()
        if not ucode:
            continue
        assigned_val = _validate_optional_non_negative(
            assign.get("assigned_capacity_per_hour")
            if assign.get("assigned_capacity_per_hour") is not None
            else assign.get("committed_units_per_hour")
        )
        if assigned_val is not None:
            assigned_rate_by_unit[ucode] = assigned_rate_by_unit.get(ucode, 0.0) + assigned_val

    unit_evals: list[dict[str, Any]] = []
    active_count = 0
    compatible_active_count = 0
    feasible_units = 0
    insufficient_cap_units = 0
    insufficient_data_units = 0
    total_cap_sum = 0.0
    usable_cap_sum = 0.0
    has_numeric_capacity = False

    for unit in production_units:
        unit_code = str(unit.get("unit_code") or unit.get("id") or "UNKNOWN_UNIT").strip()
        is_active = bool(unit.get("is_active", True))
        raw_cap = unit.get("capacity_per_hour")
        cap = _validate_optional_non_negative(raw_cap)

        raw_assigned = unit.get("assigned_capacity_per_hour")
        unit_assigned = _validate_optional_non_negative(raw_assigned)
        extra_assigned = assigned_rate_by_unit.get(unit_code, 0.0)
        total_assigned = (unit_assigned or 0.0) + extra_assigned

        raw_compat = unit.get("compatible_product_ids") or unit.get("supported_products")
        compat_set = (
            {str(p).strip() for p in raw_compat if str(p).strip()}
            if isinstance(raw_compat, (list, tuple, set))
            else None
        )

        if not is_active:
            unit_evals.append(
                {
                    "unit_code": unit_code,
                    "name": unit.get("name"),
                    "is_active": False,
                    "compatible": True if compat_set is None else bool(target_products <= compat_set),
                    "capacity_per_hour": cap,
                    "assigned_capacity_per_hour": total_assigned,
                    "usable_capacity_per_hour": 0.0,
                    "status": "INACTIVE",
                    "feasible": False,
                }
            )
            continue

        active_count += 1
        is_compatible = (
            True
            if not target_products or compat_set is None
            else bool(target_products & compat_set)
        )
        if not is_compatible:
            unit_evals.append(
                {
                    "unit_code": unit_code,
                    "name": unit.get("name"),
                    "is_active": True,
                    "compatible": False,
                    "capacity_per_hour": cap,
                    "assigned_capacity_per_hour": total_assigned,
                    "usable_capacity_per_hour": 0.0,
                    "status": "INCOMPATIBLE",
                    "feasible": False,
                }
            )
            continue

        compatible_active_count += 1
        if cap is None:
            insufficient_data_units += 1
            unit_evals.append(
                {
                    "unit_code": unit_code,
                    "name": unit.get("name"),
                    "is_active": True,
                    "compatible": True,
                    "capacity_per_hour": None,
                    "assigned_capacity_per_hour": total_assigned,
                    "usable_capacity_per_hour": None,
                    "status": "INSUFFICIENT_DATA",
                    "feasible": None,
                }
            )
            continue

        has_numeric_capacity = True
        usable = max(0.0, round(cap - total_assigned, 6))
        total_cap_sum += cap
        usable_cap_sum += usable

        # Determine unit-level feasibility against demand and window
        unit_feasible = True
        unit_status = "FEASIBLE"
        required_hours: float | None = None

        if usable <= 0.0:
            unit_feasible = False
            unit_status = "INSUFFICIENT_CAPACITY"
        elif total_required_units > 0.0:
            required_hours = round(total_required_units / usable, 6)
            if available_hours is not None and (available_hours < 0.0 or required_hours > available_hours):
                unit_feasible = False
                unit_status = "INSUFFICIENT_CAPACITY"

        if unit_feasible:
            feasible_units += 1
        else:
            insufficient_cap_units += 1

        unit_evals.append(
            {
                "unit_code": unit_code,
                "name": unit.get("name"),
                "is_active": True,
                "compatible": True,
                "capacity_per_hour": round(cap, 6),
                "assigned_capacity_per_hour": round(total_assigned, 6),
                "usable_capacity_per_hour": usable,
                "required_hours": required_hours,
                "status": unit_status,
                "feasible": unit_feasible,
            }
        )

    # Check aggregate compatible pool if single units individually weren't large enough
    aggregate_feasible = False
    if has_numeric_capacity and usable_cap_sum > 0.0:
        if total_required_units <= 0.0 or available_hours is None:
            aggregate_feasible = True
        elif available_hours >= 0.0 and (total_required_units / usable_cap_sum) <= available_hours:
            aggregate_feasible = True

    if active_count == 0:
        overall_status = "INACTIVE"
        overall_feasible: bool | None = False
    elif compatible_active_count == 0:
        overall_status = "INCOMPATIBLE"
        overall_feasible = False
    elif feasible_units > 0 or aggregate_feasible:
        overall_status = "FEASIBLE"
        overall_feasible = True
    elif has_numeric_capacity or insufficient_cap_units > 0:
        overall_status = "INSUFFICIENT_CAPACITY"
        overall_feasible = False
    else:
        overall_status = "INSUFFICIENT_DATA"
        overall_feasible = None

    return {
        "status": overall_status,
        "feasible": overall_feasible,
        "configured": True,
        "total_units": len(production_units),
        "active_units": active_count,
        "compatible_units": compatible_active_count,
        "total_capacity_per_hour": round(total_cap_sum, 6) if has_numeric_capacity else None,
        "usable_capacity_per_hour": round(usable_cap_sum, 6) if has_numeric_capacity else None,
        "required_product_quantities": req_products,
        "available_hours": available_hours,
        "unit_evaluations": unit_evals,
        "assumptions": [
            "Usable production capacity per unit is max(0, capacity_per_hour - assigned_capacity_per_hour) for active compatible units."
        ],
    }


__all__ = ["evaluate_production_unit_feasibility"]
