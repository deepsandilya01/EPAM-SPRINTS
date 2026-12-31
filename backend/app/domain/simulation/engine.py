"""Orchestrated multi-part disruption simulation pipeline joining event validation,
ripple propagation, independent per-material inventory depletion, stockout prediction,
production-unit feasibility checks, and intervention-window calculation.
"""

from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Optional

import networkx as nx

from backend.app.domain.recovery.shortage import (
    ShortageCalculationError,
    resolve_material_inventory_availability,
)
from backend.app.domain.simulation.intervention import (
    DEFAULT_AT_RISK_THRESHOLD_HOURS,
    calculate_intervention_window,
    evaluate_multi_part_and_order_interventions,
)
from backend.app.domain.simulation.inventory import simulate_inventory_depletion
from backend.app.domain.simulation.production import evaluate_production_unit_feasibility
from backend.app.domain.simulation.ripple import propagate_ripple_effect
from backend.app.domain.simulation.stockout import (
    predict_multi_part_stockouts,
    predict_stockout_and_orders,
)
from backend.app.models.disruption import DisruptionEvent
from backend.app.models.impact import RippleImpactSummary
from backend.app.models.inventory import InventoryDepletionTimeline
from backend.app.models.stockout import StockoutPredictionResult


def _parse_optional_number(raw: Any, field_name: str, part_id: str) -> tuple[Optional[float], Optional[str]]:
    if raw is None:
        return None, None
    if isinstance(raw, bool):
        return None, f"Invalid boolean {field_name} for {part_id}"
    try:
        numeric = float(raw)
    except (TypeError, ValueError):
        return None, f"Non-numeric {field_name} ({raw!r}) for {part_id}"
    if not math.isfinite(numeric) or numeric < 0.0:
        return None, f"Invalid negative or non-finite {field_name} ({numeric!r}) for {part_id}"
    return numeric, None


def _extract_parts_for_supplier(
    scenario: Dict[str, Any],
    graph: nx.DiGraph,
    supplier_id: str,
) -> List[Dict[str, Any]]:
    """Return every BOM part downstream of *supplier_id* with exact availability and consumption."""
    nodes_section = scenario.get("nodes", {})
    parts_by_id: Dict[str, Dict[str, Any]] = {}
    for part in nodes_section.get("parts", []):
        pid = str(part.get("id") or part.get("part_id") or "").strip()
        if pid:
            parts_by_id[pid] = part

    wh_records_by_material: Dict[str, List[Dict[str, Any]]] = {}
    for rec in scenario.get("inventory", []):
        if not isinstance(rec, dict):
            continue
        mat_code = str(rec.get("material_code") or rec.get("material_id") or "").strip()
        if mat_code:
            wh_records_by_material.setdefault(mat_code, []).append(rec)

    result: List[Dict[str, Any]] = []
    seen_parts: set[str] = set()
    for successor in graph.successors(supplier_id):
        if successor in seen_parts:
            continue
        node_data = graph.nodes.get(successor, {})
        raw_kind = (
            node_data.get("kind")
            or node_data.get("type")
            or node_data.get("tier")
            or ""
        )
        if str(raw_kind).strip().upper() in ("PART", "PARTS", "BOM_PART") or successor.startswith(("PART-", "P-")):
            seen_parts.add(successor)
            ds_part = parts_by_id.get(successor, node_data)
            mat_wh_records = wh_records_by_material.get(successor)

            inv_error: Optional[str] = None
            available_stock: Optional[float] = None
            inventory_source = "none"
            inventory_status = "MISSING_INVENTORY"
            inv_assumptions: list[str] = []
            try:
                part_dict = ds_part if isinstance(ds_part, dict) else None
                use_pg_material_fallback = False
                if part_dict is not None and not mat_wh_records:
                    raw_src = part_dict.get("inventory_source")
                    if raw_src == "postgresql_material_fallback":
                        # Check that initial_stock_units matches GraphDataService baseline (not mutated to override DB)
                        avail_attr = part_dict.get("available_stock_units")
                        init_attr = part_dict.get("initial_stock_units")
                        if avail_attr is None or init_attr is None or avail_attr == init_attr:
                            use_pg_material_fallback = True
                    elif (
                        raw_src is None
                        and isinstance(scenario.get("metadata"), dict)
                        and scenario["metadata"].get("source_of_truth") == "postgresql"
                    ):
                        use_pg_material_fallback = True

                availability = resolve_material_inventory_availability(
                    successor,
                    warehouse_records=mat_wh_records,
                    material_stock=part_dict if use_pg_material_fallback else None,
                    scenario_part=None if use_pg_material_fallback else part_dict,
                )
                available_stock = availability.available_qty
                inventory_source = availability.inventory_source
                inventory_status = availability.status
                inv_assumptions = list(availability.assumptions)
            except ShortageCalculationError as exc:
                inv_error = str(exc)
                inventory_status = "INVALID_DATA"

            consumption_error: Optional[str] = None
            hourly_consumption: Optional[float] = None
            raw_hourly = ds_part.get("hourly_consumption_units") if isinstance(ds_part, dict) else None
            raw_daily = ds_part.get("daily_consumption") if isinstance(ds_part, dict) else None
            if raw_hourly is not None:
                hourly_consumption, consumption_error = _parse_optional_number(
                    raw_hourly, "hourly_consumption_units", successor
                )
            elif raw_daily is not None:
                daily_val, consumption_error = _parse_optional_number(
                    raw_daily, "daily_consumption", successor
                )
                if daily_val is not None:
                    hourly_consumption = daily_val / 24.0

            result.append(
                {
                    "part_id": successor,
                    "initial_stock": available_stock,
                    "hourly_consumption": hourly_consumption,
                    "inventory_source": inventory_source,
                    "inventory_status": inventory_status,
                    "inventory_error": inv_error,
                    "consumption_error": consumption_error,
                    "assumptions": inv_assumptions,
                }
            )

    return result


