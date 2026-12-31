"""PostgreSQL-backed graph data access service for NetworkX graph construction.

Reads committed relational supply-chain entities through SQLAlchemy 2.x
repositories (without N+1 queries) and projects them into the canonical
dataset structure consumed by ``SupplyChainGraph`` and ``build_graph()``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.database.connection import (
    DatabaseConfigError,
    DatabaseConnectionError,
    DatabaseEmptyError,
)
from backend.app.database.models import Material, Product, ProductionUnit, Supplier
from backend.app.database.repositories import (
    BOMRepository,
    ImportAuditRepository,
    InventoryRepository,
    MaterialRepository,
    OrderRepository,
    ProductionUnitRepository,
    ProductRepository,
    RecoveryOptionRepository,
    SupplierMaterialRepository,
    SupplierRepository,
)
from backend.app.database.session import session_scope
from backend.app.domain.recovery.shortage import resolve_material_inventory_availability
from backend.app.domain.validation import (
    AcyclicityPolicy,
    ValidationPolicy,
    validate_raw_graph_data,
)

T = TypeVar("T")


def _fetch_all_pages(
    fetcher: Callable[..., list[T]],
    *,
    page_size: int = 500,
    **kwargs: Any,
) -> list[T]:
    """Retrieve all rows via bounded paginated repository calls."""
    results: list[T] = []
    offset = 0
    while True:
        batch = fetcher(offset=offset, limit=page_size, **kwargs)
        results.extend(batch)
        if len(batch) < page_size:
            break
        offset += page_size
    return results


class GraphDataService:
    """Projects committed PostgreSQL relational state into NetworkX-ready dictionaries."""

    def load_scenario_from_session(self, session: Session) -> dict[str, Any]:
        """Load canonical nodes, edges, metadata, and simulation config from ``session``."""
        sup_repo = SupplierRepository(session)
        mat_repo = MaterialRepository(session)
        sm_repo = SupplierMaterialRepository(session)
        prod_repo = ProductRepository(session)
        bom_repo = BOMRepository(session)
        ord_repo = OrderRepository(session)
        rec_opt_repo = RecoveryOptionRepository(session)
        audit_repo = ImportAuditRepository(session)
        inv_repo = InventoryRepository(session)
        unit_repo = ProductionUnitRepository(session)

        db_suppliers = _fetch_all_pages(
            sup_repo.list_paginated,
            order_by=Supplier.supplier_code.asc(),
        )
        db_materials = _fetch_all_pages(
            mat_repo.list_paginated,
            order_by=Material.material_code.asc(),
        )
        db_products = _fetch_all_pages(
            prod_repo.list_paginated,
            order_by=Product.product_code.asc(),
        )
        db_orders = _fetch_all_pages(ord_repo.list_with_details)
        db_supplier_materials = _fetch_all_pages(sm_repo.list_with_relations)
        db_boms = _fetch_all_pages(bom_repo.list_active_with_items)
        db_recovery_options = _fetch_all_pages(rec_opt_repo.list_with_relations)
        db_inventory = _fetch_all_pages(
            inv_repo.list_material_inventory_with_relations,
            active_warehouses_only=True,
        )
        db_production_units = _fetch_all_pages(
            unit_repo.list_paginated,
            order_by=ProductionUnit.unit_code.asc(),
        )

        if not (db_suppliers or db_materials or db_products or db_orders):
            raise DatabaseEmptyError(
                "No suppliers, materials, products, or orders found in PostgreSQL."
            )

        suppliers: list[dict[str, Any]] = []
        for s in db_suppliers:
            entry: dict[str, Any] = {
                "id": s.supplier_code,
                "supplier_id": s.supplier_code,
                "kind": "supplier",
                "name": s.name,
                "label": s.label,
                "location": s.location,
            }
            if s.note is not None:
                entry["note"] = s.note
            if s.recovery_lead_time_hours is not None:
                entry["recovery_lead_time_hours"] = float(s.recovery_lead_time_hours)
            suppliers.append(entry)

        inventory_entries: list[dict[str, Any]] = []
        wh_records_by_material: dict[str, list[dict[str, Any]]] = {}
        for inv in db_inventory:
            if inv.material is None:
                continue
            mat_code = inv.material.material_code
            wh_code = inv.warehouse.warehouse_code if inv.warehouse else str(inv.warehouse_id)
            wh_active = bool(inv.warehouse.is_active) if inv.warehouse else True
            rec = {
                "record_id": str(inv.id),
                "warehouse_code": wh_code,
                "warehouse_is_active": wh_active,
                "material_code": mat_code,
                "physical_qty": float(inv.physical_qty),
                "reserved_qty": float(inv.reserved_qty),
                "damaged_qty": float(inv.damaged_qty),
                "available_qty": float(inv.available_qty),
            }
            inventory_entries.append(rec)
            wh_records_by_material.setdefault(mat_code, []).append(rec)

        parts: list[dict[str, Any]] = []
        for m in db_materials:
            mat_wh_records = wh_records_by_material.get(m.material_code)
            availability = resolve_material_inventory_availability(
                m.material_code,
                warehouse_records=mat_wh_records,
                material_stock={
                    "initial_stock_units": float(m.initial_stock_units),
                    "stock_on_hand": int(m.stock_on_hand),
                },
            )
            part_entry: dict[str, Any] = {
                "id": m.material_code,
                "part_id": m.material_code,
                "kind": "part",
                "name": m.name,
                "label": m.label,
                "stock_on_hand": int(m.stock_on_hand),
                "daily_consumption": int(m.daily_consumption),
                "days_of_supply": float(m.days_of_supply),
                "initial_stock_units": float(m.initial_stock_units),
                "available_stock_units": availability.available_qty,
                "reserved_qty": availability.reserved_qty,
                "damaged_qty": availability.damaged_qty,
                "inventory_source": availability.inventory_source,
                "inventory_status": availability.status,
                "hourly_consumption_units": float(m.hourly_consumption_units),
            }
            parts.append(part_entry)

        production_unit_entries: list[dict[str, Any]] = [
            {
                "unit_code": pu.unit_code,
                "name": pu.name,
                "location": pu.location,
                "capacity_per_hour": (
                    float(pu.capacity_per_hour) if pu.capacity_per_hour is not None else None
                ),
                "is_active": bool(pu.is_active),
            }
            for pu in db_production_units
        ]

        products: list[dict[str, Any]] = []
        for p in db_products:
            products.append(
                {
                    "id": p.product_code,
                    "product_id": p.product_code,
                    "kind": "product",
                    "name": p.name,
                    "label": p.label,
                    "parts_needed": p.parts_needed or "",
                }
            )

        orders: list[dict[str, Any]] = []
        fulfills_edges: list[dict[str, Any]] = []
        seen_fulfills: set[tuple[str, str]] = set()
        for order in db_orders:
            ordered_lines = sorted(order.lines, key=lambda ln: ln.line_number)
            first_line = ordered_lines[0] if ordered_lines else None
            if not ordered_lines or first_line is None or first_line.product is None:
                raise DatabaseConnectionError(
                    f"Order '{order.order_code}' has missing or incomplete order-line product relationships.",
                    details={"reason": "IncompleteOrderLineRelation"},
                )
            primary_product_code = first_line.product.product_code
            total_quantity = sum(line.quantity for line in ordered_lines)
            effective_deadline_hours = order.delivery_deadline_hours
            if effective_deadline_hours is None:
                effective_deadline_hours = first_line.effective_delivery_deadline_hours

            order_entry: dict[str, Any] = {
                "id": order.order_code,
                "order_id": order.order_code,
                "kind": "order",
                "label": order.label or order.order_code,
                "customer": order.customer.name if order.customer else "",
                "product_id": primary_product_code,
                "quantity": int(total_quantity) if total_quantity > 0 else 1,
                "deadline": order.deadline_date.isoformat()
                if order.deadline_date
                else "",
            }
            if effective_deadline_hours is not None:
                order_entry["delivery_deadline_hours"] = float(effective_deadline_hours)
            if order.priority is not None:
                order_entry["priority"] = order.priority
            orders.append(order_entry)

            for line in ordered_lines:
                if line.product is None:
                    raise DatabaseConnectionError(
                        f"Order '{order.order_code}' line {line.line_number} is missing product relation.",
                        details={"reason": "MissingOrderLineProduct"},
                    )
                edge_key = (line.product.product_code, order.order_code)
                if edge_key not in seen_fulfills:
                    seen_fulfills.add(edge_key)
                    fulfills_edges.append(
                        {
                            "relation": "FULFILLS",
                            "source": line.product.product_code,
                            "target": order.order_code,
                        }
                    )

        supplies_edges: list[dict[str, Any]] = []
        seen_supplies: set[tuple[str, str]] = set()
        for sm in db_supplier_materials:
            if sm.supplier is None or sm.material is None:
                raise DatabaseConnectionError(
                    "SupplierMaterial record has missing supplier or material relationship.",
                    details={"reason": "MissingSupplierMaterialEndpoint"},
                )
            edge_key = (sm.supplier.supplier_code, sm.material.material_code)
            if edge_key in seen_supplies:
                continue
            seen_supplies.add(edge_key)
            edge_data: dict[str, Any] = {
                "relation": "SUPPLIES",
                "source": sm.supplier.supplier_code,
                "target": sm.material.material_code,
            }
            if sm.lead_time_hours is not None:
                lt = float(sm.lead_time_hours)
                edge_data["lead_time_hours"] = int(lt) if lt.is_integer() else lt
            if sm.max_capacity_units_per_day is not None:
                edge_data["max_capacity_units_per_day"] = int(
                    sm.max_capacity_units_per_day
                )
            if sm.unit_cost is not None:
                edge_data["unit_cost"] = float(sm.unit_cost)
            if sm.available_quantity is not None:
                edge_data["available_quantity"] = int(sm.available_quantity)
            if sm.capacity_units is not None:
                edge_data["capacity_units"] = int(sm.capacity_units)
            if sm.recovery_unit_cost is not None:
                edge_data["recovery_unit_cost"] = float(sm.recovery_unit_cost)
            if sm.express_available:
                edge_data["express_available"] = True
            if sm.express_lead_time_hours is not None:
                edge_data["express_lead_time_hours"] = float(sm.express_lead_time_hours)
            if sm.express_unit_cost is not None:
                edge_data["express_unit_cost"] = float(sm.express_unit_cost)
            supplies_edges.append(edge_data)

        used_in_edges: list[dict[str, Any]] = []
        seen_used_in: set[tuple[str, str]] = set()
        for bom in db_boms:
            if bom.product is None:
                raise DatabaseConnectionError(
                    f"BOM '{bom.bom_code}' is missing product relationship.",
                    details={"reason": "MissingBOMProduct"},
                )
            for item in bom.items:
                if item.material is None:
                    raise DatabaseConnectionError(
                        f"BOM '{bom.bom_code}' contains an item without a material relationship.",
                        details={"reason": "MissingBOMItemMaterial"},
                    )
                edge_key = (item.material.material_code, bom.product.product_code)
                if edge_key in seen_used_in:
                    continue
                seen_used_in.add(edge_key)
                used_in_edges.append(
                    {
                        "relation": "USED_IN",
                        "source": item.material.material_code,
                        "target": bom.product.product_code,
                        "quantity_per_unit": int(item.quantity_per_unit),
                    }
                )

        latest_job = audit_repo.get_latest_completed_job()
        summary = (
            latest_job.summary_json
            if latest_job and isinstance(latest_job.summary_json, dict)
            else {}
        )
        preserved_metadata = summary.get("preserved_metadata")
        metadata: dict[str, Any] = (
            dict(preserved_metadata)
            if isinstance(preserved_metadata, dict)
            else {"schema_version": "1.0.0"}
        )
        metadata["source_of_truth"] = "postgresql"

        preserved_sim = summary.get("preserved_simulation")
        simulation: dict[str, Any] = (
            dict(preserved_sim)
            if isinstance(preserved_sim, dict)
            else {"simulation_horizon_hours": 72}
        )

        recovery_options: dict[str, list[dict[str, Any]]] = {}
        seen_recovery_pairs: set[tuple[str, str]] = set()
        for ro in db_recovery_options:
            if not ro.is_active:
                continue
            if ro.material is None:
                raise DatabaseConnectionError(
                    "RecoveryOption record has missing material relationship.",
                    details={"reason": "MissingRecoveryOptionMaterial"},
                )
            part_code = ro.material.material_code
            pair = (part_code, ro.supplier_code)
            if pair in seen_recovery_pairs:
                continue
            seen_recovery_pairs.add(pair)
            opt_entry: dict[str, Any] = {
                "supplier_id": ro.supplier_code,
                "available_quantity": int(ro.available_quantity),
                "capacity_units": int(ro.capacity_units),
                "lead_time_hours": float(ro.lead_time_hours),
                "unit_cost": float(ro.unit_cost),
                "express_available": bool(ro.express_available),
            }
            if ro.express_lead_time_hours is not None:
                opt_entry["express_lead_time_hours"] = float(ro.express_lead_time_hours)
            if ro.express_unit_cost is not None:
                opt_entry["express_unit_cost"] = float(ro.express_unit_cost)
            recovery_options.setdefault(part_code, []).append(opt_entry)

        scenario: dict[str, Any] = {
            "metadata": metadata,
            "nodes": {
                "suppliers": suppliers,
                "parts": parts,
                "products": products,
                "orders": orders,
            },
            "edges": {
                "supplies": supplies_edges,
                "used_in": used_in_edges,
                "fulfills": fulfills_edges,
            },
            "simulation": simulation,
            "recovery_options": recovery_options,
            "inventory": inventory_entries,
            "production_units": production_unit_entries,
        }

        validation_report = validate_raw_graph_data(
            scenario,
            policy=ValidationPolicy(
                check_baseline_counts=False,
                acyclicity_policy=AcyclicityPolicy.REQUIRE_DAG,
            ),
        )
        if not validation_report.valid:
            raise DatabaseConnectionError(
                "PostgreSQL supply-chain records failed structural graph integrity checks.",
                details={
                    "reason": "GraphValidationFailed",
                    "error_codes": [err.code for err in validation_report.errors],
                },
            )

        return scenario

    def load_scenario(self, engine: Engine | None = None) -> dict[str, Any]:
        """Execute ``load_scenario_from_session`` inside an explicit session scope."""
        try:
            with session_scope(engine=engine) as session:
                return self.load_scenario_from_session(session)
        except (DatabaseConfigError, DatabaseConnectionError, DatabaseEmptyError):
            raise
        except SQLAlchemyError as exc:
            raise DatabaseConnectionError(
                "Failed to load scenario data from PostgreSQL.",
                details={"reason": type(exc).__name__},
            ) from exc


graph_data_service = GraphDataService()

__all__ = [
    "DatabaseConfigError",
    "DatabaseConnectionError",
    "DatabaseEmptyError",
    "GraphDataService",
    "graph_data_service",
]
