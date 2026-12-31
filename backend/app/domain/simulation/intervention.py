"""Intervention window (ΔT) and Stage 4 order-deadline recovery feasibility calculators.

Time-coordinate convention:
- All timestamps and deadlines are relative simulation hours measured from t = 0.0.
- ``current_hour >= 0.0`` represents elapsed simulation time when assessment runs.
- Positive durations (``alternate_supplier_lead_time_hours``, ``production_duration_hours``)
  are added to compute ``required_recovery_duration_hours``.
- Latest viable intervention start: ``latest_intervention_hour = delivery_deadline_hour - required_recovery_duration_hours``.
- Remaining intervention window: ``remaining_intervention_window_hours = latest_intervention_hour - current_hour``.
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Optional, Sequence

from backend.app.models.intervention import InterventionWindowResult
from backend.app.models.stockout import StockoutPredictionResult

DEFAULT_AT_RISK_THRESHOLD_HOURS = 2.0


def _validate_non_negative_hour(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field_name} must be a non-negative finite number")
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < 0.0:
        raise ValueError(f"{field_name} must be non-negative and finite, got {value!r}")
    return numeric


def _validate_optional_non_negative(value: Any, field_name: str) -> Optional[float]:
    if value is None:
        return None
    return _validate_non_negative_hour(value, field_name)


def calculate_intervention_window(
    stockout_result: StockoutPredictionResult,
    current_hour: float = 0.0,
    recovery_lead_time_hours: float = 5.0,
) -> InterventionWindowResult:
    """Calculate legacy stockout-based ΔT = T_stockout - T_current - t_recovery_lead_time.

    Preserves the 8-field ``InterventionWindowResult`` schema for Sprint 2/3
    benchmark compatibility.
    """
    t_current = _validate_non_negative_hour(current_hour, "current_hour")
    lead_time = _validate_non_negative_hour(
        recovery_lead_time_hours, "recovery_lead_time_hours"
    )
    t_stockout = stockout_result.stockout_hour

    if t_stockout is None:
        return InterventionWindowResult(
            stockout_hour=float("inf"),
            current_hour=t_current,
            recovery_lead_time_hours=lead_time,
            delta_t_hours=float("inf"),
            is_feasible=True,
            status="FEASIBLE",
            affected_order_ids=[],
            message="No stockout predicted. No intervention required.",
        )

    delta_t = t_stockout - t_current - lead_time

    if delta_t > 0:
        status = "FEASIBLE"
        is_feasible = True
        message = f"Action window is OPEN. {delta_t:.1f} hours remaining to intervene."
    elif delta_t == 0:
        status = "CRITICAL"
        is_feasible = True
        message = "CRITICAL: Last moment to act. Immediate action required."
    else:
        status = "BREACHED"
        is_feasible = False
        message = f"Intervention window BREACHED by {abs(delta_t):.1f} hours."

    affected_ids = [order.order_id for order in stockout_result.breached_orders]

    return InterventionWindowResult(
        stockout_hour=t_stockout,
        current_hour=t_current,
        recovery_lead_time_hours=lead_time,
        delta_t_hours=round(delta_t, 4),
        is_feasible=is_feasible,
        status=status,
        affected_order_ids=affected_ids,
        message=message,
    )


def extract_alternate_supplier_options_for_material(
    scenario: Mapping[str, Any],
    material_id: str,
    disrupted_supplier_id: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Collect material-specific alternate sourcing options (never substituting the disrupted supplier)."""
    candidates: list[dict[str, Any]] = []
    seen_modes: set[tuple[str, str]] = set()

    recovery_options = scenario.get("recovery_options")
    raw_opts: list[Mapping[str, Any]] = []
    if isinstance(recovery_options, dict):
        mat_list = recovery_options.get(material_id, [])
        if isinstance(mat_list, list):
            raw_opts = [item for item in mat_list if isinstance(item, Mapping)]
    elif isinstance(recovery_options, list):
        raw_opts = [
            item
            for item in recovery_options
            if isinstance(item, Mapping)
            and str(item.get("part_id") or item.get("material_id") or material_id).strip()
            == material_id
        ]

    for opt in raw_opts:
        sup_id = str(opt.get("supplier_id") or "").strip()
        if not sup_id or (disrupted_supplier_id and sup_id == disrupted_supplier_id):
            continue
        avail = _validate_optional_non_negative(
            opt.get("available_quantity"), "available_quantity"
        )
        cap = _validate_optional_non_negative(
            opt.get("capacity_units"), "capacity_units"
        )
        usable_cap = (
            min(avail, cap)
            if (avail is not None and cap is not None)
            else (avail if avail is not None else cap)
        )
        if usable_cap is not None and usable_cap <= 0.0:
            continue

        std_lead = opt.get("lead_time_hours")
        std_lead_val = (
            _validate_optional_non_negative(std_lead, "lead_time_hours")
            if std_lead is not None
            else None
        )
        if (sup_id, "STANDARD") not in seen_modes:
            seen_modes.add((sup_id, "STANDARD"))
            candidates.append(
                {
                    "supplier_id": sup_id,
                    "material_id": material_id,
                    "transport_mode": "STANDARD",
                    "lead_time_hours": std_lead_val,
                    "usable_capacity_units": usable_cap,
                    "source": "recovery_options",
                }
            )

        if opt.get("express_available"):
            exp_lead = opt.get("express_lead_time_hours")
            exp_lead_val = (
                _validate_optional_non_negative(exp_lead, "express_lead_time_hours")
                if exp_lead is not None
                else None
            )
            if (sup_id, "EXPRESS") not in seen_modes:
                seen_modes.add((sup_id, "EXPRESS"))
                candidates.append(
                    {
                        "supplier_id": sup_id,
                        "material_id": material_id,
                        "transport_mode": "EXPRESS",
                        "lead_time_hours": exp_lead_val,
                        "usable_capacity_units": usable_cap,
                        "source": "recovery_options",
                    }
                )

    # Also check alternate SUPPLIES edges for this material
    edges_section = scenario.get("edges", {})
    for edge in edges_section.get("supplies", []) or []:
        if not isinstance(edge, Mapping):
            continue
        sup_id = str(
            edge.get("from_supplier") or edge.get("source") or edge.get("supplier_id") or ""
        ).strip()
        to_part = str(
            edge.get("to_part") or edge.get("target") or edge.get("part_id") or ""
        ).strip()
        if (
            not sup_id
            or to_part != material_id
            or (disrupted_supplier_id and sup_id == disrupted_supplier_id)
        ):
            continue
        avail = _validate_optional_non_negative(
            edge.get("available_quantity"), "available_quantity"
        )
        cap_raw = (
            edge.get("capacity_units")
            if edge.get("capacity_units") is not None
            else edge.get("max_capacity_units_per_day")
        )
        cap = _validate_optional_non_negative(cap_raw, "capacity_units")
        usable_cap = (
            min(avail, cap)
            if (avail is not None and cap is not None)
            else (avail if avail is not None else cap)
        )
        if usable_cap is not None and usable_cap <= 0.0:
            continue

        lead_raw = edge.get("lead_time_hours")
        lead_val = (
            _validate_optional_non_negative(lead_raw, "lead_time_hours")
            if lead_raw is not None
            else None
        )
        if (sup_id, "STANDARD") not in seen_modes:
            seen_modes.add((sup_id, "STANDARD"))
            candidates.append(
                {
                    "supplier_id": sup_id,
                    "material_id": material_id,
                    "transport_mode": "STANDARD",
                    "lead_time_hours": lead_val,
                    "usable_capacity_units": usable_cap,
                    "source": "supplies_edge",
                }
            )

        if edge.get("express_available"):
            exp_raw = edge.get("express_lead_time_hours")
            exp_val = (
                _validate_optional_non_negative(exp_raw, "express_lead_time_hours")
                if exp_raw is not None
                else None
            )
            if (sup_id, "EXPRESS") not in seen_modes:
                seen_modes.add((sup_id, "EXPRESS"))
                candidates.append(
                    {
                        "supplier_id": sup_id,
                        "material_id": material_id,
                        "transport_mode": "EXPRESS",
                        "lead_time_hours": exp_val,
                        "usable_capacity_units": usable_cap,
                        "source": "supplies_edge",
                    }
                )

    return candidates