def _find_critical_part(
    parts: List[Dict[str, Any]],
    delay_hours: float,  # kept for signature compatibility
) -> Optional[Dict[str, Any]]:
    """Select the primary bottleneck part (minimum runway hours)."""
    del delay_hours
    best: Optional[Dict[str, Any]] = None
    best_hours: float = float("inf")

    for p in parts:
        consumption = p.get("hourly_consumption")
        stock = p.get("initial_stock")
        if stock is None or consumption is None or consumption <= 0.0:
            continue
        hours_to_zero = stock / consumption
        if hours_to_zero < best_hours:
            best_hours = hours_to_zero
            best = p

    return best


def _extract_order_deadlines(
    scenario: Dict[str, Any],
    affected_order_ids: List[str],
) -> Dict[str, float]:
    """Build {order_id: delivery_deadline_hours} from the dataset."""
    orders_by_id: Dict[str, Dict[str, Any]] = {}
    nodes_section = scenario.get("nodes", {})
    for order in nodes_section.get("orders", []):
        oid = str(order.get("id") or order.get("order_id") or "").strip()
        if oid:
            orders_by_id[oid] = order

    deadlines: Dict[str, float] = {}
    for oid in affected_order_ids:
        order = orders_by_id.get(oid, {})
        deadline = order.get("delivery_deadline_hours")
        if deadline is not None:
            deadlines[oid] = float(deadline)

    return deadlines


def _extract_affected_product_quantities(
    scenario: Dict[str, Any],
    affected_order_ids: List[str],
) -> Dict[str, float]:
    """Aggregate downstream finished-product quantities across affected orders."""
    nodes_section = scenario.get("nodes", {})
    edges_section = scenario.get("edges", {})

    product_by_order: Dict[str, str] = {}
    for edge in edges_section.get("fulfills", []):
        oid = str(edge.get("to_order") or edge.get("target") or "").strip()
        pid = str(edge.get("from_product") or edge.get("source") or "").strip()
        if oid and pid and oid not in product_by_order:
            product_by_order[oid] = pid

    orders_by_id: Dict[str, Dict[str, Any]] = {}
    for order in nodes_section.get("orders", []):
        oid = str(order.get("id") or order.get("order_id") or "").strip()
        if oid:
            orders_by_id[oid] = order

    req_products: Dict[str, float] = {}
    for oid in affected_order_ids:
        order = orders_by_id.get(oid)
        if not order:
            continue
        lines = order.get("lines")
        if isinstance(lines, list) and lines:
            for line in lines:
                pid = str(line.get("product_id") or "").strip()
                qty = line.get("quantity")
                if pid and qty is not None and not isinstance(qty, bool):
                    req_products[pid] = req_products.get(pid, 0.0) + max(0.0, float(qty))
        else:
            pid = str(order.get("product_id") or product_by_order.get(oid) or "").strip()
            qty = order.get("quantity")
            if pid and qty is not None and not isinstance(qty, bool):
                req_products[pid] = req_products.get(pid, 0.0) + max(0.0, float(qty))

    return req_products


