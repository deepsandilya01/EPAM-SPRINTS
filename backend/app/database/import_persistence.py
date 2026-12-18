"""Transactional Replace & Update import persistence for RE:Flow."""

from __future__ import annotations

import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.exceptions import ReflowException
from backend.app.database.models import (
    BOM,
    BOMItem,
    Customer,
    Inventory,
    Material,
    Order,
    OrderLine,
    Product,
    ProductionUnit,
    RecoveryOption,
    Supplier,
    SupplierMaterial,
    Warehouse,
)
from backend.app.database.repositories.exceptions import ForeignKeyConstraintError
from backend.app.database.repositories.importing import ImportAuditRepository
from backend.app.database.seeds.scenario_seeder import derive_customer_code
from backend.app.database.session import session_scope

_IMPORT_LOCK = threading.RLock()
_PG_IMPORT_ADVISORY_LOCK_KEY = 734601


class ImportPersistenceError(ReflowException):
    """Raised when transactional import persistence fails safely."""

    def __init__(
        self,
        message: str,
        code: str = "IMPORT_PERSISTENCE_ERROR",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, details=details)


@dataclass(frozen=True)
class ImportFindingInput:
    """Sanitized validation warning or error passed from import validation."""

    entity_type: str
    error_code: str
    message: str
    severity: str = "warning"
    row_number: int | None = None
    business_key: str | None = None
    field_name: str | None = None


@dataclass
class ImportDatasetPayload:
    """Agreed normalized payload passed from parser/validator into DB persistence."""

    suppliers: list[dict[str, Any]] = field(default_factory=list)
    materials: list[dict[str, Any]] = field(default_factory=list)
    supplier_materials: list[dict[str, Any]] = field(default_factory=list)
    products: list[dict[str, Any]] = field(default_factory=list)
    boms: list[dict[str, Any]] = field(default_factory=list)
    bom_items: list[dict[str, Any]] = field(default_factory=list)
    warehouses: list[dict[str, Any]] = field(default_factory=list)
    inventory: list[dict[str, Any]] = field(default_factory=list)
    customers: list[dict[str, Any]] = field(default_factory=list)
    orders: list[dict[str, Any]] = field(default_factory=list)
    order_lines: list[dict[str, Any]] = field(default_factory=list)
    production_units: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[ImportFindingInput] = field(default_factory=list)

    def total_input_rows(self) -> int:
        return (
            len(self.suppliers)
            + len(self.materials)
            + len(self.supplier_materials)
            + len(self.products)
            + len(self.boms)
            + len(self.bom_items)
            + len(self.warehouses)
            + len(self.inventory)
            + len(self.customers)
            + len(self.orders)
            + len(self.order_lines)
            + len(self.production_units)
        )


@dataclass
class EntityImportCounts:
    """Outcome counters for a single entity table during an import run."""

    deleted: int = 0
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    failed: int = 0

    def to_dict(self) -> dict[str, int]:
        return asdict(self)


@dataclass
class ImportExecutionResult:
    """Structured result returned to import orchestration and graph refresh callers."""

    import_job_id: str
    dataset_scope: str
    import_mode: str
    status: str
    committed: bool
    graph_refresh_required: bool
    total_rows: int
    inserted_count: int
    updated_count: int
    skipped_count: int
    failed_count: int
    warning_count: int
    deleted_count: int
    by_entity: dict[str, dict[str, int]] = field(default_factory=dict)
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Strict leaf-to-root delete order per explicitly selected Replace scope.
_REPLACE_SCOPE_DELETE_ORDER: dict[str, tuple[type[Any], ...]] = {
    "full_dataset": (
        OrderLine,
        Order,
        Customer,
        Inventory,
        BOMItem,
        BOM,
        RecoveryOption,
        SupplierMaterial,
        Product,
        Material,
        Supplier,
        Warehouse,
        ProductionUnit,
    ),
    "orders": (OrderLine, Order),
    "order_lines": (OrderLine,),
    "inventory": (Inventory,),
    "boms": (BOMItem, BOM),
    "supplier_materials": (SupplierMaterial,),
    "production_units": (ProductionUnit,),
    "suppliers": (Supplier,),
    "materials": (Material,),
    "products": (Product,),
    "customers": (Customer,),
    "warehouses": (Warehouse,),
}