def compute_production_duration_for_quantity(
    product_id: str,
    product_quantity: float,
    production_units: Sequence[Mapping[str, Any]],
    *,
    unit_assignments: Sequence[Mapping[str, Any]] | None = None,
    explicit_production_duration_hours: Optional[float] = None,
) -> tuple[Optional[float], str, list[str]]:
    """Compute required manufacturing hours from active compatible free production capacity.

    Explicitly returns ``None`` and ``INSUFFICIENT_PRODUCTION_DATA`` when
    no active compatible capacity exists and no explicit duration was supplied,
    never fabricating ``0.0``.
    """
    if explicit_production_duration_hours is not None:
        dur = _validate_non_negative_hour(
            explicit_production_duration_hours, "production_duration_hours"
        )
        return round(dur, 6), "EXPLICIT", [
            "Using caller-supplied explicit production_duration_hours."
        ]

    qty = _validate_non_negative_hour(product_quantity, "product_quantity")
    if qty == 0.0:
        return 0.0, "ZERO_QUANTITY", ["Zero finished product quantity requires 0.0h production."]

    if not production_units:
        return None, "INSUFFICIENT_PRODUCTION_DATA", [
            "No production_units configured; production duration was not fabricated."
        ]

    assigned_by_unit: dict[str, float] = {}
    for assign in unit_assignments or ():
        ucode = str(assign.get("unit_code") or assign.get("production_unit_id") or "").strip()
        if not ucode:
            continue
        raw_val = (
            assign.get("assigned_capacity_per_hour")
            if assign.get("assigned_capacity_per_hour") is not None
            else assign.get("committed_units_per_hour")
        )
        val = _validate_optional_non_negative(raw_val, "assigned_capacity_per_hour")
        if val is not None:
            assigned_by_unit[ucode] = assigned_by_unit.get(ucode, 0.0) + val

    best_usable_rate = 0.0
    found_compatible_active = False
    found_numeric_capacity = False

    for unit in production_units:
        if not bool(unit.get("is_active", True)):
            continue
        raw_compat = unit.get("compatible_product_ids") or unit.get("supported_products")
        if isinstance(raw_compat, (list, tuple, set)):
            compat_set = {str(p).strip() for p in raw_compat if str(p).strip()}
            if product_id and product_id not in compat_set:
                continue
        found_compatible_active = True

        cap = _validate_optional_non_negative(unit.get("capacity_per_hour"), "capacity_per_hour")
        if cap is None:
            continue
        found_numeric_capacity = True
        ucode = str(unit.get("unit_code") or unit.get("id") or "").strip()
        unit_assigned = _validate_optional_non_negative(
            unit.get("assigned_capacity_per_hour"), "assigned_capacity_per_hour"
        )
        total_assigned = (unit_assigned or 0.0) + assigned_by_unit.get(ucode, 0.0)
        usable = max(0.0, cap - total_assigned)
        if usable > best_usable_rate:
            best_usable_rate = usable

    if not found_compatible_active or not found_numeric_capacity or best_usable_rate <= 0.0:
        return None, "INSUFFICIENT_PRODUCTION_DATA", [
            f"No active compatible production capacity > 0 available for '{product_id}'; production duration unknown."
        ]

    duration = round(qty / best_usable_rate, 6)
    return duration, "CALCULATED", [
        f"Computed production duration from quantity ({qty}) / best active compatible free capacity ({best_usable_rate}/hr)."
    ]


