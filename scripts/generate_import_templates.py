"""
Project: RE:Flow
Sprint: 3
File: scripts/generate_import_templates.py

Primary Owner: Divyanshu Jain
Role: CSV/XLSX Parsing & Normalization (IMP-02, IMP-03, IMP-04)

Purpose:
Deterministically generate official sample CSV files and the multi-sheet
``reflow_import_template.xlsx`` workbook under ``backend/app/data/templates/``
from ``backend/app/importing/templates.py``.
"""

from __future__ import annotations

import csv
import pathlib
import sys
from typing import Any, Dict, List

import openpyxl
from openpyxl.styles import Font

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.domain.importing.templates import (  # noqa: E402
    ENTITY_ORDER,
    ENTITY_SPECS,
    expected_headers,
)

TEMPLATES_DIR = REPO_ROOT / "backend" / "app" / "data" / "templates"


def _build_sample_dataset() -> Dict[str, List[Dict[str, Any]]]:
    """Return realistic, internally consistent Sprint 2/3 aligned template rows."""
    return {
        "warehouses": [
            {
                "warehouse_id": "WH-01",
                "name": "Pune Central Hub",
                "location": "Pune, MH",
                "is_active": True,
            },
            {
                "warehouse_id": "WH-02",
                "name": "Indore Buffer Depot",
                "location": "Indore, MP",
                "is_active": True,
            },
        ],
        "suppliers": [
            {
                "supplier_id": "SUP-01",
                "name": "Apex Components",
                "label": "Apex Components",
                "location": "Pune",
                "note": "Primary supplier, electronics",
                "recovery_lead_time_hours": 5.0,
                "is_active": True,
            },
            {
                "supplier_id": "SUP-02",
                "name": "Bharat Precision Parts",
                "label": "Bharat Precision Parts",
                "location": "Indore",
                "note": "Primary supplier, mechanical",
                "recovery_lead_time_hours": 6.0,
                "is_active": True,
            },
        ],
        "materials": [
            {
                "material_id": "PART-01",
                "name": "Control Board",
                "label": "Control Board",
                "unit": "pcs",
                "stock_on_hand": 120,
                "daily_consumption": 20,
                "days_of_supply": 6.0,
                "initial_stock_units": 120.0,
                "hourly_consumption_units": 0.8333,
            },
            {
                "material_id": "PART-02",
                "name": "Battery Cell Pack",
                "label": "Battery Cell Pack",
                "unit": "pcs",
                "stock_on_hand": 200,
                "daily_consumption": 25,
                "days_of_supply": 8.0,
                "initial_stock_units": 200.0,
                "hourly_consumption_units": 1.0417,
            },
            {
                "material_id": "PART-03",
                "name": "Motor Assembly",
                "label": "Motor Assembly",
                "unit": "pcs",
                "stock_on_hand": 80,
                "daily_consumption": 10,
                "days_of_supply": 8.0,
                "initial_stock_units": 80.0,
                "hourly_consumption_units": 0.4167,
            },
            {
                "material_id": "PART-04",
                "name": "Casing",
                "label": "Casing",
                "unit": "pcs",
                "stock_on_hand": 150,
                "daily_consumption": 15,
                "days_of_supply": 10.0,
                "initial_stock_units": 150.0,
                "hourly_consumption_units": 0.625,
            },
            {
                "material_id": "PART-05",
                "name": "Wiring Harness",
                "label": "Wiring Harness",
                "unit": "pcs",
                "stock_on_hand": 10,
                "daily_consumption": 30,
                "days_of_supply": 0.33,
                "initial_stock_units": 10.0,
                "hourly_consumption_units": 1.25,
            },
        ],
        "products": [
            {
                "product_id": "PROD-01",
                "name": "Smart Controller Unit",
                "label": "Smart Controller Unit",
                "parts_needed": "PART-01 x1, PART-02 x1, PART-05 x2",
            },
            {
                "product_id": "PROD-02",
                "name": "Motor Drive Unit",
                "label": "Motor Drive Unit",
                "parts_needed": "PART-03 x1, PART-04 x1",
            },
        ],
        "customers": [
            {"customer_id": "CUST-01", "name": "Meridian Retail"},
            {"customer_id": "CUST-02", "name": "Zenith Electronics"},
            {"customer_id": "CUST-03", "name": "Northwind Traders"},
            {"customer_id": "CUST-04", "name": "Orbit Logistics"},
            {"customer_id": "CUST-05", "name": "Lumen Systems"},
            {"customer_id": "CUST-06", "name": "Atlas Industries"},
            {"customer_id": "CUST-07", "name": "Kestrel Automation"},
        ],
        "production_units": [
            {
                "production_unit_id": "UNIT-01",
                "name": "Controller Assembly Line A",
                "location": "Pune Plant 1",
                "capacity_per_hour": 12.0,
                "is_active": True,
            },
            {
                "production_unit_id": "UNIT-02",
                "name": "Drive Integration Line B",
                "location": "Indore Plant 2",
                "capacity_per_hour": 8.5,
                "is_active": True,
            },
        ],
        "supplier_materials": [
            {
                "supplier_id": "SUP-01",
                "material_id": "PART-01",
                "lead_time_hours": 24,
                "max_capacity_units_per_day": 100,
                "unit_cost": "28.0000",
                "min_order_qty": 10,
                "is_primary": True,
            },
            {
                "supplier_id": "SUP-01",
                "material_id": "PART-02",
                "lead_time_hours": 24,
                "max_capacity_units_per_day": 150,
                "unit_cost": "19.5000",
                "min_order_qty": 20,
                "is_primary": True,
            },
            {
                "supplier_id": "SUP-01",
                "material_id": "PART-05",
                "lead_time_hours": 18,
                "max_capacity_units_per_day": 200,
                "unit_cost": "12.0000",
                "min_order_qty": 25,
                "is_primary": True,
            },
            {
                "supplier_id": "SUP-02",
                "material_id": "PART-03",
                "lead_time_hours": 36,
                "max_capacity_units_per_day": 80,
                "unit_cost": "45.0000",
                "min_order_qty": 5,
                "is_primary": True,
            },
            {
                "supplier_id": "SUP-02",
                "material_id": "PART-04",
                "lead_time_hours": 30,
                "max_capacity_units_per_day": 120,
                "unit_cost": "15.7500",
                "min_order_qty": 10,
                "is_primary": True,
            },
            {
                "supplier_id": "SUP-02",
                "material_id": "PART-05",
                "lead_time_hours": 36,
                "max_capacity_units_per_day": 120,
                "unit_cost": "14.0000",
                "min_order_qty": 25,
                "is_primary": False,
            },
        ],
        "bom": [
            {
                "product_id": "PROD-01",
                "material_id": "PART-01",
                "required_quantity": 1,
                "version": "v1",
                "bom_id": "BOM-PROD-01-V1",
                "is_active": True,
            },
            {
                "product_id": "PROD-01",
                "material_id": "PART-02",
                "required_quantity": 1,
                "version": "v1",
                "bom_id": "BOM-PROD-01-V1",
                "is_active": True,
            },
            {
                "product_id": "PROD-01",
                "material_id": "PART-05",
                "required_quantity": 2,
                "version": "v1",
                "bom_id": "BOM-PROD-01-V1",
                "is_active": True,
            },
            {
                "product_id": "PROD-02",
                "material_id": "PART-03",
                "required_quantity": 1,
                "version": "v1",
                "bom_id": "BOM-PROD-02-V1",
                "is_active": True,
            },
            {
                "product_id": "PROD-02",
                "material_id": "PART-04",
                "required_quantity": 1,
                "version": "v1",
                "bom_id": "BOM-PROD-02-V1",
                "is_active": True,
            },
        ],
        "inventory": [
            {
                "warehouse_id": "WH-01",
                "item_type": "material",
                "item_id": "PART-01",
                "quantity": 120.0,
                "reserved_qty": 20.0,
                "damaged_qty": 0.0,
                "inventory_id": "INV-WH01-PART01",
            },
            {
                "warehouse_id": "WH-01",
                "item_type": "material",
                "item_id": "PART-05",
                "quantity": 10.0,
                "reserved_qty": 0.0,
                "damaged_qty": 0.0,
                "inventory_id": "INV-WH01-PART05",
            },
            {
                "warehouse_id": "WH-02",
                "item_type": "material",
                "item_id": "PART-03",
                "quantity": 80.0,
                "reserved_qty": 10.0,
                "damaged_qty": 2.0,
                "inventory_id": "INV-WH02-PART03",
            },
            {
                "warehouse_id": "WH-01",
                "item_type": "product",
                "item_id": "PROD-01",
                "quantity": 15.0,
                "reserved_qty": 5.0,
                "damaged_qty": 0.0,
                "inventory_id": "INV-WH01-PROD01",
            },
        ],
        "orders": [
            {
                "order_id": "ORD-01",
                "customer_id": "CUST-01",
                "label": "Order ORD-01 (Meridian Retail)",
                "deadline_date": "2026-11-05",
                "delivery_deadline_hours": 10.0,
                "priority": 5,
                "status": "PENDING",
            },
            {
                "order_id": "ORD-02",
                "customer_id": "CUST-02",
                "label": "Order ORD-02 (Zenith Electronics)",
                "deadline_date": "2026-11-07",
                "delivery_deadline_hours": 12.0,
                "priority": 4,
                "status": "PENDING",
            },
            {
                "order_id": "ORD-03",
                "customer_id": "CUST-03",
                "label": "Order ORD-03 (Northwind Traders)",
                "deadline_date": "2026-11-10",
                "delivery_deadline_hours": 36.0,
                "priority": 3,
                "status": "PENDING",
            },
            {
                "order_id": "ORD-04",
                "customer_id": "CUST-04",
                "label": "Order ORD-04 (Orbit Logistics)",
                "deadline_date": "2026-11-12",
                "delivery_deadline_hours": 48.0,
                "priority": 3,
                "status": "PENDING",
            },
            {
                "order_id": "ORD-05",
                "customer_id": "CUST-01",
                "label": "Order ORD-05 (Meridian Retail)",
                "deadline_date": "2026-11-15",
                "delivery_deadline_hours": 72.0,
                "priority": 2,
                "status": "PENDING",
            },
            {
                "order_id": "ORD-06",
                "customer_id": "CUST-05",
                "label": "Order ORD-06 (Lumen Systems)",
                "deadline_date": "2026-11-20",
                "delivery_deadline_hours": 96.0,
                "priority": 2,
                "status": "PENDING",
            },
            {
                "order_id": "ORD-07",
                "customer_id": "CUST-06",
                "label": "Order ORD-07 (Atlas Industries)",
                "deadline_date": "2026-11-06",
                "delivery_deadline_hours": 14.0,
                "priority": 4,
                "status": "PENDING",
            },
            {
                "order_id": "ORD-08",
                "customer_id": "CUST-07",
                "label": "Order ORD-08 (Kestrel Automation)",
                "deadline_date": "2026-11-09",
                "delivery_deadline_hours": 24.0,
                "priority": 3,
                "status": "PENDING",
            },
            {
                "order_id": "ORD-09",
                "customer_id": "CUST-03",
                "label": "Order ORD-09 (Northwind Traders)",
                "deadline_date": "2026-11-14",
                "delivery_deadline_hours": 50.0,
                "priority": 2,
                "status": "PENDING",
            },
            {
                "order_id": "ORD-10",
                "customer_id": "CUST-04",
                "label": "Order ORD-10 (Orbit Logistics)",
                "deadline_date": "2026-11-18",
                "delivery_deadline_hours": 120.0,
                "priority": 1,
                "status": "PENDING",
            },
        ],
        "order_lines": [
            {
                "order_line_id": "ORD-01-L01",
                "order_id": "ORD-01",
                "product_id": "PROD-01",
                "ordered_quantity": 40,
                "line_number": 1,
                "priority": 5,
                "deadline_date": "2026-11-05",
                "delivery_deadline_hours": 10.0,
            },
            {
                "order_line_id": "ORD-02-L01",
                "order_id": "ORD-02",
                "product_id": "PROD-01",
                "ordered_quantity": 25,
                "line_number": 1,
                "priority": 4,
                "deadline_date": "2026-11-07",
                "delivery_deadline_hours": 12.0,
            },
            {
                "order_line_id": "ORD-03-L01",
                "order_id": "ORD-03",
                "product_id": "PROD-01",
                "ordered_quantity": 60,
                "line_number": 1,
                "priority": 3,
                "deadline_date": "2026-11-10",
                "delivery_deadline_hours": 36.0,
            },
            {
                "order_line_id": "ORD-04-L01",
                "order_id": "ORD-04",
                "product_id": "PROD-01",
                "ordered_quantity": 15,
                "line_number": 1,
                "priority": 3,
                "deadline_date": "2026-11-12",
                "delivery_deadline_hours": 48.0,
            },
            {
                "order_line_id": "ORD-05-L01",
                "order_id": "ORD-05",
                "product_id": "PROD-01",
                "ordered_quantity": 30,
                "line_number": 1,
                "priority": 2,
                "deadline_date": "2026-11-15",
                "delivery_deadline_hours": 72.0,
            },
            {
                "order_line_id": "ORD-06-L01",
                "order_id": "ORD-06",
                "product_id": "PROD-01",
                "ordered_quantity": 50,
                "line_number": 1,
                "priority": 2,
                "deadline_date": "2026-11-20",
                "delivery_deadline_hours": 96.0,
            },
            {
                "order_line_id": "ORD-07-L01",
                "order_id": "ORD-07",
                "product_id": "PROD-02",
                "ordered_quantity": 20,
                "line_number": 1,
                "priority": 4,
                "deadline_date": "2026-11-06",
                "delivery_deadline_hours": 14.0,
            },
            {
                "order_line_id": "ORD-08-L01",
                "order_id": "ORD-08",
                "product_id": "PROD-02",
                "ordered_quantity": 35,
                "line_number": 1,
                "priority": 3,
                "deadline_date": "2026-11-09",
                "delivery_deadline_hours": 24.0,
            },
            {
                "order_line_id": "ORD-09-L01",
                "order_id": "ORD-09",
                "product_id": "PROD-02",
                "ordered_quantity": 10,
                "line_number": 1,
                "priority": 2,
                "deadline_date": "2026-11-14",
                "delivery_deadline_hours": 50.0,
            },
            {
                "order_line_id": "ORD-10-L01",
                "order_id": "ORD-10",
                "product_id": "PROD-02",
                "ordered_quantity": 25,
                "line_number": 1,
                "priority": 1,
                "deadline_date": "2026-11-18",
                "delivery_deadline_hours": 120.0,
            },
        ],
    }