_TABLE_NAME_TO_SCOPE_CHECK: dict[str, tuple[str, ...]] = {
    "full_dataset": (
        "suppliers",
        "materials",
        "supplier_materials",
        "products",
        "boms",
        "bom_items",
        "warehouses",
        "inventory",
        "customers",
        "orders",
        "order_lines",
        "production_units",
    ),
    "orders": ("customers", "orders", "order_lines"),
    "order_lines": ("order_lines",),
    "inventory": ("inventory",),
    "boms": ("boms", "bom_items"),
    "supplier_materials": ("supplier_materials",),
    "production_units": ("production_units",),
    "suppliers": ("suppliers",),
    "materials": ("materials",),
    "products": ("products",),
    "customers": ("customers",),
    "warehouses": ("warehouses",),
}


def _parse_optional_date(raw: Any) -> date | None:
    if raw is None or str(raw).strip() == "":
        return None
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    return date.fromisoformat(str(raw).strip())


def _parse_optional_float(raw: Any) -> float | None:
    if raw is None or str(raw).strip() == "":
        return None
    return float(raw)


def _parse_optional_int(raw: Any) -> int | None:
    if raw is None or str(raw).strip() == "":
        return None
    return int(raw)


def _parse_optional_decimal(raw: Any) -> Decimal | None:
    if raw is None or str(raw).strip() == "":
        return None
    return Decimal(str(raw))


def _update_if_changed(instance: Any, updates: dict[str, Any]) -> bool:
    changed = False
    for attr, value in updates.items():
        if getattr(instance, attr) != value:
            setattr(instance, attr, value)
            changed = True
    return changed


def _acquire_pg_advisory_lock_if_postgres(session: Session) -> None:
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        session.execute(
            text("SELECT pg_advisory_xact_lock(:lock_key)"),
            {"lock_key": _PG_IMPORT_ADVISORY_LOCK_KEY},
        )


def _validate_scope_and_mode(
    *,
    dataset_scope: str,
    import_mode: str,
    confirm_replace: bool,
    payload: ImportDatasetPayload,
) -> tuple[str, str]:
    normalized_mode = import_mode.strip().lower()
    normalized_scope = dataset_scope.strip().lower()
    if normalized_mode not in {"replace", "update"}:
        raise ImportPersistenceError(
            f"Unsupported import_mode '{import_mode}'. Expected 'replace' or 'update'.",
            code="INVALID_IMPORT_MODE",
        )
    if normalized_scope not in _REPLACE_SCOPE_DELETE_ORDER:
        raise ImportPersistenceError(
            f"Unsupported dataset_scope '{dataset_scope}'.",
            code="INVALID_IMPORT_SCOPE",
            details={"allowed_scopes": sorted(_REPLACE_SCOPE_DELETE_ORDER)},
        )
    if normalized_mode == "replace" and not confirm_replace:
        raise ImportPersistenceError(
            "Replace mode requires explicit confirmation (confirm_replace=True).",
            code="REPLACE_CONFIRMATION_REQUIRED",
        )
    if normalized_mode == "replace" and normalized_scope != "full_dataset":
        allowed_fields = set(_TABLE_NAME_TO_SCOPE_CHECK[normalized_scope])
        non_empty_out_of_scope = [
            name
            for name in _TABLE_NAME_TO_SCOPE_CHECK["full_dataset"]
            if name not in allowed_fields and getattr(payload, name)
        ]
        if non_empty_out_of_scope:
            raise ImportPersistenceError(
                f"Payload contains records outside Replace scope '{normalized_scope}': "
                f"{', '.join(non_empty_out_of_scope)}.",
                code="OUT_OF_SCOPE_PAYLOAD",
                details={"out_of_scope_entities": non_empty_out_of_scope},
            )
    return normalized_scope, normalized_mode


def _execute_replace_deletes(
    session: Session,
    dataset_scope: str,
    counts: dict[str, EntityImportCounts],
) -> int:
    """Delete only tables within the selected scope in FK-safe order."""
    total_deleted = 0
    for model_cls in _REPLACE_SCOPE_DELETE_ORDER[dataset_scope]:
        result = session.execute(delete(model_cls))
        deleted_rows = int(result.rowcount or 0)
        table_name = model_cls.__tablename__
        counts.setdefault(table_name, EntityImportCounts()).deleted += deleted_rows
        total_deleted += deleted_rows
    try:
        session.flush()
    except IntegrityError as exc:
        raise ForeignKeyConstraintError(
            f"Cannot replace scope '{dataset_scope}' because dependent records still reference it.",
            details={"dataset_scope": dataset_scope},
        ) from exc
    return total_deleted


