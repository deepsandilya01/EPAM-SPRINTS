"""Service orchestration connecting simulation context, active graph topology,
OR-Tools recovery optimization, feasibility rules, ranking, and plan storage.
"""

from __future__ import annotations

import importlib
import logging
import threading
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import joinedload
from sqlalchemy.pool import StaticPool

from backend.app.database.base import Base
from backend.app.database.models import (
    Material,
    RecoveryPlan,
    RecoveryPlanOption,
    Supplier,
    SupplierMaterial,
)
from backend.app.database.repositories import (
    MaterialRepository,
    OrderRepository,
    RecoveryOptionRepository,
    RecoveryPlanRepository,
    SupplierRepository,
)
from backend.app.database.session import session_scope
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
    """Invoke RecoveryEngine, falling back only if ortools is missing in runtime."""
    try:
        from backend.app.domain.recovery.engine import RecoveryEngine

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
    """High-level service coordinating simulation lookup, recovery generation, ranking, and plan persistence."""

    def __init__(
        self,
        sim_svc: SimulationService | None = None,
        graph_svc: GraphService | None = None,
        db_engine: Engine | None = None,
    ) -> None:
        self._sim_service = sim_svc or simulation_service
        self._graph_service = graph_svc or service_instance
        self._db_engine = db_engine
        self._fixture_engine: Engine | None = None

    def _uses_database(self) -> bool:
        """Return True when recovery reads/writes must target a configured relational DB."""
        return (
            self._db_engine is not None
            or getattr(self._graph_service, "_engine", None) is not None
            or bool(getattr(self._graph_service, "use_database", True))
        )

    def _get_or_create_fixture_engine(self) -> Engine:
        """Create an isolated in-memory SQLite engine ONLY when explicitly in fixture mode."""
        with _RECOVERY_LOCK:
            if self._fixture_engine is None:
                engine = create_engine(
                    "sqlite+pysqlite:///:memory:",
                    connect_args={"check_same_thread": False},
                    poolclass=StaticPool,
                )
                Base.metadata.create_all(engine)
                self._fixture_engine = engine
            return self._fixture_engine

    def _resolve_persistence_engine(self) -> Engine | None:
        """Return the Engine to use for RecoveryPlan persistence.

        In production/database mode, returns the explicit engine or ``None`` so
        ``session_scope()`` uses the configured PostgreSQL ``DATABASE_URL`` (never
        falling back to SQLite or in-memory dicts). Only creates a local SQLite
        ORM store when ``GraphService`` was explicitly constructed in fixture mode.
        """
        explicit = self._db_engine or getattr(self._graph_service, "_engine", None)
        if explicit is not None:
            return explicit
        if getattr(self._graph_service, "use_database", True):
            return None
        return self._get_or_create_fixture_engine()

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
                "intervention_window_hours": (sim_result.get("intervention") or {}).get(
                    "delta_t_hours",
                    (sim_result.get("intervention") or {}).get("delta_t"),
                ),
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
            self._persist_plan(
                plan=plan,
                payload=payload,
                current_hour=payload.current_hour,
            )

        return plan

    def get_plan(self, plan_id: str) -> Optional[RecoveryPlanResponseSchema]:
        """Retrieve a previously generated recovery plan by ID from PostgreSQL."""
        engine = self._resolve_persistence_engine()
        with session_scope(engine=engine) as session:
            plan_row = RecoveryPlanRepository(session).get_by_plan_code(plan_id)
            if plan_row is None:
                return None
            return self._orm_to_plan_schema(plan_row)

    def _persist_plan(
        self,
        *,
        plan: RecoveryPlanResponseSchema,
        payload: RecoveryRecommendRequest,
        current_hour: float,
    ) -> None:
        """Persist a generated RecoveryPlan and ordered RecoveryPlanOptions transactionally."""
        engine = self._resolve_persistence_engine()
        with session_scope(engine=engine) as session:
            mat = (
                MaterialRepository(session).get_by_code(plan.part_id)
                if plan.part_id and plan.part_id != "UNKNOWN_PART"
                else None
            )
            sup = (
                SupplierRepository(session).get_by_code(plan.current_supplier_id)
                if plan.current_supplier_id
                else None
            )
            recovery_opt_rows = (
                RecoveryOptionRepository(session).list_for_material_code(
                    plan.part_id, active_only=False
                )
                if mat is not None
                else []
            )
            rec_opt_id_by_sup_code = {
                ro.supplier_code: ro.id for ro in recovery_opt_rows
            }
            all_sup_codes = {opt.supplier_id for opt in plan.options} | {
                rej.supplier_id for rej in plan.rejected_candidates
            }
            sup_id_by_code: Dict[str, Any] = {}
            if all_sup_codes:
                sup_rows = session.scalars(
                    select(Supplier).where(Supplier.supplier_code.in_(sorted(all_sup_codes)))
                ).all()
                sup_id_by_code = {s.supplier_code: s.id for s in sup_rows}

            plan_row = RecoveryPlan(
                plan_code=plan.plan_id,
                disruption_id=plan.disruption_id,
                material_id=mat.id if mat is not None else None,
                part_code=plan.part_id,
                supplier_id=sup.id if sup is not None else None,
                current_supplier_code=plan.current_supplier_id,
                current_hour=float(current_hour),
                stockout_hour=plan.stockout_hour,
                delay_duration_hours=float(payload.delay_duration_hours),
                cost_weight=float(payload.cost_weight),
                delay_weight=float(payload.delay_weight),
                status=plan.status.value,
                recommended_option_code=plan.recommended_option_id,
                total_feasible_options=plan.total_feasible_options,
                execution_time_ms=plan.execution_time_ms,
                message=plan.message,
                simulation_summary_json=plan.simulation_summary,
                request_context_json={
                    "current_hour": float(current_hour),
                    "top_k": int(payload.top_k),
                    "created_at": plan.created_at,
                },
            )

            option_rows: List[RecoveryPlanOption] = []
            seq = 1
            for opt in plan.options:
                option_rows.append(
                    RecoveryPlanOption(
                        recovery_option_id=rec_opt_id_by_sup_code.get(opt.supplier_id),
                        supplier_id=sup_id_by_code.get(opt.supplier_id),
                        sequence_order=seq,
                        option_code=opt.option_id,
                        supplier_code=opt.supplier_id,
                        transport_mode=opt.transport_mode,
                        feasible=True,
                        option_status=opt.status,
                        solver_status=opt.solver_status,
                        expected_arrival_hour=float(opt.expected_arrival_hour),
                        units_requested=int(opt.units_requested),
                        units_fulfilled=int(opt.units_fulfilled),
                        total_cost=Decimal(str(round(float(opt.total_cost), 4))),
                        rank=int(opt.rank),
                        score=float(opt.score),
                        delivery_delay_hours=float(opt.delivery_delay_hours),
                        fulfillment_rate=float(opt.fulfillment_rate),
                        cost_score=float(opt.cost_score) if opt.cost_score is not None else None,
                        delay_score=float(opt.delay_score) if opt.delay_score is not None else None,
                        final_score=float(opt.final_score) if opt.final_score is not None else None,
                        ranking_status=opt.ranking_status,
                        ranking_rationale=opt.ranking_rationale,
                        recommended=bool(opt.recommended),
                        message=None,
                        levers_json=[lever.value for lever in opt.levers],
                        fulfilled_order_ids_json=list(opt.fulfilled_order_ids),
                        at_risk_order_ids_json=list(opt.at_risk_order_ids),
                        reason_codes_json=list(opt.reason_codes),
                        rationale_json=list(opt.rationale),
                    )
                )
                seq += 1

            for rej in plan.rejected_candidates:
                option_rows.append(
                    RecoveryPlanOption(
                        recovery_option_id=rec_opt_id_by_sup_code.get(rej.supplier_id),
                        supplier_id=sup_id_by_code.get(rej.supplier_id),
                        sequence_order=seq,
                        option_code=None,
                        supplier_code=rej.supplier_id,
                        transport_mode=rej.transport_mode,
                        feasible=False,
                        option_status="REJECTED",
                        solver_status=None,
                        expected_arrival_hour=None,
                        units_requested=None,
                        units_fulfilled=None,
                        total_cost=None,
                        rank=None,
                        score=None,
                        delivery_delay_hours=None,
                        fulfillment_rate=None,
                        cost_score=None,
                        delay_score=None,
                        final_score=None,
                        ranking_status=None,
                        ranking_rationale=None,
                        recommended=False,
                        message=rej.message,
                        levers_json=None,
                        fulfilled_order_ids_json=None,
                        at_risk_order_ids_json=None,
                        reason_codes_json=list(rej.reason_codes),
                        rationale_json=None,
                    )
                )
                seq += 1

            RecoveryPlanRepository(session).create_with_options(
                plan=plan_row,
                options=option_rows,
            )

    @staticmethod
    def _orm_to_plan_schema(plan_row: RecoveryPlan) -> RecoveryPlanResponseSchema:
        """Convert persisted ORM RecoveryPlan and options back into API schema."""
        feasible_rows = sorted(
            (opt for opt in plan_row.options if opt.feasible),
            key=lambda opt: (opt.rank if opt.rank is not None else 999999, opt.sequence_order),
        )
        rejected_rows = sorted(
            (opt for opt in plan_row.options if not opt.feasible),
            key=lambda opt: opt.sequence_order,
        )

        ranked_options = [
            RankedRecoveryOptionSchema(
                option_id=row.option_code or f"{row.supplier_code}-{row.transport_mode}",
                supplier_id=row.supplier_code,
                transport_mode=row.transport_mode,
                levers=[RecoveryLever(val) for val in (row.levers_json or [])],
                feasible=True,
                status=row.option_status or "FEASIBLE",
                solver_status=row.solver_status or "OPTIMAL",
                expected_arrival_hour=float(row.expected_arrival_hour or 0.0),
                units_requested=int(row.units_requested or 0),
                units_fulfilled=int(row.units_fulfilled or 0),
                total_cost=float(row.total_cost or 0.0),
                fulfilled_order_ids=list(row.fulfilled_order_ids_json or []),
                at_risk_order_ids=list(row.at_risk_order_ids_json or []),
                reason_codes=list(row.reason_codes_json or []),
                rationale=list(row.rationale_json or []),
                rank=int(row.rank or row.sequence_order),
                score=float(row.score or 0.0),
                delivery_delay_hours=float(row.delivery_delay_hours or 0.0),
                fulfillment_rate=float(row.fulfillment_rate or 0.0),
                ranking_rationale=row.ranking_rationale,
                cost_score=row.cost_score,
                delay_score=row.delay_score,
                final_score=row.final_score,
                ranking_status=row.ranking_status,
                recommended=bool(row.recommended),
            )
            for row in feasible_rows
        ]
        rejected_candidates = [
            RejectedCandidate(
                supplier_id=row.supplier_code,
                transport_mode=row.transport_mode,
                reason_codes=list(row.reason_codes_json or []),
                message=row.message or "Candidate rejected.",
            )
            for row in rejected_rows
        ]
        created_at = (plan_row.request_context_json or {}).get("created_at") or (
            plan_row.created_at.isoformat() if plan_row.created_at else _utc_now_iso()
        )
        return RecoveryPlanResponseSchema(
            plan_id=plan_row.plan_code,
            disruption_id=plan_row.disruption_id,
            part_id=plan_row.part_code,
            current_supplier_id=plan_row.current_supplier_code,
            stockout_hour=plan_row.stockout_hour,
            status=RecoveryStatus(plan_row.status),
            recommended_option_id=plan_row.recommended_option_code,
            total_feasible_options=plan_row.total_feasible_options,
            options=ranked_options,
            rejected_candidates=rejected_candidates,
            simulation_summary=plan_row.simulation_summary_json,
            execution_time_ms=plan_row.execution_time_ms,
            created_at=str(created_at),
            message=plan_row.message,
        )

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

    def _extract_orders_from_scenario(self, order_ids: List[str]) -> List[RecoveryOrder]:
        if not order_ids:
            return []
        if self._uses_database():
            return self._extract_orders_from_db(order_ids)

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

    def _extract_orders_from_db(self, order_ids: List[str]) -> List[RecoveryOrder]:
        """Load affected customer order quantities, deadlines, and priorities from PostgreSQL."""
        engine = self._resolve_persistence_engine()
        with session_scope(engine=engine) as session:
            all_orders = OrderRepository(session).list_with_details(limit=500)
            orders_by_code = {o.order_code: o for o in all_orders}

            result: List[RecoveryOrder] = []
            for oid in order_ids:
                order = orders_by_code.get(oid)
                if order is None:
                    continue
                total_qty = sum(int(line.quantity) for line in order.lines)
                if total_qty <= 0:
                    continue
                first_line_deadline = next(
                    (line.delivery_deadline_hours for line in order.lines if line.delivery_deadline_hours is not None),
                    None,
                )
                deadline_raw = (
                    first_line_deadline
                    if first_line_deadline is not None
                    else order.delivery_deadline_hours
                )
                if deadline_raw is None:
                    continue
                deadline = float(deadline_raw)
                first_line_prio = next(
                    (line.priority for line in order.lines if line.priority is not None),
                    None,
                )
                raw_prio = first_line_prio if first_line_prio is not None else order.priority
                default_prio = 5 if deadline <= 16.0 else (4 if deadline <= 36.0 else 3)
                result.append(
                    RecoveryOrder(
                        order_id=order.order_code,
                        required_quantity=total_qty,
                        deadline_hours=max(0.0, deadline),
                        priority=int(raw_prio if raw_prio is not None else default_prio),
                    )
                )
            return result

    def _extract_supplier_options_from_scenario(
        self,
        *,
        excluded_supplier_id: str,
        part_id: str,
    ) -> List[SupplierOption]:
        if self._uses_database():
            return self._extract_supplier_options_from_db(
                excluded_supplier_id=excluded_supplier_id,
                part_id=part_id,
            )

        scenario = self._sim_service.get_scenario()

        configured_options = scenario.get("recovery_options") or []
        candidate_dicts: List[Dict[str, Any]] = []
        if isinstance(configured_options, dict):
            raw_list = configured_options.get(part_id, [])
            if isinstance(raw_list, list):
                candidate_dicts = [item for item in raw_list if isinstance(item, dict)]
        elif isinstance(configured_options, list):
            candidate_dicts = [item for item in configured_options if isinstance(item, dict)]

        results: List[SupplierOption] = []
        seen_suppliers: set[str] = set()
        for opt in candidate_dicts:
            if opt.get("part_id") and opt.get("part_id") != part_id:
                continue
            sid = str(opt.get("supplier_id") or "")
            if not sid or sid == excluded_supplier_id:
                continue
            seen_suppliers.add(sid)
            results.append(SupplierOption(**opt))

        # Merge any newly imported alternate SUPPLIES edges not already covered by recovery_options
        edges = scenario.get("edges", {}).get("supplies", [])
        parts = {
            str(p.get("part_id") or p.get("id")): p
            for p in scenario.get("nodes", {}).get("parts", [])
        }
        part_meta = parts.get(part_id, {})
        base_stock = int(float(part_meta.get("initial_stock_units") or part_meta.get("stock_on_hand") or 0))

        for edge in edges:
            sup_id = str(edge.get("from_supplier") or edge.get("source") or edge.get("supplier_id") or "")
            to_part = str(edge.get("to_part") or edge.get("target") or edge.get("part_id") or "")
            if not sup_id or sup_id == excluded_supplier_id or sup_id in seen_suppliers or to_part != part_id:
                continue
            seen_suppliers.add(sup_id)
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

    def _extract_supplier_options_from_db(
        self,
        *,
        excluded_supplier_id: str,
        part_id: str,
    ) -> List[SupplierOption]:
        """Load recovery options and supplemental supplier_materials candidates from PostgreSQL."""
        engine = self._resolve_persistence_engine()
        with session_scope(engine=engine) as session:
            db_options = RecoveryOptionRepository(session).list_for_material_code(
                part_id, active_only=True
            )
            results: List[SupplierOption] = []
            seen_suppliers: set[str] = set()
            for row in db_options:
                sup_code = row.supplier_code
                if not sup_code or sup_code == excluded_supplier_id:
                    continue
                seen_suppliers.add(sup_code)
                results.append(
                    SupplierOption(
                        supplier_id=sup_code,
                        available_quantity=int(row.available_quantity),
                        capacity_units=int(row.capacity_units),
                        lead_time_hours=float(row.lead_time_hours),
                        unit_cost=float(row.unit_cost),
                        express_available=bool(row.express_available),
                        express_lead_time_hours=(
                            float(row.express_lead_time_hours)
                            if row.express_lead_time_hours is not None
                            else None
                        ),
                        express_unit_cost=(
                            float(row.express_unit_cost)
                            if row.express_unit_cost is not None
                            else None
                        ),
                    )
                )

            # Merge active SupplierMaterial edges for part_id not already in recovery_options
            stmt = (
                select(SupplierMaterial)
                .join(Material, SupplierMaterial.material_id == Material.id)
                .join(Supplier, SupplierMaterial.supplier_id == Supplier.id)
                .where(
                    Material.material_code == part_id.strip(),
                    Supplier.is_active.is_(True),
                )
                .options(
                    joinedload(SupplierMaterial.supplier),
                    joinedload(SupplierMaterial.material),
                )
                .order_by(Supplier.supplier_code.asc())
            )
            links = list(session.scalars(stmt).unique().all())
            for link in links:
                sup_code = link.supplier.supplier_code
                if not sup_code or sup_code == excluded_supplier_id or sup_code in seen_suppliers:
                    continue
                cap = (
                    link.capacity_units
                    if link.capacity_units is not None
                    else link.max_capacity_units_per_day
                )
                cost = (
                    link.recovery_unit_cost
                    if link.recovery_unit_cost is not None
                    else link.unit_cost
                )
                # Do not fabricate missing capacity, cost, or lead_time values
                if cap is None or cost is None or link.lead_time_hours is None:
                    continue
                avail = (
                    int(link.available_quantity)
                    if link.available_quantity is not None
                    else int(cap)
                )
                seen_suppliers.add(sup_code)
                results.append(
                    SupplierOption(
                        supplier_id=sup_code,
                        available_quantity=avail,
                        capacity_units=int(cap),
                        lead_time_hours=float(link.lead_time_hours),
                        unit_cost=float(cost),
                        express_available=bool(link.express_available),
                        express_lead_time_hours=(
                            float(link.express_lead_time_hours)
                            if link.express_lead_time_hours is not None
                            else None
                        ),
                        express_unit_cost=(
                            float(link.express_unit_cost)
                            if link.express_unit_cost is not None
                            else None
                        ),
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
        w_cost = cost_weight / total_w if total_w > 0 else 0.5
        w_delay = delay_weight / total_w if total_w > 0 else 0.5

        # Delegate scoring & rationale generation to authoritative domain ranker when usable
        try:
            ranking_mod = importlib.import_module("backend.app.domain.recovery.ranking")
            rank_fn = getattr(ranking_mod, "rank_recovery_options", None)
            if callable(rank_fn):
                by_id = {opt.option_id: opt for opt in feasible}
                rank_payload = [
                    {
                        "option_id": opt.option_id,
                        "action_type": "+".join(lever.value for lever in opt.levers),
                        "feasibility_status": "FEASIBLE",
                        "estimated_cost": opt.total_cost,
                        "delivery_delay_hours": round(
                            max(0.0, opt.expected_arrival_hour - current_hour), 2
                        ),
                        "reason_codes": opt.reason_codes,
                    }
                    for opt in feasible
                ]
                delegated = rank_fn(
                    rank_payload,
                    weights={"cost": w_cost, "delay": w_delay},
                )
                ranked_items = sorted(
                    (item for item in delegated if item.get("rank") is not None),
                    key=lambda item: item["rank"],
                )
                if ranked_items:
                    out: List[RankedRecoveryOptionSchema] = []
                    for item in ranked_items[:top_k]:
                        opt = by_id[str(item["option_id"])]
                        req_units = max(1, int(opt.units_requested))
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
                                **opt.model_dump(),
                                rank=int(item["rank"]),
                                score=penalty_score,
                                delivery_delay_hours=round(
                                    float(item["delivery_delay_hours"]), 2
                                ),
                                fulfillment_rate=round(
                                    min(1.0, float(opt.units_fulfilled) / req_units), 4
                                ),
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
                    return out
        except ImportError:
            pass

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
