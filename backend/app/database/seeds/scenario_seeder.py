"""Idempotent JSON-to-PostgreSQL seeder for canonical scenario_dataset.json."""

from __future__ import annotations

import copy
import hashlib
import pathlib
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.exceptions import ReflowException
from backend.app.data.loader import load_scenario_dataset
from backend.app.database.models import (
    BOM,
    BOMItem,
    Customer,
    ImportJob,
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
from backend.app.database.session import session_scope


class SeedValidationError(ReflowException):
    """Raised when the source JSON dataset violates relational seed invariants."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="SEED_VALIDATION_ERROR", details=details)


@dataclass
class SeedEntityCounts:
    """Per-entity record outcome counters for a seed execution."""

    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    failed: int = 0

    def to_dict(self) -> dict[str, int]:
        return asdict(self)


@dataclass
class SeedReport:
    """Structured report detailing counts, preserved JSON blocks, and verification."""

    by_entity: dict[str, SeedEntityCounts] = field(default_factory=dict)
    preserved_metadata: dict[str, Any] = field(default_factory=dict)
    preserved_simulation: dict[str, Any] = field(default_factory=dict)
    preserved_recovery_options: dict[str, Any] = field(default_factory=dict)
    unmapped_fields: dict[str, Any] = field(default_factory=dict)
    empty_approved_tables: list[str] = field(
        default_factory=lambda: ["warehouses", "inventory", "production_units"]
    )
    relationship_check: dict[str, Any] = field(default_factory=dict)
    audit_job_id: str | None = None

    def _sum(self, attr: str) -> int:
        return sum(getattr(counts, attr) for counts in self.by_entity.values())

    @property
    def inserted(self) -> int:
        return self._sum("inserted")

    @property
    def updated(self) -> int:
        return self._sum("updated")

    @property
    def skipped(self) -> int:
        return self._sum("skipped")

    @property
    def failed(self) -> int:
        return self._sum("failed")

    def to_dict(self) -> dict[str, Any]:
        return {
            "totals": {
                "inserted": self.inserted,
                "updated": self.updated,
                "skipped": self.skipped,
                "failed": self.failed,
            },
            "by_entity": {k: v.to_dict() for k, v in self.by_entity.items()},
            "preserved_metadata": self.preserved_metadata,
            "preserved_simulation": self.preserved_simulation,
            "unmapped_fields": self.unmapped_fields,
            "empty_approved_tables": list(self.empty_approved_tables),
            "relationship_check": self.relationship_check,
            "audit_job_id": self.audit_job_id,
        }


def derive_customer_code(customer_name: str) -> str:
    """Build a deterministic, collision-resistant business code from a customer name.

    Combines a human-readable uppercase slug prefix with a deterministic 6-hex
    SHA-256 digest of the stripped customer name so punctuation variants
    (e.g. ``Acme & Co`` vs ``Acme - Co``) and >50-char names never collide.
    """
    raw = customer_name.strip()
    if not raw:
        raise SeedValidationError("Customer name cannot be empty when deriving customer_code.")
    cleaned = re.sub(r"[^A-Z0-9]+", "-", raw.upper()).strip("-")
    slug_part = (cleaned or "CUSTOMER")[:52].rstrip("-")
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:6].upper()
    return f"CUST-{slug_part}-{digest}"


def _extract_node_code(item: dict[str, Any], *keys: str) -> str:
    for key in keys:
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    raise SeedValidationError(
        f"Missing required business identifier among keys {keys}.",
        details={"item_keys": sorted(item.keys())},
    )


def _parse_iso_date(raw_date: Any) -> date | None:
    if raw_date is None or str(raw_date).strip() == "":
        return None
    if isinstance(raw_date, date) and not isinstance(raw_date, datetime):
        return raw_date
    try:
        return date.fromisoformat(str(raw_date).strip())
    except ValueError as exc:
        raise SeedValidationError(
            f"Invalid ISO deadline date '{raw_date}'.",
            details={"deadline": raw_date},
        ) from exc


def inspect_json_field_mapping(dataset: dict[str, Any]) -> dict[str, Any]:
    """Document JSON fields preserved, derived, or outside relational columns."""
    nodes = dataset.get("nodes", {})
    edges = dataset.get("edges", {})

    known_supplier = {
        "id", "supplier_id", "name", "label", "location", "note", "recovery_lead_time_hours", "kind"
    }
    known_part = {
        "id", "part_id", "name", "label", "stock_on_hand", "daily_consumption",
        "days_of_supply", "initial_stock_units", "hourly_consumption_units", "kind", "unit"
    }
    known_product = {"id", "product_id", "name", "label", "parts_needed", "kind"}
    known_order = {
        "id", "order_id", "customer", "product_id", "quantity", "deadline",
        "delivery_deadline_hours", "label", "priority", "kind"
    }
    known_supplies = {
        "source", "target", "from_supplier", "to_part", "lead_time_hours",
        "max_capacity_units_per_day", "unit_cost", "min_order_qty", "relation"
    }
    known_used_in = {
        "source", "target", "from_part", "to_product", "quantity_per_unit",
        "quantity_per_product", "relation"
    }
    known_fulfills = {"source", "target", "from_product", "to_order", "relation"}

    extra_fields: dict[str, list[str]] = {}
    checks = [
        ("suppliers", nodes.get("suppliers", []), known_supplier),
        ("parts", nodes.get("parts", []), known_part),
        ("products", nodes.get("products", []), known_product),
        ("orders", nodes.get("orders", []), known_order),
        ("supplies", edges.get("supplies", []), known_supplies),
        ("used_in", edges.get("used_in", []), known_used_in),
        ("fulfills", edges.get("fulfills", []), known_fulfills),
    ]
    for group_name, items, known in checks:
        observed = {k for item in items for k in item.keys()} - known
        if observed:
            extra_fields[group_name] = sorted(observed)

    return {
        "top_level_non_table_blocks": [k for k in dataset.keys() if k not in {"nodes", "edges"}],
        "graph_only_and_redundant_keys": {
            "nodes": ["kind", "supplier_id", "part_id", "product_id", "order_id"],
            "edges": [
                "relation",
                "from_supplier",
                "to_part",
                "from_part",
                "to_product",
                "from_product",
                "to_order",
                "quantity_per_product",
            ],
        },
        "derived_identifiers": {
            "customers.customer_code": "Derived deterministically from orders[].customer as CUST-<SLUG>",
            "boms.bom_code": "Derived per product from used_in edges as BOM-<PRODUCT_CODE>-V1 (version='v1')",
            "order_lines.order_line_code": "Derived per order as <ORDER_CODE>-L01 (line_number=1)",
        },
        "intentionally_empty_tables": ["warehouses", "inventory", "production_units"],
        "unexpected_extra_source_keys": extra_fields,
    }


def _apply_updates(instance: Any, updates: dict[str, Any]) -> bool:
    """Apply changed attributes onto an ORM instance; return True if any value changed."""
    changed = False
    for attr, new_val in updates.items():
        if getattr(instance, attr) != new_val:
            setattr(instance, attr, new_val)
            changed = True
    return changed


def _validate_dataset_for_seed(dataset: dict[str, Any]) -> None:
    """Validate structure and cross-references before database writes begin."""
    if not isinstance(dataset, dict):
        raise SeedValidationError("Dataset payload must be a JSON object.")

    for required_block in ("nodes", "edges", "simulation"):
        if required_block not in dataset:
            raise SeedValidationError(
                f"Dataset missing required top-level '{required_block}' block."
            )

    nodes = dataset["nodes"]
    edges = dataset["edges"]

    supplier_codes: set[str] = set()
    for sup in nodes.get("suppliers", []):
        code = _extract_node_code(sup, "id", "supplier_id")
        if code in supplier_codes:
            raise SeedValidationError(f"Duplicate supplier_code '{code}' in JSON dataset.")
        supplier_codes.add(code)

    material_codes: set[str] = set()
    for part in nodes.get("parts", []):
        code = _extract_node_code(part, "id", "part_id")
        if code in material_codes:
            raise SeedValidationError(f"Duplicate material_code '{code}' in JSON dataset.")
        material_codes.add(code)

    product_codes: set[str] = set()
    for prod in nodes.get("products", []):
        code = _extract_node_code(prod, "id", "product_id")
        if code in product_codes:
            raise SeedValidationError(f"Duplicate product_code '{code}' in JSON dataset.")
        product_codes.add(code)

    order_codes: set[str] = set()
    order_product_map: dict[str, str] = {}
    for ord_item in nodes.get("orders", []):
        code = _extract_node_code(ord_item, "id", "order_id")
        if code in order_codes:
            raise SeedValidationError(f"Duplicate order_code '{code}' in JSON dataset.")
        order_codes.add(code)
        prod_code = ord_item.get("product_id")
        if prod_code not in product_codes:
            raise SeedValidationError(
                f"Order '{code}' references unknown product_id '{prod_code}'."
            )
        if int(ord_item.get("quantity", 0)) <= 0:
            raise SeedValidationError(
                f"Order '{code}' must have positive quantity, got {ord_item.get('quantity')}."
            )
        if not str(ord_item.get("customer", "")).strip():
            raise SeedValidationError(f"Order '{code}' is missing customer name.")
        order_product_map[code] = str(prod_code)

    for edge in edges.get("supplies", []):
        sup_code = edge.get("source") or edge.get("from_supplier")
        mat_code = edge.get("target") or edge.get("to_part")
        if sup_code not in supplier_codes:
            raise SeedValidationError(
                f"SUPPLIES edge references unknown supplier '{sup_code}'."
            )
        if mat_code not in material_codes:
            raise SeedValidationError(
                f"SUPPLIES edge references unknown material '{mat_code}'."
            )

    for edge in edges.get("used_in", []):
        mat_code = edge.get("source") or edge.get("from_part")
        prod_code = edge.get("target") or edge.get("to_product")
        if mat_code not in material_codes:
            raise SeedValidationError(
                f"USED_IN edge references unknown material '{mat_code}'."
            )
        if prod_code not in product_codes:
            raise SeedValidationError(
                f"USED_IN edge references unknown product '{prod_code}'."
            )
        qty = int(edge.get("quantity_per_unit") or edge.get("quantity_per_product") or 0)
        if qty <= 0:
            raise SeedValidationError(
                f"USED_IN edge {mat_code} -> {prod_code} must have positive quantity_per_unit."
            )

    for edge in edges.get("fulfills", []):
        prod_code = edge.get("source") or edge.get("from_product")
        ord_code = edge.get("target") or edge.get("to_order")
        if prod_code not in product_codes:
            raise SeedValidationError(
                f"FULFILLS edge references unknown product '{prod_code}'."
            )
        if ord_code not in order_codes:
            raise SeedValidationError(
                f"FULFILLS edge references unknown order '{ord_code}'."
            )
        if order_product_map.get(ord_code) != prod_code:
            raise SeedValidationError(
                f"FULFILLS edge {prod_code} -> {ord_code} conflicts with order.product_id "
                f"'{order_product_map.get(ord_code)}'."
            )

    recovery_options = dataset.get("recovery_options") or {}
    if not isinstance(recovery_options, dict):
        raise SeedValidationError("'recovery_options' must be a mapping keyed by material/part code.")
    for part_code, raw_opts in recovery_options.items():
        if part_code not in material_codes:
            raise SeedValidationError(
                f"recovery_options references unknown material '{part_code}'."
            )
        if not isinstance(raw_opts, list):
            raise SeedValidationError(
                f"recovery_options['{part_code}'] must be a list of supplier quote objects."
            )
        seen_opt_suppliers: set[str] = set()
        for opt in raw_opts:
            if not isinstance(opt, dict):
                raise SeedValidationError(
                    f"recovery_options['{part_code}'] entries must be JSON objects."
                )
            sup_code = str(opt.get("supplier_id") or opt.get("supplier_code") or "").strip()
            if not sup_code:
                raise SeedValidationError(
                    f"recovery_options['{part_code}'] entry is missing supplier_id."
                )
            if sup_code in seen_opt_suppliers:
                raise SeedValidationError(
                    f"Duplicate recovery_options supplier '{sup_code}' for material '{part_code}'."
                )
            seen_opt_suppliers.add(sup_code)


def verify_seeded_relationships(session: Session) -> dict[str, Any]:
    """Verify relational row counts and integrity after seeding."""
    counts = {
        "suppliers": session.scalar(select(func.count()).select_from(Supplier)) or 0,
        "materials": session.scalar(select(func.count()).select_from(Material)) or 0,
        "supplier_materials": session.scalar(
            select(func.count()).select_from(SupplierMaterial)
        )
        or 0,
        "products": session.scalar(select(func.count()).select_from(Product)) or 0,
        "boms": session.scalar(select(func.count()).select_from(BOM)) or 0,
        "bom_items": session.scalar(select(func.count()).select_from(BOMItem)) or 0,
        "customers": session.scalar(select(func.count()).select_from(Customer)) or 0,
        "orders": session.scalar(select(func.count()).select_from(Order)) or 0,
        "order_lines": session.scalar(select(func.count()).select_from(OrderLine)) or 0,
        "warehouses": session.scalar(select(func.count()).select_from(Warehouse)) or 0,
        "inventory": session.scalar(select(func.count()).select_from(Inventory)) or 0,
        "production_units": session.scalar(
            select(func.count()).select_from(ProductionUnit)
        )
        or 0,
        "recovery_options": session.scalar(
            select(func.count()).select_from(RecoveryOption)
        )
        or 0,
    }

    orphan_lines = (
        session.scalar(
            select(func.count())
            .select_from(OrderLine)
            .outerjoin(Order, OrderLine.order_id == Order.id)
            .outerjoin(Product, OrderLine.product_id == Product.id)
            .where((Order.id.is_(None)) | (Product.id.is_(None)))
        )
        or 0
    )
    orphan_bom_items = (
        session.scalar(
            select(func.count())
            .select_from(BOMItem)
            .outerjoin(BOM, BOMItem.bom_id == BOM.id)
            .outerjoin(Material, BOMItem.material_id == Material.id)
            .where((BOM.id.is_(None)) | (Material.id.is_(None)))
        )
        or 0
    )
    orphan_recovery_options = (
        session.scalar(
            select(func.count())
            .select_from(RecoveryOption)
            .outerjoin(Material, RecoveryOption.material_id == Material.id)
            .where(Material.id.is_(None))
        )
        or 0
    )

    return {
        "table_counts": counts,
        "orphan_order_lines": orphan_lines,
        "orphan_bom_items": orphan_bom_items,
        "orphan_recovery_options": orphan_recovery_options,
        "empty_tables_preserved": (
            counts["warehouses"] == 0
            and counts["inventory"] == 0
            and counts["production_units"] == 0
        ),
        "valid": (
            orphan_lines == 0
            and orphan_bom_items == 0
            and orphan_recovery_options == 0
        ),
    }


def _seed_entities_into_session(
    session: Session,
    dataset: dict[str, Any],
    report: SeedReport,
) -> None:
    """Upsert all supported JSON entities and edges in FK dependency order."""
    nodes = dataset["nodes"]
    edges = dataset["edges"]

    # 1. Suppliers
    sup_counts = SeedEntityCounts()
    existing_suppliers = {
        s.supplier_code: s for s in session.scalars(select(Supplier)).all()
    }
    supplier_by_code: dict[str, Supplier] = dict(existing_suppliers)
    for raw_sup in nodes.get("suppliers", []):
        code = _extract_node_code(raw_sup, "id", "supplier_id")
        values = {
            "name": str(raw_sup["name"]).strip(),
            "label": str(raw_sup.get("label") or raw_sup["name"]).strip(),
            "location": str(raw_sup.get("location") or "").strip(),
            "note": raw_sup.get("note"),
            "recovery_lead_time_hours": (
                float(raw_sup["recovery_lead_time_hours"])
                if raw_sup.get("recovery_lead_time_hours") is not None
                else None
            ),
            "is_active": True,
        }
        existing = supplier_by_code.get(code)
        if existing is None:
            sup = Supplier(supplier_code=code, **values)
            session.add(sup)
            supplier_by_code[code] = sup
            sup_counts.inserted += 1
        elif _apply_updates(existing, values):
            sup_counts.updated += 1
        else:
            sup_counts.skipped += 1
    report.by_entity["suppliers"] = sup_counts

    # 2. Materials (parts)
    mat_counts = SeedEntityCounts()
    existing_materials = {
        m.material_code: m for m in session.scalars(select(Material)).all()
    }
    material_by_code: dict[str, Material] = dict(existing_materials)
    for raw_part in nodes.get("parts", []):
        code = _extract_node_code(raw_part, "id", "part_id")
        values = {
            "name": str(raw_part["name"]).strip(),
            "label": str(raw_part.get("label") or raw_part["name"]).strip(),
            "unit": raw_part.get("unit"),
            "stock_on_hand": int(raw_part.get("stock_on_hand", 0)),
            "daily_consumption": int(raw_part.get("daily_consumption", 0)),
            "days_of_supply": float(raw_part.get("days_of_supply", 0.0)),
            "initial_stock_units": float(
                raw_part.get("initial_stock_units", raw_part.get("stock_on_hand", 0))
            ),
            "hourly_consumption_units": float(
                raw_part.get(
                    "hourly_consumption_units",
                    float(raw_part.get("daily_consumption", 0)) / 24.0,
                )
            ),
        }
        existing = material_by_code.get(code)
        if existing is None:
            mat = Material(material_code=code, **values)
            session.add(mat)
            material_by_code[code] = mat
            mat_counts.inserted += 1
        elif _apply_updates(existing, values):
            mat_counts.updated += 1
        else:
            mat_counts.skipped += 1
    report.by_entity["materials"] = mat_counts

    # 3. Products
    prod_counts = SeedEntityCounts()
    existing_products = {
        p.product_code: p for p in session.scalars(select(Product)).all()
    }
    product_by_code: dict[str, Product] = dict(existing_products)
    for raw_prod in nodes.get("products", []):
        code = _extract_node_code(raw_prod, "id", "product_id")
        values = {
            "name": str(raw_prod["name"]).strip(),
            "label": str(raw_prod.get("label") or raw_prod["name"]).strip(),
            "parts_needed": raw_prod.get("parts_needed"),
        }
        existing = product_by_code.get(code)
        if existing is None:
            prod = Product(product_code=code, **values)
            session.add(prod)
            product_by_code[code] = prod
            prod_counts.inserted += 1
        elif _apply_updates(existing, values):
            prod_counts.updated += 1
        else:
            prod_counts.skipped += 1
    report.by_entity["products"] = prod_counts

    # 4. Customers (extracted deterministically from orders[].customer)
    cust_counts = SeedEntityCounts()
    existing_customers = {
        c.customer_code: c for c in session.scalars(select(Customer)).all()
    }
    customer_by_code: dict[str, Customer] = dict(existing_customers)
    seen_customer_codes: set[str] = set()
    for raw_ord in nodes.get("orders", []):
        cust_name = str(raw_ord["customer"]).strip()
        cust_code = derive_customer_code(cust_name)
        if cust_code in seen_customer_codes:
            continue
        seen_customer_codes.add(cust_code)
        existing = customer_by_code.get(cust_code)
        if existing is None:
            cust = Customer(customer_code=cust_code, name=cust_name)
            session.add(cust)
            customer_by_code[cust_code] = cust
            cust_counts.inserted += 1
        elif _apply_updates(existing, {"name": cust_name}):
            cust_counts.updated += 1
        else:
            cust_counts.skipped += 1
    report.by_entity["customers"] = cust_counts

    # Flush master entities so UUID primary keys are available for dependent FKs.
    session.flush()

    # 5. SupplierMaterial links (edges.supplies)
    sm_counts = SeedEntityCounts()
    existing_sm = {
        (sm.supplier_id, sm.material_id): sm
        for sm in session.scalars(select(SupplierMaterial)).all()
    }
    for edge in edges.get("supplies", []):
        sup_code = str(edge.get("source") or edge.get("from_supplier")).strip()
        mat_code = str(edge.get("target") or edge.get("to_part")).strip()
        sup = supplier_by_code[sup_code]
        mat = material_by_code[mat_code]
        key = (sup.id, mat.id)
        values = {
            "lead_time_hours": (
                float(edge["lead_time_hours"])
                if edge.get("lead_time_hours") is not None
                else None
            ),
            "max_capacity_units_per_day": (
                int(edge["max_capacity_units_per_day"])
                if edge.get("max_capacity_units_per_day") is not None
                else None
            ),
            "unit_cost": (
                Decimal(str(edge["unit_cost"])).quantize(Decimal("0.0001"))
                if edge.get("unit_cost") is not None
                else None
            ),
            "min_order_qty": edge.get("min_order_qty"),
            "is_primary": True,
        }
        if "available_quantity" in edge:
            values["available_quantity"] = (
                int(edge["available_quantity"])
                if edge["available_quantity"] is not None
                else None
            )
        if "capacity_units" in edge:
            values["capacity_units"] = (
                int(edge["capacity_units"])
                if edge["capacity_units"] is not None
                else None
            )
        if "recovery_unit_cost" in edge:
            values["recovery_unit_cost"] = (
                Decimal(str(edge["recovery_unit_cost"])).quantize(Decimal("0.0001"))
                if edge["recovery_unit_cost"] is not None
                else None
            )
        if "express_available" in edge:
            values["express_available"] = bool(edge["express_available"])
        if "express_lead_time_hours" in edge:
            values["express_lead_time_hours"] = (
                float(edge["express_lead_time_hours"])
                if edge["express_lead_time_hours"] is not None
                else None
            )
        if "express_unit_cost" in edge:
            values["express_unit_cost"] = (
                Decimal(str(edge["express_unit_cost"])).quantize(Decimal("0.0001"))
                if edge["express_unit_cost"] is not None
                else None
            )
        existing = existing_sm.get(key)
        if existing is None:
            sm = SupplierMaterial(supplier_id=sup.id, material_id=mat.id, **values)
            session.add(sm)
            existing_sm[key] = sm
            sm_counts.inserted += 1
        elif _apply_updates(existing, values):
            sm_counts.updated += 1
        else:
            sm_counts.skipped += 1
    report.by_entity["supplier_materials"] = sm_counts

    # 6. BOM headers (one active v1 BOM per product referenced in used_in edges)
    used_in_edges = edges.get("used_in", [])
    products_with_bom = sorted(
        {
            str(edge.get("target") or edge.get("to_product")).strip()
            for edge in used_in_edges
        }
    )
    bom_counts = SeedEntityCounts()
    existing_boms = {b.bom_code: b for b in session.scalars(select(BOM)).all()}
    bom_by_product_code: dict[str, BOM] = {}
    for prod_code in products_with_bom:
        prod = product_by_code[prod_code]
        bom_code = f"BOM-{prod_code}-V1"
        values = {"product_id": prod.id, "version": "v1", "is_active": True}
        existing = existing_boms.get(bom_code)
        if existing is None:
            bom = BOM(bom_code=bom_code, **values)
            session.add(bom)
            existing_boms[bom_code] = bom
            bom_by_product_code[prod_code] = bom
            bom_counts.inserted += 1
        else:
            if _apply_updates(existing, values):
                bom_counts.updated += 1
            else:
                bom_counts.skipped += 1
            bom_by_product_code[prod_code] = existing
    report.by_entity["boms"] = bom_counts

    session.flush()

    # 7. BOMItems (edges.used_in)
    bi_counts = SeedEntityCounts()
    existing_bi = {
        (bi.bom_id, bi.material_id): bi
        for bi in session.scalars(select(BOMItem)).all()
    }
    for edge in used_in_edges:
        mat_code = str(edge.get("source") or edge.get("from_part")).strip()
        prod_code = str(edge.get("target") or edge.get("to_product")).strip()
        bom = bom_by_product_code[prod_code]
        mat = material_by_code[mat_code]
        qty = int(edge.get("quantity_per_unit") or edge.get("quantity_per_product") or 1)
        key = (bom.id, mat.id)
        existing = existing_bi.get(key)
        if existing is None:
            bi = BOMItem(bom_id=bom.id, material_id=mat.id, quantity_per_unit=qty)
            session.add(bi)
            existing_bi[key] = bi
            bi_counts.inserted += 1
        elif _apply_updates(existing, {"quantity_per_unit": qty}):
            bi_counts.updated += 1
        else:
            bi_counts.skipped += 1
    report.by_entity["bom_items"] = bi_counts

    # 8. Orders
    ord_counts = SeedEntityCounts()
    existing_orders = {
        o.order_code: o for o in session.scalars(select(Order)).all()
    }
    order_by_code: dict[str, Order] = dict(existing_orders)
    for raw_ord in nodes.get("orders", []):
        ord_code = _extract_node_code(raw_ord, "id", "order_id")
        cust_code = derive_customer_code(str(raw_ord["customer"]))
        cust = customer_by_code[cust_code]
        values = {
            "customer_id": cust.id,
            "label": raw_ord.get("label") or ord_code,
            "deadline_date": _parse_iso_date(raw_ord.get("deadline")),
            "delivery_deadline_hours": (
                float(raw_ord["delivery_deadline_hours"])
                if raw_ord.get("delivery_deadline_hours") is not None
                else None
            ),
            "priority": (
                int(raw_ord["priority"])
                if raw_ord.get("priority") is not None
                else None
            ),
            "status": "PENDING",
        }
        existing = order_by_code.get(ord_code)
        if existing is None:
            order_obj = Order(order_code=ord_code, **values)
            session.add(order_obj)
            order_by_code[ord_code] = order_obj
            ord_counts.inserted += 1
        elif _apply_updates(existing, values):
            ord_counts.updated += 1
        else:
            ord_counts.skipped += 1
    report.by_entity["orders"] = ord_counts

    session.flush()

    # 9. OrderLines (1 line per JSON order, aligned with edges.fulfills)
    ol_counts = SeedEntityCounts()
    existing_lines = {
        ol.order_line_code: ol for ol in session.scalars(select(OrderLine)).all()
    }
    for raw_ord in nodes.get("orders", []):
        ord_code = _extract_node_code(raw_ord, "id", "order_id")
        order_obj = order_by_code[ord_code]
        prod = product_by_code[str(raw_ord["product_id"]).strip()]
        line_code = f"{ord_code}-L01"
        values = {
            "order_id": order_obj.id,
            "product_id": prod.id,
            "line_number": 1,
            "quantity": int(raw_ord["quantity"]),
            "priority": None,
            "deadline_date": None,
            "delivery_deadline_hours": None,
        }
        existing = existing_lines.get(line_code)
        if existing is None:
            line = OrderLine(order_line_code=line_code, **values)
            session.add(line)
            existing_lines[line_code] = line
            ol_counts.inserted += 1
        elif _apply_updates(existing, values):
            ol_counts.updated += 1
        else:
            ol_counts.skipped += 1
    report.by_entity["order_lines"] = ol_counts

    # 10. RecoveryOptions (approved dataset["recovery_options"] map keyed by material code)
    ro_counts = SeedEntityCounts()
    existing_ro = {
        (ro.material_id, ro.supplier_code): ro
        for ro in session.scalars(select(RecoveryOption)).all()
    }
    raw_recovery_options = dataset.get("recovery_options") or {}
    for part_code, raw_opts in raw_recovery_options.items():
        mat = material_by_code[part_code]
        for opt in raw_opts:
            sup_code = str(opt.get("supplier_id") or opt.get("supplier_code")).strip()
            matched_sup = supplier_by_code.get(sup_code)
            express_avail = bool(opt.get("express_available", False))
            values = {
                "supplier_id": matched_sup.id if matched_sup is not None else None,
                "available_quantity": int(opt["available_quantity"]),
                "capacity_units": int(opt["capacity_units"]),
                "lead_time_hours": float(opt["lead_time_hours"]),
                "unit_cost": Decimal(str(opt["unit_cost"])).quantize(Decimal("0.0001")),
                "express_available": express_avail,
                "express_lead_time_hours": (
                    float(opt["express_lead_time_hours"])
                    if opt.get("express_lead_time_hours") is not None
                    else None
                ),
                "express_unit_cost": (
                    Decimal(str(opt["express_unit_cost"])).quantize(Decimal("0.0001"))
                    if opt.get("express_unit_cost") is not None
                    else None
                ),
                "is_active": bool(opt.get("is_active", True)),
            }
            key = (mat.id, sup_code)
            existing = existing_ro.get(key)
            if existing is None:
                ro = RecoveryOption(
                    material_id=mat.id,
                    supplier_code=sup_code,
                    **values,
                )
                session.add(ro)
                existing_ro[key] = ro
                ro_counts.inserted += 1
            elif _apply_updates(existing, values):
                ro_counts.updated += 1
            else:
                ro_counts.skipped += 1
    report.by_entity["recovery_options"] = ro_counts


def seed_scenario_dataset(
    session: Session,
    dataset: dict[str, Any] | None = None,
    *,
    data_path: str | pathlib.Path | None = None,
    record_audit_job: bool = True,
) -> SeedReport:
    """Idempotently seed canonical scenario data inside the caller's transaction.

    The caller controls commit/rollback (or runs inside ``session_scope()``).
    All database mutations use a nested transaction (SAVEPOINT) when the session
    already has an open transaction so failures never leave partial writes.
    """
    source_data = copy.deepcopy(dataset) if dataset is not None else load_scenario_dataset(data_path)
    _validate_dataset_for_seed(source_data)

    report = SeedReport(
        preserved_metadata=copy.deepcopy(source_data.get("metadata", {})),
        preserved_simulation=copy.deepcopy(source_data.get("simulation", {})),
        preserved_recovery_options=copy.deepcopy(
            source_data.get("recovery_options", {})
        ),
        unmapped_fields=inspect_json_field_mapping(source_data),
    )

    started_at = datetime.now(timezone.utc)
    if session.in_transaction():
        with session.begin_nested():
            _execute_seed_steps(
                session=session,
                source_data=source_data,
                report=report,
                data_path=data_path,
                record_audit_job=record_audit_job,
                started_at=started_at,
            )
    else:
        session.begin()
        try:
            _execute_seed_steps(
                session=session,
                source_data=source_data,
                report=report,
                data_path=data_path,
                record_audit_job=record_audit_job,
                started_at=started_at,
            )
        except Exception:
            session.rollback()
            raise

    return report


def _execute_seed_steps(
    *,
    session: Session,
    source_data: dict[str, Any],
    report: SeedReport,
    data_path: str | pathlib.Path | None,
    record_audit_job: bool,
    started_at: datetime,
) -> None:
    _seed_entities_into_session(session, source_data, report)
    session.flush()
    report.relationship_check = verify_seeded_relationships(session)
    if not report.relationship_check["valid"]:
        raise SeedValidationError(
            "Post-seed relationship integrity check failed.",
            details=report.relationship_check,
        )

    if record_audit_job:
        job_id = uuid.uuid4()
        job = ImportJob(
            id=job_id,
            dataset_scope="canonical_scenario_seed",
            import_mode="update",
            status="completed",
            source_filename=str(pathlib.Path(data_path).name)
            if data_path
            else "scenario_dataset.json",
            file_format="json",
            total_rows=(
                report.inserted + report.updated + report.skipped + report.failed
            ),
            inserted_count=report.inserted,
            updated_count=report.updated,
            skipped_count=report.skipped,
            failed_count=report.failed,
            warning_count=0,
            summary_json={
                "by_entity": {k: v.to_dict() for k, v in report.by_entity.items()},
                "preserved_metadata": report.preserved_metadata,
                "preserved_simulation": report.preserved_simulation,
                "preserved_recovery_options": report.preserved_recovery_options,
                "unmapped_fields": report.unmapped_fields,
            },
            started_at=started_at,
            completed_at=datetime.now(timezone.utc),
        )
        session.add(job)
        session.flush()
        report.audit_job_id = str(job_id)


def run_scenario_seed(
    *,
    engine: Any | None = None,
    dataset: dict[str, Any] | None = None,
    data_path: str | pathlib.Path | None = None,
    record_audit_job: bool = True,
) -> SeedReport:
    """Execute ``seed_scenario_dataset`` inside an atomic commit/rollback scope."""
    with session_scope(engine=engine) as session:
        return seed_scenario_dataset(
            session=session,
            dataset=dataset,
            data_path=data_path,
            record_audit_job=record_audit_job,
        )


__all__ = [
    "SeedEntityCounts",
    "SeedReport",
    "SeedValidationError",
    "derive_customer_code",
    "inspect_json_field_mapping",
    "run_scenario_seed",
    "seed_scenario_dataset",
    "verify_seeded_relationships",
]