def _upsert_payload_entities(
    session: Session,
    payload: ImportDatasetPayload,
    counts: dict[str, EntityImportCounts],
) -> None:
    """Persist validated entities in root-to-leaf FK order inside caller's transaction."""

    def _bucket(name: str) -> EntityImportCounts:
        return counts.setdefault(name, EntityImportCounts())

    # 1. Suppliers
    sup_by_code = {s.supplier_code: s for s in session.scalars(select(Supplier)).all()}
    for row in payload.suppliers:
        code = str(row["supplier_code"]).strip()
        vals = {
            "name": str(row["name"]).strip(),
            "label": str(row.get("label") or row["name"]).strip(),
            "location": str(row.get("location") or "").strip(),
            "note": row.get("note"),
            "recovery_lead_time_hours": _parse_optional_float(
                row.get("recovery_lead_time_hours")
            ),
            "is_active": bool(row.get("is_active", True)),
        }
        existing = sup_by_code.get(code)
        if existing is None:
            sup = Supplier(supplier_code=code, **vals)
            session.add(sup)
            sup_by_code[code] = sup
            _bucket("suppliers").inserted += 1
        elif _update_if_changed(existing, vals):
            _bucket("suppliers").updated += 1
        else:
            _bucket("suppliers").skipped += 1

    # 2. Materials
    mat_by_code = {m.material_code: m for m in session.scalars(select(Material)).all()}
    for row in payload.materials:
        code = str(row["material_code"]).strip()
        stock = int(row.get("stock_on_hand", 0))
        daily = int(row.get("daily_consumption", 0))
        vals = {
            "name": str(row["name"]).strip(),
            "label": str(row.get("label") or row["name"]).strip(),
            "unit": row.get("unit"),
            "stock_on_hand": stock,
            "daily_consumption": daily,
            "days_of_supply": float(row.get("days_of_supply", 0.0)),
            "initial_stock_units": float(row.get("initial_stock_units", stock)),
            "hourly_consumption_units": float(
                row.get("hourly_consumption_units", round(daily / 24.0, 4))
            ),
        }
        existing = mat_by_code.get(code)
        if existing is None:
            mat = Material(material_code=code, **vals)
            session.add(mat)
            mat_by_code[code] = mat
            _bucket("materials").inserted += 1
        elif _update_if_changed(existing, vals):
            _bucket("materials").updated += 1
        else:
            _bucket("materials").skipped += 1

    # 3. Products
    prod_by_code = {p.product_code: p for p in session.scalars(select(Product)).all()}
    for row in payload.products:
        code = str(row["product_code"]).strip()
        vals = {
            "name": str(row["name"]).strip(),
            "label": str(row.get("label") or row["name"]).strip(),
            "parts_needed": row.get("parts_needed"),
        }
        existing = prod_by_code.get(code)
        if existing is None:
            prod = Product(product_code=code, **vals)
            session.add(prod)
            prod_by_code[code] = prod
            _bucket("products").inserted += 1
        elif _update_if_changed(existing, vals):
            _bucket("products").updated += 1
        else:
            _bucket("products").skipped += 1

    # 4. Warehouses
    wh_by_code = {w.warehouse_code: w for w in session.scalars(select(Warehouse)).all()}
    for row in payload.warehouses:
        code = str(row["warehouse_code"]).strip()
        vals = {
            "name": str(row["name"]).strip(),
            "location": row.get("location"),
            "is_active": bool(row.get("is_active", True)),
        }
        existing = wh_by_code.get(code)
        if existing is None:
            wh = Warehouse(warehouse_code=code, **vals)
            session.add(wh)
            wh_by_code[code] = wh
            _bucket("warehouses").inserted += 1
        elif _update_if_changed(existing, vals):
            _bucket("warehouses").updated += 1
        else:
            _bucket("warehouses").skipped += 1

    # 5. Production Units
    unit_by_code = {
        u.unit_code: u for u in session.scalars(select(ProductionUnit)).all()
    }
    for row in payload.production_units:
        code = str(row["unit_code"]).strip()
        vals = {
            "name": str(row["name"]).strip(),
            "location": row.get("location"),
            "capacity_per_hour": _parse_optional_float(row.get("capacity_per_hour")),
            "is_active": bool(row.get("is_active", True)),
        }
        existing = unit_by_code.get(code)
        if existing is None:
            unit = ProductionUnit(unit_code=code, **vals)
            session.add(unit)
            unit_by_code[code] = unit
            _bucket("production_units").inserted += 1
        elif _update_if_changed(existing, vals):
            _bucket("production_units").updated += 1
        else:
            _bucket("production_units").skipped += 1

    # 6. Customers (explicit rows + optional auto-resolution from order rows)
    cust_by_code = {c.customer_code: c for c in session.scalars(select(Customer)).all()}
    cust_by_name = {c.name: c for c in cust_by_code.values()}
    for row in payload.customers:
        name = str(row["name"]).strip()
        code = str(row.get("customer_code") or derive_customer_code(name)).strip()
        existing = cust_by_code.get(code) or cust_by_name.get(name)
        if existing is None:
            cust = Customer(customer_code=code, name=name)
            session.add(cust)
            cust_by_code[code] = cust
            cust_by_name[name] = cust
            _bucket("customers").inserted += 1
        elif _update_if_changed(existing, {"name": name}):
            cust_by_name[name] = existing
            _bucket("customers").updated += 1
        else:
            _bucket("customers").skipped += 1

    session.flush()

    # 7. SupplierMaterials
    sm_by_pair = {
        (sm.supplier_id, sm.material_id): sm
        for sm in session.scalars(select(SupplierMaterial)).all()
    }
    for row in payload.supplier_materials:
        sup_code = str(row["supplier_code"]).strip()
        mat_code = str(row["material_code"]).strip()
        sup = sup_by_code.get(sup_code)
        mat = mat_by_code.get(mat_code)
        if sup is None:
            raise ImportPersistenceError(
                f"SupplierMaterial references unknown supplier_code '{sup_code}'.",
                code="MISSING_FOREIGN_KEY",
            )
        if mat is None:
            raise ImportPersistenceError(
                f"SupplierMaterial references unknown material_code '{mat_code}'.",
                code="MISSING_FOREIGN_KEY",
            )
        pair = (sup.id, mat.id)
        cap_units = _parse_optional_int(row.get("capacity_units"))
        max_cap = _parse_optional_int(row.get("max_capacity_units_per_day"))
        if max_cap is None and cap_units is not None:
            max_cap = cap_units
        vals = {
            "lead_time_hours": _parse_optional_float(row.get("lead_time_hours")),
            "max_capacity_units_per_day": max_cap,
            "unit_cost": _parse_optional_decimal(row.get("unit_cost")),
            "min_order_qty": _parse_optional_int(row.get("min_order_qty")),
            "is_primary": bool(row.get("is_primary", True)),
            "available_quantity": _parse_optional_int(row.get("available_quantity")),
            "capacity_units": cap_units if cap_units is not None else max_cap,
            "recovery_unit_cost": _parse_optional_decimal(
                row.get("recovery_unit_cost")
            ),
            "express_available": bool(row.get("express_available", False)),
            "express_lead_time_hours": _parse_optional_float(
                row.get("express_lead_time_hours")
            ),
            "express_unit_cost": _parse_optional_decimal(row.get("express_unit_cost")),
        }
        existing = sm_by_pair.get(pair)
        if existing is None:
            link = SupplierMaterial(supplier_id=sup.id, material_id=mat.id, **vals)
            session.add(link)
            sm_by_pair[pair] = link
            _bucket("supplier_materials").inserted += 1
        elif _update_if_changed(existing, vals):
            _bucket("supplier_materials").updated += 1
        else:
            _bucket("supplier_materials").skipped += 1

    # 8. BOM headers (respecting uq_boms_one_active_per_product when switching versions)
    bom_by_code = {b.bom_code: b for b in session.scalars(select(BOM)).all()}
    for row in payload.boms:
        prod_code = str(row["product_code"]).strip()
        prod = prod_by_code.get(prod_code)
        if prod is None:
            raise ImportPersistenceError(
                f"BOM references unknown product_code '{prod_code}'.",
                code="MISSING_FOREIGN_KEY",
            )
        version = str(row.get("version") or "v1").strip()
        bom_code = str(row.get("bom_code") or f"BOM-{prod_code}-{version.upper()}").strip()
        is_active = bool(row.get("is_active", True))
        if is_active:
            for other in bom_by_code.values():
                if (
                    other.product_id == prod.id
                    and other.bom_code != bom_code
                    and other.is_active
                ):
                    other.is_active = False
                    session.flush()
        vals = {"product_id": prod.id, "version": version, "is_active": is_active}
        existing = bom_by_code.get(bom_code)
        if existing is None:
            bom = BOM(bom_code=bom_code, **vals)
            session.add(bom)
            bom_by_code[bom_code] = bom
            _bucket("boms").inserted += 1
        elif _update_if_changed(existing, vals):
            _bucket("boms").updated += 1
        else:
            _bucket("boms").skipped += 1

    session.flush()

    # 9. BOM items
    bi_by_pair = {
        (bi.bom_id, bi.material_id): bi for bi in session.scalars(select(BOMItem)).all()
    }
    for row in payload.bom_items:
        bom_code = str(row["bom_code"]).strip()
        mat_code = str(row["material_code"]).strip()
        bom = bom_by_code.get(bom_code)
        mat = mat_by_code.get(mat_code)
        if bom is None:
            raise ImportPersistenceError(
                f"BOMItem references unknown bom_code '{bom_code}'.",
                code="MISSING_FOREIGN_KEY",
            )
        if mat is None:
            raise ImportPersistenceError(
                f"BOMItem references unknown material_code '{mat_code}'.",
                code="MISSING_FOREIGN_KEY",
            )
        qty = int(row["quantity_per_unit"])
        pair = (bom.id, mat.id)
        existing = bi_by_pair.get(pair)
        if existing is None:
            item = BOMItem(bom_id=bom.id, material_id=mat.id, quantity_per_unit=qty)
            session.add(item)
            bi_by_pair[pair] = item
            _bucket("bom_items").inserted += 1
        elif _update_if_changed(existing, {"quantity_per_unit": qty}):
            _bucket("bom_items").updated += 1
        else:
            _bucket("bom_items").skipped += 1

    # 10. Inventory balances (strictly material XOR product)
    inv_mat_map = {
        (inv.warehouse_id, inv.material_id): inv
        for inv in session.scalars(select(Inventory)).all()
        if inv.material_id is not None
    }
    inv_prod_map = {
        (inv.warehouse_id, inv.product_id): inv
        for inv in session.scalars(select(Inventory)).all()
        if inv.product_id is not None
    }
    for row in payload.inventory:
        wh_code = str(row["warehouse_code"]).strip()
        wh = wh_by_code.get(wh_code)
        if wh is None:
            raise ImportPersistenceError(
                f"Inventory references unknown warehouse_code '{wh_code}'.",
                code="MISSING_FOREIGN_KEY",
            )
        mat_code = str(row.get("material_code") or "").strip() or None
        prod_code = str(row.get("product_code") or "").strip() or None
        if (mat_code is None) == (prod_code is None):
            raise ImportPersistenceError(
                "Inventory row must specify exactly one of material_code or product_code.",
                code="INVALID_INVENTORY_TARGET",
            )
        vals = {
            "physical_qty": float(row.get("physical_qty", 0.0)),
            "reserved_qty": float(row.get("reserved_qty", 0.0)),
            "damaged_qty": float(row.get("damaged_qty", 0.0)),
        }
        if mat_code is not None:
            mat = mat_by_code.get(mat_code)
            if mat is None:
                raise ImportPersistenceError(
                    f"Inventory references unknown material_code '{mat_code}'.",
                    code="MISSING_FOREIGN_KEY",
                )
            key = (wh.id, mat.id)
            existing = inv_mat_map.get(key)
            if existing is None:
                inv = Inventory(warehouse_id=wh.id, material_id=mat.id, **vals)
                session.add(inv)
                inv_mat_map[key] = inv
                _bucket("inventory").inserted += 1
            elif _update_if_changed(existing, vals):
                _bucket("inventory").updated += 1
            else:
                _bucket("inventory").skipped += 1
        else:
            prod = prod_by_code.get(prod_code)
            if prod is None:
                raise ImportPersistenceError(
                    f"Inventory references unknown product_code '{prod_code}'.",
                    code="MISSING_FOREIGN_KEY",
                )
            key = (wh.id, prod.id)
            existing = inv_prod_map.get(key)
            if existing is None:
                inv = Inventory(warehouse_id=wh.id, product_id=prod.id, **vals)
                session.add(inv)
                inv_prod_map[key] = inv
                _bucket("inventory").inserted += 1
            elif _update_if_changed(existing, vals):
                _bucket("inventory").updated += 1
            else:
                _bucket("inventory").skipped += 1

    # 11. Orders
    ord_by_code = {o.order_code: o for o in session.scalars(select(Order)).all()}
    for row in payload.orders:
        ord_code = str(row["order_code"]).strip()
        cust_code = str(row.get("customer_code") or "").strip()
        cust_name = str(row.get("customer_name") or "").strip()
        cust = cust_by_code.get(cust_code) if cust_code else cust_by_name.get(cust_name)
        if cust is None:
            raise ImportPersistenceError(
                f"Order '{ord_code}' references unknown customer.",
                code="MISSING_FOREIGN_KEY",
            )
        vals = {
            "customer_id": cust.id,
            "label": row.get("label") or ord_code,
            "deadline_date": _parse_optional_date(row.get("deadline_date")),
            "delivery_deadline_hours": _parse_optional_float(
                row.get("delivery_deadline_hours")
            ),
            "priority": _parse_optional_int(row.get("priority")),
            "status": str(row.get("status") or "PENDING").strip(),
        }
        existing = ord_by_code.get(ord_code)
        if existing is None:
            order_obj = Order(order_code=ord_code, **vals)
            session.add(order_obj)
            ord_by_code[ord_code] = order_obj
            _bucket("orders").inserted += 1
        elif _update_if_changed(existing, vals):
            _bucket("orders").updated += 1
        else:
            _bucket("orders").skipped += 1

    session.flush()

    # 12. OrderLines (preserving order_line_code, (order_id, line_number), priority & deadlines)
    ol_by_code = {ol.order_line_code: ol for ol in session.scalars(select(OrderLine)).all()}
    ol_by_pair = {(ol.order_id, ol.line_number): ol for ol in ol_by_code.values()}
    for row in payload.order_lines:
        ord_code = str(row["order_code"]).strip()
        prod_code = str(row["product_code"]).strip()
        order_obj = ord_by_code.get(ord_code)
        prod = prod_by_code.get(prod_code)
        if order_obj is None:
            raise ImportPersistenceError(
                f"OrderLine references unknown order_code '{ord_code}'.",
                code="MISSING_FOREIGN_KEY",
            )
        if prod is None:
            raise ImportPersistenceError(
                f"OrderLine references unknown product_code '{prod_code}'.",
                code="MISSING_FOREIGN_KEY",
            )
        line_number = int(row.get("line_number", 1))
        explicit_code = row.get("order_line_code")
        line_code = str(
            explicit_code or f"{ord_code}-L{line_number:02d}"
        ).strip()
        vals = {
            "order_id": order_obj.id,
            "product_id": prod.id,
            "line_number": line_number,
            "quantity": int(row["quantity"]),
            "priority": _parse_optional_int(row.get("priority")),
            "deadline_date": _parse_optional_date(row.get("deadline_date")),
            "delivery_deadline_hours": _parse_optional_float(
                row.get("delivery_deadline_hours")
            ),
        }
        if explicit_code:
            existing = ol_by_code.get(line_code)
        else:
            existing = ol_by_code.get(line_code) or ol_by_pair.get(
                (order_obj.id, line_number)
            )
        if existing is None:
            line = OrderLine(order_line_code=line_code, **vals)
            session.add(line)
            ol_by_code[line_code] = line
            ol_by_pair[(order_obj.id, line_number)] = line
            _bucket("order_lines").inserted += 1
        elif _update_if_changed(existing, vals):
            _bucket("order_lines").updated += 1
        else:
            _bucket("order_lines").skipped += 1

    session.flush()