def _csv_headers_for_entity(entity_key: str) -> List[str]:
    # Omit legacy-only Orders columns from the clean template files.
    headers = expected_headers(entity_key)
    if entity_key == "orders":
        return [h for h in headers if h not in {"product_id", "quantity"}]
    return headers


def generate_templates(output_dir: pathlib.Path = TEMPLATES_DIR) -> pathlib.Path:
    """Write all CSV sample templates and ``reflow_import_template.xlsx``."""
    output_dir.mkdir(parents=True, exist_ok=True)
    dataset = _build_sample_dataset()

    # 1. Write individual UTF-8 CSV files per entity.
    for entity_key in ENTITY_ORDER:
        spec = ENTITY_SPECS[entity_key]
        headers = _csv_headers_for_entity(entity_key)
        csv_path = output_dir / spec.csv_filename
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(headers)
            for row in dataset[entity_key]:
                writer.writerow([row.get(col, "") for col in headers])

    # 2. Write multi-sheet Excel workbook with Instructions + bold frozen headers.
    wb = openpyxl.Workbook()
    instructions_ws = wb.active
    instructions_ws.title = "Instructions"
    bold_font = Font(bold=True)

    instructions_ws.append(
        ["Sheet Name", "CSV Filename", "Required Sheet", "Column Name", "Type", "Required", "Allowed Values / Aliases"]
    )
    for cell in instructions_ws[1]:
        cell.font = bold_font
    instructions_ws.freeze_panes = "A2"

    for entity_key in ENTITY_ORDER:
        spec = ENTITY_SPECS[entity_key]
        headers = _csv_headers_for_entity(entity_key)
        header_set = set(headers)
        for field_spec in spec.fields:
            if field_spec.name not in header_set:
                continue
            notes_parts: List[str] = []
            if field_spec.allowed_values:
                notes_parts.append(f"allowed: {', '.join(field_spec.allowed_values)}")
            if field_spec.aliases:
                notes_parts.append(f"aliases: {', '.join(field_spec.aliases)}")
            instructions_ws.append(
                [
                    spec.sheet_name,
                    spec.csv_filename,
                    "Yes" if spec.required_sheet else "Optional",
                    field_spec.name,
                    field_spec.type.value,
                    "Yes" if field_spec.required else "No",
                    "; ".join(notes_parts),
                ]
            )

        ws = wb.create_sheet(title=spec.sheet_name)
        ws.append(headers)
        for cell in ws[1]:
            cell.font = bold_font
        ws.freeze_panes = "A2"

        for row in dataset[entity_key]:
            ws.append([row.get(col) for col in headers])

    xlsx_path = output_dir / "reflow_import_template.xlsx"
    wb.save(xlsx_path)
    wb.close()
    return xlsx_path


def main() -> None:
    """CLI entrypoint to regenerate official CSV and XLSX import templates."""
    xlsx_path = generate_templates()
    print(f"Generated import templates in {xlsx_path.parent}")


if __name__ == "__main__":
    main()