def evaluate_window_status(
    *,
    current_hour: float,
    delivery_deadline_hour: float,
    alternate_supplier_lead_time_hours: Optional[float],
    production_duration_hours: Optional[float],
    stockout_occurred: bool,
    has_alternate_supplier: bool,
    material_data_status: str = "OK",
    at_risk_threshold_hours: float = DEFAULT_AT_RISK_THRESHOLD_HOURS,
) -> dict[str, Any]:
    """Evaluate recovery feasibility and intervention window using consistent boundary rules.

    Boundary convention:
    - ``delivery_deadline_hour < current_hour`` -> ``ALREADY_BREACHED``.
    - Non-stocked-out materials -> ``NO_STOCKOUT`` (no urgent stockout window needed).
    - Missing upstream material data -> ``INSUFFICIENT_DATA``.
    - Missing usable alternate supplier -> ``NO_ALTERNATE_SUPPLIER``.
    - Missing lead time on alternate supplier -> ``MISSING_RECOVERY_LEAD_TIME``.
    - Missing production duration -> ``INSUFFICIENT_PRODUCTION_DATA``.
    - ``remaining_window == 0.0`` (intervening right at latest feasible start) is still viable
      and classified as ``AT_RISK`` (since ``0.0 <= at_risk_threshold_hours``).
    - ``remaining_window < 0.0`` -> ``INFEASIBLE``.
    """
    t_curr = _validate_non_negative_hour(current_hour, "current_hour")
    deadline = _validate_non_negative_hour(delivery_deadline_hour, "delivery_deadline_hour")
    threshold = _validate_non_negative_hour(at_risk_threshold_hours, "at_risk_threshold_hours")

    if deadline < t_curr:
        return {
            "required_recovery_duration_hours": None,
            "latest_intervention_hour": None,
            "remaining_intervention_window_hours": round(deadline - t_curr, 6),
            "feasibility_status": "ALREADY_BREACHED",
        }

    if material_data_status in {
        "MISSING_INVENTORY",
        "MISSING_CONSUMPTION",
        "INVALID_DATA",
        "INSUFFICIENT_DATA",
    }:
        return {
            "required_recovery_duration_hours": None,
            "latest_intervention_hour": None,
            "remaining_intervention_window_hours": None,
            "feasibility_status": "INSUFFICIENT_DATA",
        }

    if not stockout_occurred:
        return {
            "required_recovery_duration_hours": 0.0,
            "latest_intervention_hour": deadline,
            "remaining_intervention_window_hours": round(deadline - t_curr, 6),
            "feasibility_status": "NO_STOCKOUT",
        }

    if not has_alternate_supplier:
        return {
            "required_recovery_duration_hours": None,
            "latest_intervention_hour": None,
            "remaining_intervention_window_hours": None,
            "feasibility_status": "NO_ALTERNATE_SUPPLIER",
        }

    if alternate_supplier_lead_time_hours is None:
        return {
            "required_recovery_duration_hours": None,
            "latest_intervention_hour": None,
            "remaining_intervention_window_hours": None,
            "feasibility_status": "MISSING_RECOVERY_LEAD_TIME",
        }

    lead = _validate_non_negative_hour(
        alternate_supplier_lead_time_hours, "alternate_supplier_lead_time_hours"
    )

    if production_duration_hours is None:
        return {
            "required_recovery_duration_hours": None,
            "latest_intervention_hour": None,
            "remaining_intervention_window_hours": None,
            "feasibility_status": "INSUFFICIENT_PRODUCTION_DATA",
        }

    prod = _validate_non_negative_hour(production_duration_hours, "production_duration_hours")
    req_duration = round(lead + prod, 6)
    latest = round(deadline - req_duration, 6)
    remaining = round(latest - t_curr, 6)

    if remaining < 0.0:
        status = "INFEASIBLE"
    elif remaining <= threshold:
        status = "AT_RISK"
    else:
        status = "FEASIBLE"

    return {
        "required_recovery_duration_hours": req_duration,
        "latest_intervention_hour": latest,
        "remaining_intervention_window_hours": remaining,
        "feasibility_status": status,
    }