def execute_transactional_import(
    *,
    payload: ImportDatasetPayload,
    dataset_scope: str,
    import_mode: str,
    confirm_replace: bool = False,
    source_filename: str | None = None,
    file_format: str | None = None,
    engine: Engine | None = None,
) -> ImportExecutionResult:
    """Execute Replace or Update import atomically with separate failure audit persistence.

    - Phase A opens a durable ``running`` record in ``import_jobs``.
    - Phase B runs scoped deletes (Replace) + dependency-ordered upserts in a
      single transaction, rolling back 100% of domain changes on any failure.
    - Phase C records failure/rollback status and structured safe errors when
      Phase B aborts, never reporting ``committed=True`` or
      ``graph_refresh_required=True`` unless Phase B committed cleanly.
    """
    scope, mode = _validate_scope_and_mode(
        dataset_scope=dataset_scope,
        import_mode=import_mode,
        confirm_replace=confirm_replace,
        payload=payload,
    )
    total_rows = payload.total_input_rows()
    job_id = uuid.uuid4()
    counts: dict[str, EntityImportCounts] = {}
    warning_count = len(payload.warnings)

    with _IMPORT_LOCK:
        # Phase A: Create durable import_jobs tracking record before data mutation.
        with session_scope(engine=engine) as audit_session:
            audit_repo = ImportAuditRepository(audit_session)
            audit_repo.create_job(
                job_id=job_id,
                dataset_scope=scope,
                import_mode=mode,
                status="running",
                source_filename=source_filename,
                file_format=file_format,
                total_rows=total_rows,
            )

        # Phase B: Atomic domain write + completion update inside one transaction.
        try:
            with session_scope(engine=engine) as tx_session:
                _acquire_pg_advisory_lock_if_postgres(tx_session)
                deleted_count = 0
                if mode == "replace":
                    deleted_count = _execute_replace_deletes(tx_session, scope, counts)

                _upsert_payload_entities(tx_session, payload, counts)

                inserted_total = sum(c.inserted for c in counts.values())
                updated_total = sum(c.updated for c in counts.values())
                skipped_total = sum(c.skipped for c in counts.values())

                audit_repo = ImportAuditRepository(tx_session)
                for warn in payload.warnings:
                    audit_repo.record_error(
                        import_job_id=job_id,
                        entity_type=warn.entity_type,
                        error_code=warn.error_code,
                        message=warn.message,
                        severity=warn.severity,
                        row_number=warn.row_number,
                        business_key=warn.business_key,
                        field_name=warn.field_name,
                    )
                audit_repo.finalize_job(
                    job_id,
                    status="completed",
                    total_rows=total_rows,
                    inserted_count=inserted_total,
                    updated_count=updated_total,
                    skipped_count=skipped_total,
                    failed_count=0,
                    warning_count=warning_count,
                    summary_json={
                        "by_entity": {k: v.to_dict() for k, v in counts.items()},
                        "deleted_count": deleted_count,
                        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
                    },
                )

            return ImportExecutionResult(
                import_job_id=str(job_id),
                dataset_scope=scope,
                import_mode=mode,
                status="completed",
                committed=True,
                graph_refresh_required=True,
                total_rows=total_rows,
                inserted_count=inserted_total,
                updated_count=updated_total,
                skipped_count=skipped_total,
                failed_count=0,
                warning_count=warning_count,
                deleted_count=deleted_count,
                by_entity={k: v.to_dict() for k, v in counts.items()},
            )

        except (ReflowException, IntegrityError, SQLAlchemyError, ValueError) as exc:
            error_code = (
                exc.code if isinstance(exc, ReflowException) else type(exc).__name__
            )
            safe_message = (
                exc.message
                if isinstance(exc, ReflowException)
                else f"Import transaction rolled back due to {type(exc).__name__}."
            )
            final_status = "rolled_back" if mode == "replace" else "failed"

            # Phase C: Persist structured failure audit safely outside rolled-back transaction.
            with session_scope(engine=engine) as err_session:
                err_repo = ImportAuditRepository(err_session)
                err_repo.record_error(
                    import_job_id=job_id,
                    entity_type=scope,
                    error_code=error_code,
                    message=safe_message,
                    severity="error",
                )
                err_repo.finalize_job(
                    job_id,
                    status=final_status,
                    total_rows=total_rows,
                    inserted_count=0,
                    updated_count=0,
                    skipped_count=0,
                    failed_count=max(1, total_rows),
                    warning_count=warning_count,
                    summary_json={
                        "error_code": error_code,
                        "rolled_back": True,
                    },
                )

            return ImportExecutionResult(
                import_job_id=str(job_id),
                dataset_scope=scope,
                import_mode=mode,
                status=final_status,
                committed=False,
                graph_refresh_required=False,
                total_rows=total_rows,
                inserted_count=0,
                updated_count=0,
                skipped_count=0,
                failed_count=max(1, total_rows),
                warning_count=warning_count,
                deleted_count=0,
                error_message=safe_message,
            )


__all__ = [
    "EntityImportCounts",
    "ImportDatasetPayload",
    "ImportExecutionResult",
    "ImportFindingInput",
    "ImportPersistenceError",
    "execute_transactional_import",
]
