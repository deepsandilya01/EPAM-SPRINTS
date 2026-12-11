"""
Project: RE:Flow
Sprint: 3
File: backend/app/services/recovery_service.py

Primary Owner: Ansh
Role: Backend API Development & Service Orchestration Lead

Purpose:
Service orchestration layer connecting:
  - SimulationService (Sprint 2 stockout & breached orders context)
  - GraphService (active NetworkX supply chain topology)
  - recovery.engine.RecoveryEngine (Mishti's OR-Tools candidate generator)
  - Optional recovery.feasibility (Kanak) & recovery.ranking (Sonal) modules
Supports plan storage & comparison retrieval for /api/recovery/* endpoints.
"""

from __future__ import annotations

import importlib
import logging
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.app.models.recovery import (
    RecoveryLever,
    RecoveryOption,
    RecoveryOrder,
    RecoveryRequest,
    RecoveryResult,
    RecoveryStatus,
    RejectedCandidate,
    SupplierOption,
)
from backend.app.schemas.recovery import (
    RankedRecoveryOptionSchema,
    RecoveryCompareResponseSchema,
    RecoveryPlanResponseSchema,
    RecoveryRecommendRequest,
)
from backend.app.services.graph_service import GraphService, service_instance
from backend.app.services.simulation_service import SimulationService, simulation_service

logger = logging.getLogger(__name__)

_RECOVERY_LOCK = threading.RLock()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fallback_allocate_orders(
    orders: List[RecoveryOrder],
    capacity_units: int,
) -> Dict[str, Any]:
    """Deterministic knapsack fallback used only if ortools is unavailable locally."""
    if not orders or capacity_units <= 0:
        return {"selected_orders": [], "solver_status": "NOT_SOLVED", "objective_value": 0}

    ordered = sorted(
        orders,
        key=lambda o: (-o.priority, o.deadline_hours, o.required_quantity, o.order_id),
    )
    selected: List[RecoveryOrder] = []
    remaining = capacity_units
    for order in ordered:
        if order.required_quantity <= remaining:
            selected.append(order)
            remaining -= order.required_quantity

    return {
        "selected_orders": selected,
        "solver_status": "OPTIMAL" if selected else "INFEASIBLE",
        "objective_value": sum(o.priority for o in selected),
    }


def _generate_with_fallback(engine_req: RecoveryRequest) -> RecoveryResult:
    """Invoke Mishti's RecoveryEngine, falling back only if ortools is missing in runtime."""
    try:
        from backend.app.recovery.engine import RecoveryEngine

        return RecoveryEngine().generate_options(engine_req)
    except ModuleNotFoundError as exc:
        if "ortools" not in str(exc):
            raise
        logger.warning(
            "ortools is not installed in the active Python environment; using deterministic fallback allocator."
        )
        return _run_pure_python_engine(engine_req)