def _extract_order_records_and_boms(
    scenario: Mapping[str, Any],
    affected_order_ids: Sequence[str],
) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """Resolve affected order metadata (deadlines, products, quantities) and product BOM materials."""
    nodes = scenario.get("nodes", {})
    edges = scenario.get("edges", {})

    materials_by_product: dict[str, list[str]] = {}
    for edge in edges.get("used_in", []) or []:
        if not isinstance(edge, Mapping):
            continue
        mat = str(edge.get("from_part") or edge.get("source") or "").strip()
        prod = str(edge.get("to_product") or edge.get("target") or "").strip()
        if mat and prod and mat not in materials_by_product.setdefault(prod, []):
            materials_by_product[prod].append(mat)

    product_by_order: dict[str, str] = {}
    for edge in edges.get("fulfills", []) or []:
        if not isinstance(edge, Mapping):
            continue
        oid = str(edge.get("to_order") or edge.get("target") or "").strip()
        prod = str(edge.get("from_product") or edge.get("source") or "").strip()
        if oid and prod and oid not in product_by_order:
            product_by_order[oid] = prod

    orders_by_id: dict[str, Mapping[str, Any]] = {}
    for order in nodes.get("orders", []) or []:
        if isinstance(order, Mapping):
            oid = str(order.get("order_id") or order.get("id") or "").strip()
            if oid:
                orders_by_id[oid] = order

    records: list[dict[str, Any]] = []
    for oid in affected_order_ids:
        order = orders_by_id.get(oid)
        if order is None:
            continue
        raw_deadline = order.get("delivery_deadline_hours")
        deadline = (
            _validate_optional_non_negative(raw_deadline, "delivery_deadline_hours")
            if raw_deadline is not None
            else None
        )

        lines = order.get("lines")
        prod_qty_map: dict[str, float] = {}
        if isinstance(lines, list) and lines:
            for line in lines:
                if not isinstance(line, Mapping):
                    continue
                pid = str(line.get("product_id") or "").strip()
                qty_val = _validate_optional_non_negative(line.get("quantity"), "quantity")
                if pid and qty_val is not None:
                    prod_qty_map[pid] = prod_qty_map.get(pid, 0.0) + qty_val
        else:
            pid = str(order.get("product_id") or product_by_order.get(oid) or "").strip()
            qty_val = _validate_optional_non_negative(
                order.get("quantity") if "quantity" in order else 0.0, "quantity"
            )
            if pid and qty_val is not None:
                prod_qty_map[pid] = prod_qty_map.get(pid, 0.0) + qty_val

        req_mats: list[str] = []
        for pid in prod_qty_map:
            for mat in materials_by_product.get(pid, []):
                if mat not in req_mats:
                    req_mats.append(mat)

        records.append(
            {
                "order_id": oid,
                "delivery_deadline_hour": deadline,
                "product_quantities": prod_qty_map,
                "required_materials": req_mats,
                "priority": order.get("priority"),
            }
        )

    return records, materials_by_product