def _get_recovery_lead_time(
    scenario: Dict[str, Any],
    supplier_id: str,
    explicit_recovery_lead_time_hours: Optional[float] = None,
) -> tuple[Optional[float], str]:
    """Resolve effective recovery lead time using explicit None checks (never silently substituting 5.0)."""
    if explicit_recovery_lead_time_hours is not None:
        val = float(explicit_recovery_lead_time_hours)
        if not math.isfinite(val) or val < 0.0:
            raise ValueError("recovery_lead_time_hours must be finite and non-negative")
        return val, "explicit_request"

    nodes_section = scenario.get("nodes", {})
    for sup in nodes_section.get("suppliers", []):
        sid = str(sup.get("id") or sup.get("supplier_id") or "").strip()
        if sid == supplier_id:
            raw_lead = sup.get("recovery_lead_time_hours")
            if raw_lead is not None and not isinstance(raw_lead, bool):
                val = float(raw_lead)
                if not math.isfinite(val) or val < 0.0:
                    raise ValueError(
                        f"Supplier '{supplier_id}' has invalid recovery_lead_time_hours={raw_lead!r}"
                    )
                return val, "supplier_metadata"
            return None, "missing"

    return None, "missing"


def run_disruption_simulation(
    event: DisruptionEvent,
    graph: nx.DiGraph,
    scenario: Dict[str, Any],
    *,
    simulation_horizon_hours: int | None = None,
    recovery_lead_time_hours: float | None = None,
    current_hour: float = 0.0,
    production_duration_hours: float | None = None,
    at_risk_threshold_hours: float = DEFAULT_AT_RISK_THRESHOLD_HOURS,
) -> Dict[str, Any]:
    """Execute the complete multi-part disruption simulation pipeline.

    Stages
    ------
    1. **Ripple propagation** — BFS downstream using ``collections.deque`` ($O(V + E)$)
    2. **Multi-part inventory depletion** — independent exact-timing & hourly timelines per part
    3. **Stockout prediction** — per-part & aggregated customer order breach detection
    4. **Production-unit feasibility** — active status, compatibility, and capacity evaluation
    5. **Intervention window & assembly** — Stage 4 per-material/per-order windows & ΔT summary
    """
    t_pipeline_start = time.perf_counter_ns()
    if isinstance(current_hour, bool) or not math.isfinite(float(current_hour)) or float(current_hour) < 0.0:
        raise ValueError(f"current_hour must be finite and non-negative, got {current_hour!r}")
    t_current_hour = float(current_hour)

    sim_config = scenario.get("simulation", {})
    if simulation_horizon_hours is None:
        raw_horizon = sim_config.get("simulation_horizon_hours")
        simulation_horizon_hours = int(raw_horizon if raw_horizon is not None else 72)

    # Stage 1: Ripple propagation
    t0 = time.perf_counter_ns()
    impact: RippleImpactSummary = propagate_ripple_effect(graph, event)
    t_ripple_ns = time.perf_counter_ns() - t0

    # Resolve effective recovery lead time ONCE before Stage 2 so all parts use identical lead time
    resolved_lead_time, lead_time_source = _get_recovery_lead_time(
        scenario,
        event.supplier_id,
        explicit_recovery_lead_time_hours=recovery_lead_time_hours,
    )

    # Stage 2: Independent Multi-Part Inventory Depletion
    t0 = time.perf_counter_ns()
    affected_parts_data = _extract_parts_for_supplier(
        scenario, graph, event.supplier_id
    )

    part_depletions: List[InventoryDepletionTimeline] = []
    invalid_part_entries: Dict[str, Dict[str, Any]] = {}

    for part_meta in affected_parts_data:
        pid = part_meta["part_id"]
        inv_err = part_meta.get("inventory_error")
        cons_err = part_meta.get("consumption_error")
        if inv_err or cons_err:
            invalid_reasons = [msg for msg in (inv_err, cons_err) if msg]
            tl = InventoryDepletionTimeline(
                part_id=pid,
                initial_stock=part_meta.get("initial_stock"),
                hourly_consumption=part_meta.get("hourly_consumption"),
                delay_hours=float(event.delay_duration_hours),
                timeline=[],
                stockout_hour=None,
                exact_stockout_hour=None,
                estimated_depletion_hour=None,
                recovery_lead_time_hours=resolved_lead_time,
                resupply_hour=None,
                inventory_source=part_meta.get("inventory_source"),
                status="INVALID_DATA",
                assumptions=invalid_reasons,
            )
            invalid_part_entries[pid] = part_meta
        else:
            tl = simulate_inventory_depletion(
                part_id=pid,
                initial_stock=part_meta.get("initial_stock"),
                hourly_consumption=part_meta.get("hourly_consumption"),
                delay_duration_hours=event.delay_duration_hours,
                simulation_horizon_hours=simulation_horizon_hours,
                recovery_lead_time_hours=resolved_lead_time,
                inventory_source=part_meta.get("inventory_source"),
            )
            if part_meta.get("assumptions"):
                tl = tl.model_copy(
                    update={"assumptions": list(part_meta["assumptions"]) + list(tl.assumptions)}
                )
        part_depletions.append(tl)

    t_inventory_ns = time.perf_counter_ns() - t0

    # Stage 3: Per-Part Stockout Prediction & Aggregated Breached Orders
    t0 = time.perf_counter_ns()
    order_deadlines = _extract_order_deadlines(scenario, impact.affected_orders)
    part_downstream_orders_map = {
        tl.part_id: nx.descendants(graph, tl.part_id)
        for tl in part_depletions
        if tl.part_id in graph
    }
    per_part_stockouts, aggregated_breached = predict_multi_part_stockouts(
        depletions=part_depletions,
        impact=impact,
        order_deadlines=order_deadlines,
        recovery_lead_time_hours=resolved_lead_time,
        part_downstream_orders_map=part_downstream_orders_map,
    )

    # Identify earliest-stockout primary depletion (critical_part) for top-level compatibility
    stocked_out_depletions = [
        tl
        for tl in part_depletions
        if tl.status == "STOCKOUT"
        and (tl.exact_stockout_hour is not None or tl.stockout_hour is not None)
    ]
    primary_depletion: Optional[InventoryDepletionTimeline] = None
    if stocked_out_depletions:
        primary_depletion = min(
            stocked_out_depletions,
            key=lambda tl: (
                tl.exact_stockout_hour
                if tl.exact_stockout_hour is not None
                else float(tl.stockout_hour or 0.0),
                tl.part_id,
            ),
        )
    elif part_depletions:
        with_est = [tl for tl in part_depletions if tl.estimated_depletion_hour is not None]
        primary_depletion = (
            min(with_est, key=lambda tl: (float(tl.estimated_depletion_hour or 0.0), tl.part_id))
            if with_est
            else part_depletions[0]
        )

    critical_part_meta: Optional[Dict[str, Any]] = None
    if primary_depletion is not None:
        matched_meta = next(
            (p for p in affected_parts_data if p["part_id"] == primary_depletion.part_id),
            None,
        )
        critical_part_meta = {
            "part_id": primary_depletion.part_id,
            "initial_stock": primary_depletion.initial_stock,
            "hourly_consumption": primary_depletion.hourly_consumption,
            "inventory_source": (
                matched_meta.get("inventory_source") if matched_meta else primary_depletion.inventory_source
            ),
            "inventory_status": (
                matched_meta.get("inventory_status") if matched_meta else primary_depletion.status
            ),
        }
        depletion = primary_depletion
        primary_stockout = per_part_stockouts.get(
            primary_depletion.part_id,
            predict_stockout_and_orders(
                depletion=depletion,
                impact=impact,
                order_deadlines=order_deadlines,
                recovery_lead_time_hours=resolved_lead_time,
                part_downstream_orders=part_downstream_orders_map.get(primary_depletion.part_id),
            ),
        )
        # Preserve primary stockout hour/part_id while ensuring breached_orders includes all failing orders across parts
        stockout = StockoutPredictionResult(
            part_id=primary_stockout.part_id,
            stockout_hour=primary_stockout.stockout_hour,
            no_stockout=(len(stocked_out_depletions) == 0),
            breached_orders=aggregated_breached if aggregated_breached else primary_stockout.breached_orders,
            total_breached=(
                len(aggregated_breached) if aggregated_breached else primary_stockout.total_breached
            ),
        )
    else:
        depletion = InventoryDepletionTimeline(
            part_id="NONE",
            initial_stock=0.0,
            hourly_consumption=0.0,
            delay_hours=float(event.delay_duration_hours),
            timeline=[],
            stockout_hour=None,
            exact_stockout_hour=None,
            estimated_depletion_hour=None,
            recovery_lead_time_hours=resolved_lead_time,
            resupply_hour=None,
            status="NO_AFFECTED_PARTS",
        )
        stockout = StockoutPredictionResult(
            part_id="NONE",
            stockout_hour=None,
            no_stockout=True,
            breached_orders=[],
            total_breached=0,
        )
    t_stockout_ns = time.perf_counter_ns() - t0

    # Stage 4: Legacy ΔT summary using real current_hour + Stage 4 per-material/per-order analysis
    t0 = time.perf_counter_ns()
    if resolved_lead_time is None:
        intervention: Dict[str, Any] = {
            "stockout_hour": stockout.stockout_hour,
            "current_hour": t_current_hour,
            "recovery_lead_time_hours": None,
            "delta_t_hours": None,
            "is_feasible": None,
            "status": "MISSING_RECOVERY_LEAD_TIME",
            "affected_order_ids": [o.order_id for o in stockout.breached_orders],
            "message": "Recovery lead time is missing; intervention window cannot be calculated.",
        }
    else:
        intervention_res = calculate_intervention_window(
            stockout_result=stockout,
            current_hour=t_current_hour,
            recovery_lead_time_hours=resolved_lead_time,
        )
        intervention = (
            intervention_res.model_dump()
            if hasattr(intervention_res, "model_dump")
            else dict(intervention_res)
        )
    t_intervention_ns = time.perf_counter_ns() - t0

    # Production-unit feasibility check
    required_product_quantities = _extract_affected_product_quantities(
        scenario, impact.affected_orders
    )
    prod_window_raw = sim_config.get("production_window_hours")
    prod_window_hours = (
        float(prod_window_raw)
        if prod_window_raw is not None
        else (max(order_deadlines.values()) if order_deadlines else None)
    )
    production_unit_feasibility = evaluate_production_unit_feasibility(
        scenario.get("production_units") or [],
        required_product_quantities=required_product_quantities,
        available_hours=prod_window_hours,
        unit_assignments=scenario.get("production_unit_assignments") or [],
    )

    # Assemble structured per-material & aggregate outputs
    material_impacts: List[Dict[str, Any]] = []
    for tl in part_depletions:
        pred = per_part_stockouts.get(tl.part_id)
        breached_ids = [o.order_id for o in pred.breached_orders] if pred else []
        material_impacts.append(
            {
                "part_id": tl.part_id,
                "initial_stock": tl.initial_stock,
                "available_inventory": tl.initial_stock,
                "hourly_consumption": tl.hourly_consumption,
                "delay_hours": tl.delay_hours,
                "recovery_lead_time_hours": tl.recovery_lead_time_hours,
                "lead_time_source": lead_time_source,
                "resupply_hour": tl.resupply_hour,
                "stockout_hour": (
                    tl.exact_stockout_hour if tl.exact_stockout_hour is not None else tl.stockout_hour
                ),
                "exact_stockout_hour": tl.exact_stockout_hour,
                "estimated_depletion_hour": tl.estimated_depletion_hour,
                "inventory_source": tl.inventory_source,
                "status": tl.status,
                "breached_order_ids": breached_ids,
                "timeline": [pt.model_dump() for pt in tl.timeline],
                "assumptions": list(tl.assumptions),
            }
        )

    materials_with_stockout = [m["part_id"] for m in material_impacts if m["status"] == "STOCKOUT"]
    materials_without_stockout = [
        m["part_id"] for m in material_impacts if m["status"] in ("NO_STOCKOUT", "NO_CONSUMPTION")
    ]
    materials_insufficient = [
        m["part_id"]
        for m in material_impacts
        if m["status"]
        in (
            "MISSING_INVENTORY",
            "MISSING_CONSUMPTION",
            "MISSING_RECOVERY_LEAD_TIME",
            "INVALID_DATA",
        )
    ]
    stockout_times = [
        float(m["exact_stockout_hour"])
        for m in material_impacts
        if m["status"] == "STOCKOUT" and m["exact_stockout_hour"] is not None
    ]
    earliest_stockout = min(stockout_times) if stockout_times else None
    if materials_with_stockout:
        overall_sim_status = "STOCKOUT_DETECTED"
    elif materials_insufficient:
        overall_sim_status = "INSUFFICIENT_DATA"
    else:
        overall_sim_status = "NO_STOCKOUT"

    aggregate_impact: Dict[str, Any] = {
        "affected_materials_count": len(material_impacts),
        "simulated_material_ids": [m["part_id"] for m in material_impacts],
        "earliest_stockout_hour": earliest_stockout,
        "critical_part_id": primary_depletion.part_id if primary_depletion is not None else None,
        "materials_with_stockout": materials_with_stockout,
        "materials_without_stockout": materials_without_stockout,
        "materials_with_insufficient_data": materials_insufficient,
        "total_breached_orders": len(stockout.breached_orders),
        "breached_order_ids": [o.order_id for o in stockout.breached_orders],
        "recovery_lead_time_hours": resolved_lead_time,
        "lead_time_source": lead_time_source,
        "overall_status": overall_sim_status,
    }

    material_intervention_windows, order_intervention_windows, intervention_summary = (
        evaluate_multi_part_and_order_interventions(
            scenario=scenario,
            material_impacts=material_impacts,
            disrupted_supplier_id=event.supplier_id,
            affected_order_ids=impact.affected_orders,
            current_hour=t_current_hour,
            explicit_production_duration_hours=production_duration_hours,
            at_risk_threshold_hours=at_risk_threshold_hours,
        )
    )

    t_pipeline_total_ns = time.perf_counter_ns() - t_pipeline_start
    t_pipeline_ms = round(t_pipeline_total_ns / 1_000_000, 4)

    depletion_data = depletion.model_dump()

    return {
        "status": "success",
        "current_hour": t_current_hour,
        "event": event.model_dump(),
        "impact": impact.model_dump(),
        "depletion": depletion_data,
        "depletion_timeline": depletion_data.get("timeline", []),
        "stockout": stockout.model_dump(),
        "intervention": intervention,
        "material_intervention_windows": material_intervention_windows,
        "order_intervention_windows": order_intervention_windows,
        "intervention_summary": intervention_summary,
        "critical_part": critical_part_meta,
        "recovery_lead_time_hours": resolved_lead_time,
        "material_impacts": material_impacts,
        "aggregate_impact": aggregate_impact,
        "production_unit_feasibility": production_unit_feasibility,
        "timing": {
            "ripple_ns": t_ripple_ns,
            "ripple_ms": round(t_ripple_ns / 1_000_000, 4),
            "inventory_ns": t_inventory_ns,
            "inventory_ms": round(t_inventory_ns / 1_000_000, 4),
            "stockout_ns": t_stockout_ns,
            "stockout_ms": round(t_stockout_ns / 1_000_000, 4),
            "intervention_ns": t_intervention_ns,
            "intervention_ms": round(t_intervention_ns / 1_000_000, 4),
            "pipeline_total_ns": t_pipeline_total_ns,
            "pipeline_total_ms": t_pipeline_ms,
        },
        "pipeline_elapsed_ms": t_pipeline_ms,
        "execution_time_ms": t_pipeline_ms,
        "under_25ms": t_pipeline_ms < 25.0,
    }


__all__ = ["run_disruption_simulation"]