def _run_pure_python_engine(request: RecoveryRequest) -> RecoveryResult:
    """Mirror RecoveryEngine rules using pure-Python allocation when ortools wheel is absent."""
    if not request.affected_orders or not request.supplier_options:
        return RecoveryResult(
            disruption_id=request.disruption_id,
            part_id=request.part_id,
            status=RecoveryStatus.INSUFFICIENT_DATA,
            message="Affected orders and supplier options are required. No recommendation was generated.",
        )

    total_requested = sum(o.required_quantity for o in request.affected_orders)
    options: List[RecoveryOption] = []
    rejected: List[RejectedCandidate] = []

    for supplier in request.supplier_options:
        if request.current_supplier_id and supplier.supplier_id == request.current_supplier_id:
            continue

        modes = [
            {
                "mode": "STANDARD",
                "lead_time": supplier.lead_time_hours,
                "unit_cost": supplier.unit_cost,
            }
        ]
        if (
            supplier.express_available
            and supplier.express_lead_time_hours is not None
            and supplier.express_unit_cost is not None
        ):
            modes.append(
                {
                    "mode": "EXPRESS",
                    "lead_time": supplier.express_lead_time_hours,
                    "unit_cost": supplier.express_unit_cost,
                }
            )

        for transport in modes:
            mode = str(transport["mode"])
            lead_time = float(transport["lead_time"])
            unit_cost = float(transport["unit_cost"])
            arrival_hour = request.current_hour + lead_time
            reason_codes: List[str] = []

            if supplier.available_quantity <= 0:
                reason_codes.append("NO_AVAILABLE_STOCK")
            if supplier.capacity_units <= 0:
                reason_codes.append("NO_SUPPLIER_CAPACITY")
            if request.stockout_hour is not None and arrival_hour > request.stockout_hour:
                reason_codes.append("ARRIVAL_AFTER_STOCKOUT")

            if reason_codes:
                rejected.append(
                    RejectedCandidate(
                        supplier_id=supplier.supplier_id,
                        transport_mode=mode,
                        reason_codes=reason_codes,
                        message="Candidate failed a feasibility check.",
                    )
                )
                continue

            eligible_orders = [
                order for order in request.affected_orders if arrival_hour <= order.deadline_hours
            ]
            if not eligible_orders:
                rejected.append(
                    RejectedCandidate(
                        supplier_id=supplier.supplier_id,
                        transport_mode=mode,
                        reason_codes=["DEADLINE_CONSTRAINT"],
                        message="Arrival time exceeds all affected order deadlines.",
                    )
                )
                continue

            usable_capacity = min(supplier.available_quantity, supplier.capacity_units)
            allocation = _fallback_allocate_orders(eligible_orders, usable_capacity)
            selected_orders: List[RecoveryOrder] = allocation["selected_orders"]
            if not selected_orders:
                rejected.append(
                    RejectedCandidate(
                        supplier_id=supplier.supplier_id,
                        transport_mode=mode,
                        reason_codes=["INSUFFICIENT_CAPACITY"],
                        message="Available capacity cannot fulfil any eligible order completely.",
                    )
                )
                continue

            fulfilled_ids = [o.order_id for o in selected_orders]
            fulfilled_qty = sum(o.required_quantity for o in selected_orders)
            at_risk_ids = [o.order_id for o in request.affected_orders if o.order_id not in fulfilled_ids]
            total_cost = round(fulfilled_qty * unit_cost, 2)

            levers = [RecoveryLever.ALTERNATE_SOURCING, RecoveryLever.ORDER_PRIORITIZATION]
            if mode == "EXPRESS":
                levers.append(RecoveryLever.EXPRESS_FREIGHT)

            options.append(
                RecoveryOption(
                    option_id=f"{supplier.supplier_id}-{mode}",
                    supplier_id=supplier.supplier_id,
                    transport_mode=mode,
                    levers=levers,
                    feasible=True,
                    status="FEASIBLE" if not at_risk_ids else "FEASIBLE_PARTIAL",
                    solver_status=allocation["solver_status"],
                    expected_arrival_hour=round(arrival_hour, 2),
                    units_requested=total_requested,
                    units_fulfilled=fulfilled_qty,
                    total_cost=total_cost,
                    fulfilled_order_ids=fulfilled_ids,
                    at_risk_order_ids=at_risk_ids,
                    reason_codes=["CAPACITY_LIMITED"] if at_risk_ids else [],
                    rationale=[
                        f"{supplier.supplier_id} is the alternate supplier.",
                        f"{mode} transport lead time is {lead_time} hours.",
                        f"{fulfilled_qty} of {total_requested} requested units can be allocated.",
                    ],
                )
            )

    if options:
        return RecoveryResult(
            disruption_id=request.disruption_id,
            part_id=request.part_id,
            status=RecoveryStatus.SUCCESS,
            options=options,
            rejected_candidates=rejected,
            message=f"Generated {len(options)} feasible recovery option(s). Options are ready for comparison and ranking.",
        )

    final_status = RecoveryStatus.NO_FEASIBLE_SOLUTION if rejected else RecoveryStatus.INSUFFICIENT_DATA
    return RecoveryResult(
        disruption_id=request.disruption_id,
        part_id=request.part_id,
        status=final_status,
        options=[],
        rejected_candidates=rejected,
        message="No feasible recovery option was found. Review supplier, capacity, stock and deadline data.",
    )