def evaluate_multi_part_and_order_interventions(
    *,
    scenario: Mapping[str, Any],
    material_impacts: Sequence[Mapping[str, Any]],
    disrupted_supplier_id: Optional[str],
    affected_order_ids: Sequence[str],
    current_hour: float = 0.0,
    explicit_production_duration_hours: Optional[float] = None,
    at_risk_threshold_hours: float = DEFAULT_AT_RISK_THRESHOLD_HOURS,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Compute Stage 4 per-material and per-order intervention windows independently."""
    t_curr = _validate_non_negative_hour(current_hour, "current_hour")
    threshold = _validate_non_negative_hour(
        at_risk_threshold_hours, "at_risk_threshold_hours"
    )
    if explicit_production_duration_hours is not None:
        _validate_non_negative_hour(
            explicit_production_duration_hours, "production_duration_hours"
        )

    production_units = scenario.get("production_units") or []
    unit_assignments = scenario.get("production_unit_assignments") or []
    order_records, _ = _extract_order_records_and_boms(scenario, affected_order_ids)

    impacts_by_part: dict[str, Mapping[str, Any]] = {
        str(m["part_id"]): m for m in material_impacts if m.get("part_id")
    }

    # Pre-resolve candidate alternate suppliers per affected part
    candidates_by_part: dict[str, list[dict[str, Any]]] = {
        pid: extract_alternate_supplier_options_for_material(
            scenario, pid, disrupted_supplier_id=disrupted_supplier_id
        )
        for pid in impacts_by_part
    }

    # 1. Material-level intervention windows (with per-order and per-supplier breakdowns)
    material_windows: list[dict[str, Any]] = []
    # Map (order_id, material_id) -> evaluation dict for accurate Stage 8B order aggregation
    order_material_evals: dict[tuple[str, str], dict[str, Any]] = {}

    for pid, impact in impacts_by_part.items():
        part_status = str(impact.get("status") or "OK")
        stockout_occurred = part_status == "STOCKOUT"
        part_stockout_hour = impact.get("exact_stockout_hour")
        if part_stockout_hour is None:
            part_stockout_hour = impact.get("stockout_hour")

        candidates = candidates_by_part.get(pid, [])
        has_any_alt = len(candidates) > 0
        valid_lead_candidates = [
            c for c in candidates if c.get("lead_time_hours") is not None
        ]
        # Earliest-arriving usable alternate supplier gives the physical lower bound
        fastest_candidate = (
            min(
                valid_lead_candidates,
                key=lambda c: (float(c["lead_time_hours"]), c["supplier_id"], c["transport_mode"]),
            )
            if valid_lead_candidates
            else None
        )

        # Orders requiring this specific material
        part_orders = [
            rec for rec in order_records if pid in rec["required_materials"]
        ]

        part_order_windows: list[dict[str, Any]] = []
        for orec in part_orders:
            oid = orec["order_id"]
            deadline = orec["delivery_deadline_hour"]
            # Sum production duration across products on this order requiring material pid
            prod_durations: list[float] = []
            prod_assumptions: list[str] = []
            prod_missing = False

            for prod_id, prod_qty in orec["product_quantities"].items():
                dur, _, notes = compute_production_duration_for_quantity(
                    prod_id,
                    prod_qty,
                    production_units,
                    unit_assignments=unit_assignments,
                    explicit_production_duration_hours=explicit_production_duration_hours,
                )
                prod_assumptions.extend(notes)
                if dur is None:
                    prod_missing = True
                else:
                    prod_durations.append(dur)

            total_prod_dur: Optional[float] = (
                round(sum(prod_durations), 6) if not prod_missing and prod_durations else None
            )

            # Evaluate all alternate supplier candidates independently for this (order, material)
            candidate_windows: list[dict[str, Any]] = []
            for cand in candidates:
                if deadline is None:
                    cw = {
                        "required_recovery_duration_hours": None,
                        "latest_intervention_hour": None,
                        "remaining_intervention_window_hours": None,
                        "feasibility_status": "INSUFFICIENT_DATA",
                    }
                else:
                    cw = evaluate_window_status(
                        current_hour=t_curr,
                        delivery_deadline_hour=deadline,
                        alternate_supplier_lead_time_hours=cand.get("lead_time_hours"),
                        production_duration_hours=total_prod_dur,
                        stockout_occurred=stockout_occurred,
                        has_alternate_supplier=True,
                        material_data_status=part_status,
                        at_risk_threshold_hours=threshold,
                    )
                candidate_windows.append(
                    {
                        "alternate_supplier_id": cand["supplier_id"],
                        "transport_mode": cand["transport_mode"],
                        "alternate_supplier_lead_time_hours": cand.get("lead_time_hours"),
                        **cw,
                    }
                )

            selected_alt_id = (
                fastest_candidate["supplier_id"] if fastest_candidate else None
            )
            selected_alt_mode = (
                fastest_candidate["transport_mode"] if fastest_candidate else None
            )
            selected_lead = (
                float(fastest_candidate["lead_time_hours"])
                if fastest_candidate is not None
                else None
            )

            if deadline is None:
                eval_res = {
                    "required_recovery_duration_hours": None,
                    "latest_intervention_hour": None,
                    "remaining_intervention_window_hours": None,
                    "feasibility_status": "INSUFFICIENT_DATA",
                }
            else:
                eval_res = evaluate_window_status(
                    current_hour=t_curr,
                    delivery_deadline_hour=deadline,
                    alternate_supplier_lead_time_hours=selected_lead,
                    production_duration_hours=total_prod_dur,
                    stockout_occurred=stockout_occurred,
                    has_alternate_supplier=has_any_alt,
                    material_data_status=part_status,
                    at_risk_threshold_hours=threshold,
                )

            om_entry = {
                "order_id": oid,
                "material_id": pid,
                "current_hour": t_curr,
                "stockout_hour": part_stockout_hour,
                "delivery_deadline_hour": deadline,
                "alternate_supplier_id": selected_alt_id,
                "alternate_transport_mode": selected_alt_mode,
                "alternate_supplier_lead_time_hours": selected_lead,
                "production_duration_hours": total_prod_dur,
                "required_recovery_duration_hours": eval_res[
                    "required_recovery_duration_hours"
                ],
                "latest_intervention_hour": eval_res["latest_intervention_hour"],
                "remaining_intervention_window_hours": eval_res[
                    "remaining_intervention_window_hours"
                ],
                "feasibility_status": eval_res["feasibility_status"],
                "candidate_options": candidate_windows,
                "assumptions": prod_assumptions,
            }
            part_order_windows.append(om_entry)
            order_material_evals[(oid, pid)] = om_entry

        # Material-level summary across its affected orders (preserving earliest/tightest constraint)
        earliest_mat_latest: Optional[float] = None
        earliest_mat_remaining: Optional[float] = None
        mat_limiting_order: Optional[str] = None
        mat_status = "NO_STOCKOUT" if not stockout_occurred else (
            "INSUFFICIENT_DATA" if part_status in {"MISSING_INVENTORY", "MISSING_CONSUMPTION", "INVALID_DATA"} else (
                "NO_ALTERNATE_SUPPLIER" if not has_any_alt else (
                    "MISSING_RECOVERY_LEAD_TIME" if not valid_lead_candidates else "FEASIBLE"
                )
            )
        )

        # Evaluate aggregate material-level status using individual order evaluations cleanly
        blocking_priority = {
            "ALREADY_BREACHED": 6,
            "INFEASIBLE": 5,
            "NO_ALTERNATE_SUPPLIER": 4,
            "MISSING_RECOVERY_LEAD_TIME": 3,
            "INSUFFICIENT_PRODUCTION_DATA": 2,
            "INSUFFICIENT_DATA": 1,
            "AT_RISK": 0,
            "FEASIBLE": -1,
            "NO_STOCKOUT": -2,
        }
        viable_order_evals = [
            w for w in part_order_windows if w["latest_intervention_hour"] is not None
        ]
        if viable_order_evals:
            tightest = min(
                viable_order_evals,
                key=lambda w: (float(w["remaining_intervention_window_hours"]), w["order_id"]),
            )
            earliest_mat_latest = tightest["latest_intervention_hour"]
            earliest_mat_remaining = tightest["remaining_intervention_window_hours"]
            mat_limiting_order = tightest["order_id"]

        if part_order_windows:
            # Determine material aggregate status from worst/tightest order risk
            worst_order = max(
                part_order_windows,
                key=lambda w: (blocking_priority.get(w["feasibility_status"], 0), w["order_id"]),
            )
            mat_status = worst_order["feasibility_status"]

        material_windows.append(
            {
                "material_id": pid,
                "current_hour": t_curr,
                "stockout_hour": part_stockout_hour,
                "simulation_status": part_status,
                "alternate_supplier_id": (
                    fastest_candidate["supplier_id"] if fastest_candidate else None
                ),
                "alternate_transport_mode": (
                    fastest_candidate["transport_mode"] if fastest_candidate else None
                ),
                "alternate_supplier_lead_time_hours": (
                    float(fastest_candidate["lead_time_hours"]) if fastest_candidate else None
                ),
                "alternate_options": candidates,
                "affected_order_ids": [o["order_id"] for o in part_orders],
                "limiting_order_id": mat_limiting_order,
                "latest_intervention_hour": earliest_mat_latest,
                "remaining_intervention_window_hours": earliest_mat_remaining,
                "feasibility_status": mat_status,
                "order_windows": part_order_windows,
                "assumptions": [
                    "Alternate supplier lead time uses fastest usable alternate option without cost/optimizer ranking."
                ],
            }
        )

    # 2. Order-level intervention windows (slowest / blocking required material governs each order)
    order_windows: list[dict[str, Any]] = []
    severity_rank = {
        "ALREADY_BREACHED": 7,
        "INFEASIBLE": 6,
        "NO_ALTERNATE_SUPPLIER": 5,
        "MISSING_RECOVERY_LEAD_TIME": 4,
        "INSUFFICIENT_PRODUCTION_DATA": 3,
        "INSUFFICIENT_DATA": 2,
        "AT_RISK": 1,
        "FEASIBLE": 0,
        "NO_STOCKOUT": -1,
    }

    for orec in order_records:
        oid = orec["order_id"]
        deadline = orec["delivery_deadline_hour"]
        req_mats = orec["required_materials"]

        # Compute production duration once per order cleanly
        order_prod_durations: list[float] = []
        order_prod_notes: list[str] = []
        order_prod_missing = False
        for prod_id, prod_qty in orec["product_quantities"].items():
            dur, _, notes = compute_production_duration_for_quantity(
                prod_id,
                prod_qty,
                production_units,
                unit_assignments=unit_assignments,
                explicit_production_duration_hours=explicit_production_duration_hours,
            )
            order_prod_notes.extend(notes)
            if dur is None:
                order_prod_missing = True
            else:
                order_prod_durations.append(dur)
        order_prod_dur: Optional[float] = (
            round(sum(order_prod_durations), 6)
            if not order_prod_missing and order_prod_durations
            else None
        )

        # Gather material timelines across every affected BOM component of this order
        mat_timelines: list[dict[str, Any]] = []
        for mat_id in req_mats:
            if (oid, mat_id) in order_material_evals:
                mat_timelines.append(order_material_evals[(oid, mat_id)])

        if deadline is not None and deadline < t_curr:
            final_status = "ALREADY_BREACHED"
            latest_hr = None
            rem_hr = round(deadline - t_curr, 6)
            limiting_mat = mat_timelines[0]["material_id"] if mat_timelines else None
        elif not mat_timelines:
            final_status = "NO_STOCKOUT"
            latest_hr = deadline
            rem_hr = round(deadline - t_curr, 6) if deadline is not None else None
            limiting_mat = None
        else:
            # Slowest / most constraining stocked-out or blocked material governs order feasibility
            worst = max(
                mat_timelines,
                key=lambda mt: (
                    severity_rank.get(mt["feasibility_status"], 0),
                    -(
                        mt["remaining_intervention_window_hours"]
                        if mt["remaining_intervention_window_hours"] is not None
                        else -float("inf")
                    ),
                    mt["material_id"],
                ),
            )
            final_status = worst["feasibility_status"]
            limiting_mat = worst["material_id"]
            latest_hr = worst["latest_intervention_hour"]
            rem_hr = worst["remaining_intervention_window_hours"]

        order_windows.append(
            {
                "order_id": oid,
                "current_hour": t_curr,
                "delivery_deadline_hour": deadline,
                "required_materials": req_mats,
                "limiting_material_id": limiting_mat,
                "production_duration_hours": order_prod_dur,
                "latest_intervention_hour": latest_hr,
                "remaining_intervention_window_hours": rem_hr,
                "feasibility_status": final_status,
                "material_timelines": mat_timelines,
                "assumptions": order_prod_notes,
            }
        )

    # 3. Aggregate summary without collapsing per-material / per-order lists
    feasible_orders = [o["order_id"] for o in order_windows if o["feasibility_status"] == "FEASIBLE"]
    at_risk_orders = [o["order_id"] for o in order_windows if o["feasibility_status"] == "AT_RISK"]
    breached_orders = [
        o["order_id"] for o in order_windows if o["feasibility_status"] == "ALREADY_BREACHED"
    ]
    infeasible_orders = [
        o["order_id"]
        for o in order_windows
        if o["feasibility_status"] in {"INFEASIBLE", "NO_ALTERNATE_SUPPLIER"}
    ]
    insufficient_orders = [
        o["order_id"]
        for o in order_windows
        if o["feasibility_status"]
        in {"MISSING_RECOVERY_LEAD_TIME", "INSUFFICIENT_PRODUCTION_DATA", "INSUFFICIENT_DATA"}
    ]
    no_stockout_orders = [
        o["order_id"] for o in order_windows if o["feasibility_status"] == "NO_STOCKOUT"
    ]

    active_deadlines = [
        float(o["latest_intervention_hour"])
        for o in order_windows
        if o["latest_intervention_hour"] is not None
        and o["feasibility_status"] not in {"NO_STOCKOUT", "ALREADY_BREACHED"}
    ]
    earliest_intervention_deadline = min(active_deadlines) if active_deadlines else None

    aggregate_summary = {
        "current_hour": t_curr,
        "at_risk_threshold_hours": threshold,
        "affected_orders": [o["order_id"] for o in order_windows],
        "feasible_orders": feasible_orders,
        "at_risk_orders": at_risk_orders,
        "already_breached_orders": breached_orders,
        "infeasible_orders": infeasible_orders,
        "insufficient_data_orders": insufficient_orders,
        "no_stockout_orders": no_stockout_orders,
        "earliest_intervention_deadline_hour": earliest_intervention_deadline,
        "assumptions": [
            "Time coordinates are relative simulation hours from t=0.0.",
            f"AT_RISK applies when 0.0 <= remaining_intervention_window_hours <= {threshold}.",
            "Multi-material orders are constrained by the tightest/slowest required component recovery path.",
        ],
    }

    return material_windows, order_windows, aggregate_summary


# Compatibility alias
compute_intervention_window = calculate_intervention_window

__all__ = [
    "DEFAULT_AT_RISK_THRESHOLD_HOURS",
    "calculate_intervention_window",
    "compute_intervention_window",
    "compute_production_duration_for_quantity",
    "evaluate_multi_part_and_order_interventions",
    "evaluate_window_status",
    "extract_alternate_supplier_options_for_material",
]
