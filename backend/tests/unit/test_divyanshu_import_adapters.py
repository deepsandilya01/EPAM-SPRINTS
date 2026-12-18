"""Additional contract tests for Divyanshu's Sprint 3 import adapters (IMP-02..IMP-04)."""

from backend.app.domain.importing.adapters import (
    to_persistence_payload,
    to_validator_bundle,
    to_validator_sheets,
    validator_entity_key,
)
from backend.app.domain.importing.structured_parser import ParsedEntity, ParseResult


def _result(records, headers=None):
    headers = headers or {}
    entities = {
        key: ParsedEntity(
            entity=key,
            sheet_name=key.title(),
            source_file="sample.xlsx",
            headers=headers.get(key, list(rows[0].keys()) if rows else []),
            records=rows,
            row_count=len(rows),
        )
        for key, rows in records.items()
    }
    return ParseResult(
        status="success",
        entities=entities,
        records=records,
        source_file="sample.xlsx",
        file_type="xlsx",
    )


def test_validator_entity_aliases_are_stable():
    assert validator_entity_key("materials") == "parts"
    assert validator_entity_key("supplier_materials") == "supplies"
    assert validator_entity_key("suppliers") == "suppliers"


def test_validator_adapter_maps_materials_and_supplier_materials_fields():
    result = _result({
        "materials": [{"material_id": "MAT-1", "name": "Board"}],
        "supplier_materials": [{"supplier_id": "SUP-1", "material_id": "MAT-1"}],
    })
    sheets = to_validator_sheets(result)
    assert sheets["parts"][0]["part_id"] == "MAT-1"
    assert sheets["supplies"][0]["from_supplier"] == "SUP-1"
    assert sheets["supplies"][0]["part_id"] == "MAT-1"
    assert sheets["supplies"][0]["to_part"] == "MAT-1"


def test_validator_adapter_maps_bom_inventory_and_order_line_contracts():
    result = _result({
        "bom": [{"product_id": "PROD-1", "material_id": "MAT-1", "required_quantity": 2}],
        "inventory": [
            {"warehouse_id": "WH-1", "item_type": "material", "item_id": "MAT-1", "quantity": 8},
            {"warehouse_id": "WH-1", "item_type": "product", "item_id": "PROD-1", "quantity": 3},
        ],
        "order_lines": [{"order_id": "ORD-1", "product_id": "PROD-1", "ordered_quantity": 4}],
    })
    sheets = to_validator_sheets(result)
    assert sheets["bom"][0]["to_product"] == "PROD-1"
    assert sheets["bom"][0]["from_part"] == "MAT-1"
    assert sheets["bom"][0]["quantity_per_unit"] == 2
    assert sheets["inventory"][0]["inventory_id"] == "WH-1:material:MAT-1"
    assert sheets["inventory"][0]["part_id"] == "MAT-1"
    assert "part_id" not in sheets["inventory"][1]
    assert sheets["inventory"][1]["product_id"] == "PROD-1"
    assert sheets["order_lines"][0]["quantity"] == 4


def test_validator_bundle_returns_compatible_keys_and_headers():
    result = _result(
        {"materials": [{"material_id": "MAT-1", "name": "Board"}],
         "production_units": [{"production_unit_id": "UNIT-1", "name": "Line A"}]},
        {"materials": ["material_id", "name"],
         "production_units": ["production_unit_id", "name"]},
    )
    sheets, headers, display_names = to_validator_bundle(result)
    assert set(sheets) == {"parts", "production_units"}
    assert headers["parts"] == ["part_id", "name"]
    assert headers["production_units"] == ["unit_id", "name"]
    assert display_names == {"parts": "Materials", "production_units": "Production_Units"}


def test_persistence_adapter_applies_supplier_and_material_defaults():
    result = _result({
        "suppliers": [{"supplier_id": "SUP-1", "name": "Apex", "location": None}],
        "materials": [{"material_id": "MAT-1", "name": "Board", "daily_consumption": 24}],
    })
    payload = to_persistence_payload(result)
    assert payload["suppliers"][0]["supplier_code"] == "SUP-1"
    assert payload["suppliers"][0]["label"] == "Apex"
    assert payload["suppliers"][0]["location"] == ""
    assert payload["suppliers"][0]["is_active"] is True
    assert payload["materials"][0]["material_code"] == "MAT-1"
    assert payload["materials"][0]["hourly_consumption_units"] == 1.0
    assert payload["materials"][0]["initial_stock_units"] == 0.0


def test_persistence_adapter_deduplicates_bom_headers_and_numbers_order_lines():
    result = _result({
        "bom": [
            {"product_id": "PROD-1", "material_id": "MAT-1", "required_quantity": 2, "version": "v2"},
            {"product_id": "PROD-1", "material_id": "MAT-2", "required_quantity": 3, "version": "v2"},
        ],
        "order_lines": [
            {"order_line_id": "LINE-1", "order_id": "ORD-1", "product_id": "PROD-1", "ordered_quantity": 2},
            {"order_line_id": "LINE-2", "order_id": "ORD-1", "product_id": "PROD-1", "ordered_quantity": 5},
            {"order_line_id": "LINE-3", "order_id": "ORD-2", "product_id": "PROD-1", "ordered_quantity": 1, "line_number": 7},
        ],
    })
    payload = to_persistence_payload(result)
    assert len(payload["boms"]) == 1
    assert payload["boms"][0]["bom_code"] == "BOM-PROD-1-V2"
    assert [row["bom_code"] for row in payload["bom_items"]] == ["BOM-PROD-1-V2"] * 2
    assert [row["line_number"] for row in payload["order_lines"]] == [1, 2, 7]


def test_persistence_adapter_routes_inventory_to_material_or_product():
    result = _result({"inventory": [
        {"warehouse_id": "WH-1", "item_type": "material", "item_id": "MAT-1", "quantity": 10},
        {"warehouse_id": "WH-1", "item_type": "product", "item_id": "PROD-1", "quantity": 4},
    ]})
    rows = to_persistence_payload(result)["inventory"]
    assert rows[0]["material_code"] == "MAT-1" and rows[0]["product_code"] is None
    assert rows[1]["product_code"] == "PROD-1" and rows[1]["material_code"] is None