class RecoveryService:
    """High-level service coordinating simulation lookup, recovery generation, ranking, and plan storage."""

    def __init__(
        self,
        sim_svc: SimulationService | None = None,
        graph_svc: GraphService | None = None,
    ) -> None:
        self._sim_service = sim_svc or simulation_service
        self._graph_service = graph_svc or service_instance
        self._plans: Dict[str, RecoveryPlanResponseSchema] = {}

    def recommend(self, payload: RecoveryRecommendRequest) -> RecoveryPlanResponseSchema:
        """Generate, validate, rank, and store a recovery plan."""
        t_start = time.perf_counter_ns()
        disruption_id = payload.disruption_id or f"EVT-{uuid.uuid4().hex[:8].upper()}"
        plan_id = f"REC-{uuid.uuid4().hex[:8].upper()}"

        sim_summary: Optional[Dict[str, Any]] = None
        part_id = payload.part_id
        stockout_hour = payload.stockout_hour
        current_supplier_id = payload.current_supplier_id
        affected_orders = list(payload.affected_orders)
        supplier_options = list(payload.supplier_options)

        # Resolve disruption context automatically when supplier_id is supplied without explicit orders/options
        if current_supplier_id and (not affected_orders or not supplier_options or part_id is None):
            sim_result = self._sim_service.simulate_from_params(
                supplier_id=current_supplier_id,
                delay_duration_hours=payload.delay_duration_hours,
                description=f"Recovery analysis for disruption {disruption_id}",
            )
            critical_part = sim_result.get("critical_part") or {}
            stockout_block = sim_result.get("stockout") or {}
            impact_block = sim_result.get("impact") or {}

            if part_id is None:
                part_id = critical_part.get("part_id") or stockout_block.get("part_id") or "UNKNOWN_PART"
            if stockout_hour is None:
                stockout_hour = stockout_block.get("stockout_hour")

            breached_raw = stockout_block.get("breached_orders") or []
            breached_ids = [
                str(b.get("order_id")) if isinstance(b, dict) else str(b)
                for b in breached_raw
                if (not isinstance(b, dict) or b.get("order_id"))
            ]

            sim_summary = {
                "supplier_id": current_supplier_id,
                "delay_duration_hours": payload.delay_duration_hours,
                "critical_part_id": part_id,
                "stockout_hour": stockout_hour,
                "breached_order_ids": breached_ids,
                "affected_orders": impact_block.get("affected_orders", []),
                "intervention_window_hours": (sim_result.get("intervention") or {}).get("delta_t"),
            }

            if not affected_orders:
                affected_orders = self._extract_orders_from_scenario(
                    order_ids=breached_ids or impact_block.get("affected_orders") or []
                )
            if not supplier_options:
                supplier_options = self._extract_supplier_options_from_scenario(
                    excluded_supplier_id=current_supplier_id,
                    part_id=part_id,
                )

        part_id = part_id or "UNKNOWN_PART"

        engine_request = RecoveryRequest(
            disruption_id=disruption_id,
            part_id=part_id,
            current_supplier_id=current_supplier_id,
            current_hour=payload.current_hour,
            stockout_hour=stockout_hour,
            affected_orders=affected_orders,
            supplier_options=supplier_options,
        )

        raw_result = _generate_with_fallback(engine_request)

        # Rank feasible options (delegates to Sonal's module if present)
        ranked_options = self._rank_options(
            options=raw_result.options,
            current_hour=payload.current_hour,
            cost_weight=payload.cost_weight,
            delay_weight=payload.delay_weight,
            top_k=payload.top_k,
        )

        elapsed_ms = round((time.perf_counter_ns() - t_start) / 1_000_000, 4)
        created_at = _utc_now_iso()
        recommended_id = ranked_options[0].option_id if ranked_options else None

        plan = RecoveryPlanResponseSchema(
            plan_id=plan_id,
            disruption_id=raw_result.disruption_id,
            part_id=raw_result.part_id,
            current_supplier_id=current_supplier_id,
            stockout_hour=stockout_hour,
            status=raw_result.status,
            recommended_option_id=recommended_id,
            total_feasible_options=len(raw_result.options),
            options=ranked_options,
            rejected_candidates=raw_result.rejected_candidates,
            simulation_summary=sim_summary,
            execution_time_ms=elapsed_ms,
            created_at=created_at,
            message=raw_result.message,
        )

        with _RECOVERY_LOCK:
            self._plans[plan_id] = plan

        return plan

    def get_plan(self, plan_id: str) -> Optional[RecoveryPlanResponseSchema]:
        """Retrieve a previously generated recovery plan by ID."""
        with _RECOVERY_LOCK:
            return self._plans.get(plan_id)

    def compare_plan(self, plan_id: str) -> Optional[RecoveryCompareResponseSchema]:
        """Return structured cost vs. delay comparison metrics for a stored plan."""
        plan = self.get_plan(plan_id)
        if plan is None:
            return None

        if plan.options:
            costs = [opt.total_cost for opt in plan.options]
            arrivals = [opt.expected_arrival_hour for opt in plan.options]
            cost_range = {"min": min(costs), "max": max(costs)}
            arrival_range = {"min": min(arrivals), "max": max(arrivals)}
        else:
            cost_range = {"min": 0.0, "max": 0.0}
            arrival_range = {"min": 0.0, "max": 0.0}

        return RecoveryCompareResponseSchema(
            plan_id=plan.plan_id,
            disruption_id=plan.disruption_id,
            part_id=plan.part_id,
            status=plan.status,
            recommended_option_id=plan.recommended_option_id,
            cost_range=cost_range,
            arrival_range_hours=arrival_range,
            options=plan.options,
            rejected_candidates=plan.rejected_candidates,
        )

    # ── Helpers ──────────────────────────────────────────────────────

    def _extract_orders_from_scenario(self, order_ids: List[str]) -> List[RecoveryOrder]:
        scenario = self._sim_service.get_scenario()
        orders_by_id: Dict[str, Dict[str, Any]] = {}
        for item in scenario.get("nodes", {}).get("orders", []):
            oid = str(item.get("order_id") or item.get("id") or "")
            if oid:
                orders_by_id[oid] = item

        result: List[RecoveryOrder] = []
        for oid in order_ids:
            order = orders_by_id.get(oid)
            if not order:
                continue
            qty = int(order.get("quantity") or 1)
            deadline = float(order.get("delivery_deadline_hours") or 24.0)
            priority = 5 if deadline <= 16.0 else (4 if deadline <= 36.0 else 3)
            result.append(
                RecoveryOrder(
                    order_id=oid,
                    required_quantity=max(1, qty),
                    deadline_hours=max(0.0, deadline),
                    priority=int(order.get("priority", priority)),
                )
            )
        return result

    def _extract_supplier_options_from_scenario(
        self,
        *,
        excluded_supplier_id: str,
        part_id: str,
    ) -> List[SupplierOption]:
        scenario = self._sim_service.get_scenario()

        # Kanak's Sprint 3 schema stores recovery_options as {part_id: [options...]} dict;
        # also support flat list fixtures defensively.
        configured_options = scenario.get("recovery_options")
        raw_options: List[Dict[str, Any]] = []
        if isinstance(configured_options, dict):
            part_entries = configured_options.get(part_id) or []
            if isinstance(part_entries, list):
                raw_options = [entry for entry in part_entries if isinstance(entry, dict)]
        elif isinstance(configured_options, list):
            raw_options = [entry for entry in configured_options if isinstance(entry, dict)]

        results: List[SupplierOption] = []
        for opt in raw_options:
            if opt.get("part_id") and opt.get("part_id") != part_id:
                continue
            sid = str(opt.get("supplier_id") or "")
            if not sid or sid == excluded_supplier_id:
                continue
            results.append(SupplierOption(**opt))

        if results:
            return results

        # Otherwise derive authentic alternate candidates from dataset edges & supplier metadata
        edges = scenario.get("edges", {}).get("supplies", [])
        parts = {
            str(p.get("part_id") or p.get("id")): p
            for p in scenario.get("nodes", {}).get("parts", [])
        }
        part_meta = parts.get(part_id, {})
        base_stock = int(float(part_meta.get("initial_stock_units") or part_meta.get("stock_on_hand") or 0))

        for edge in edges:
            sup_id = str(edge.get("from_supplier") or edge.get("source") or "")
            to_part = str(edge.get("to_part") or edge.get("target") or "")
            if not sup_id or sup_id == excluded_supplier_id or to_part != part_id:
                continue
            cap = int(float(edge.get("max_capacity_units_per_day") or edge.get("capacity_units") or 100))
            lead = float(edge.get("lead_time_hours") or 24.0)
            unit_cost = float(edge.get("unit_cost") or 15.0)
            results.append(
                SupplierOption(
                    supplier_id=sup_id,
                    available_quantity=int(edge.get("available_quantity", max(cap, base_stock))),
                    capacity_units=cap,
                    lead_time_hours=lead,
                    unit_cost=unit_cost,
                    express_available=bool(edge.get("express_available", False)),
                    express_lead_time_hours=edge.get("express_lead_time_hours"),
                    express_unit_cost=edge.get("express_unit_cost"),
                )
            )
        return results

    def _rank_options(
        self,
        *,
        options: List[RecoveryOption],
        current_hour: float,
        cost_weight: float,
        delay_weight: float,
        top_k: int,
    ) -> List[RankedRecoveryOptionSchema]:
        feasible = [opt for opt in options if opt.feasible]
        if not feasible:
            return []

        total_w = cost_weight + delay_weight
        if total_w > 0:
            w_cost = cost_weight / total_w
            w_delay = 1.0 - w_cost
        else:
            w_cost = 0.5
            w_delay = 0.5

        # Delegate to Sonal's ranking module if available
        try:
            ranking_mod = importlib.import_module("backend.app.recovery.ranking")
            rank_fn = getattr(ranking_mod, "rank_recovery_options", None)
            if callable(rank_fn):
                opts_by_id = {opt.option_id: opt for opt in feasible}
                ranking_inputs = [
                    {
                        "option_id": opt.option_id,
                        "action_type": "+".join(lever.value for lever in opt.levers)
                        or opt.transport_mode,
                        "is_feasible": opt.feasible,
                        "feasibility_status": "FEASIBLE" if opt.feasible else "INFEASIBLE",
                        "estimated_cost": opt.total_cost,
                        "delivery_delay_hours": round(
                            max(0.0, opt.expected_arrival_hour - current_hour), 2
                        ),
                        "reason_codes": list(opt.reason_codes),
                    }
                    for opt in feasible
                ]
                delegated = rank_fn(
                    ranking_inputs,
                    weights={"cost": w_cost, "delay": w_delay},
                )
                if isinstance(delegated, list) and delegated:
                    ranked_items = sorted(
                        (
                            item
                            for item in delegated
                            if isinstance(item, dict) and item.get("rank") is not None
                        ),
                        key=lambda item: int(item["rank"]),
                    )
                    if ranked_items:
                        out: List[RankedRecoveryOptionSchema] = []
                        for item in ranked_items[:top_k]:
                            opt_id = str(item.get("option_id") or "")
                            source_opt = option_by_id.get(opt_id)
                            if source_opt is None:
                                continue
                            delay = round(
                                max(
                                    0.0,
                                    float(
                                        item.get(
                                            "delivery_delay_hours",
                                            source_opt.expected_arrival_hour - current_hour,
                                        )
                                    ),
                                ),
                                2,
                            )
                            req_units = max(1, int(source_opt.units_requested))
                            fulfill_rate = round(
                                min(1.0, float(source_opt.units_fulfilled) / req_units),
                                4,
                            )
                            final_score_raw = item.get("final_score")
                            final_score = (
                                float(final_score_raw)
                                if final_score_raw is not None
                                else None
                            )
                            penalty_score = (
                                round(max(0.0, 1.0 - (final_score / 100.0)), 4)
                                if final_score is not None
                                else round(int(item["rank"]) * 0.1, 4)
                            )
                            out.append(
                                RankedRecoveryOptionSchema(
                                    **source_opt.model_dump(),
                                    rank=int(item["rank"]),
                                    score=penalty_score,
                                    delivery_delay_hours=delay,
                                    fulfillment_rate=fulfill_rate,
                                    ranking_rationale=item.get("ranking_rationale"),
                                    cost_score=item.get("cost_score"),
                                    delay_score=item.get("delay_score"),
                                    final_score=final_score,
                                    ranking_status=item.get("ranking_status"),
                                    recommended=bool(
                                        item.get("recommended", int(item["rank"]) == 1)
                                    ),
                                )
                            )
                        if out:
                            return out
        except (ImportError, ValueError, TypeError, KeyError) as exc:
            logger.warning("Falling back to local recovery ranking due to: %s", exc)

        min_cost = min(o.total_cost for o in feasible)
        max_cost = max(o.total_cost for o in feasible)
        min_arr = min(o.expected_arrival_hour for o in feasible)
        max_arr = max(o.expected_arrival_hour for o in feasible)

        scored_entries: List[tuple[tuple[Any, ...], RecoveryOption, float, float, float]] = []
        for opt in feasible:
            cost_norm = (opt.total_cost - min_cost) / (max_cost - min_cost) if max_cost > min_cost else 0.0
            arr_norm = (opt.expected_arrival_hour - min_arr) / (max_arr - min_arr) if max_arr > min_arr else 0.0
            fulfill_rate = min(1.0, opt.units_fulfilled / max(1, opt.units_requested))
            # Reward higher fulfillment strongly, then weighted cost + arrival delay
            composite = round((1.0 - fulfill_rate) * 2.0 + w_cost * cost_norm + w_delay * arr_norm, 4)
            delay_hours = round(max(0.0, opt.expected_arrival_hour - current_hour), 2)
            sort_key = (composite, -fulfill_rate, delay_hours, opt.total_cost, opt.supplier_id, opt.transport_mode)
            scored_entries.append((sort_key, opt, composite, delay_hours, round(fulfill_rate, 4)))

        scored_entries.sort(key=lambda item: item[0])

        ranked: List[RankedRecoveryOptionSchema] = []
        for rank_idx, (_, opt, score, delay_hours, fulfill_rate) in enumerate(scored_entries[:top_k], start=1):
            rationale_summary = (
                f"Rank #{rank_idx}: {opt.supplier_id} ({opt.transport_mode}) fulfills "
                f"{opt.units_fulfilled}/{opt.units_requested} units in {delay_hours}h at cost {opt.total_cost:.2f}."
            )
            ranked.append(
                RankedRecoveryOptionSchema(
                    **opt.model_dump(),
                    rank=rank_idx,
                    score=score,
                    delivery_delay_hours=delay_hours,
                    fulfillment_rate=fulfill_rate,
                    ranking_rationale=rationale_summary,
                )
            )
        return ranked


recovery_service = RecoveryService()

__all__ = ["RecoveryService", "recovery_service"]
