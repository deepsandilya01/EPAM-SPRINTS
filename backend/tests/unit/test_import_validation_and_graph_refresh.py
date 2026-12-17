"""Unit tests for Aadee's independent Sprint 3 validation and graph refresh modules."""

from __future__ import annotations

import pytest

from backend.app.domain.graph.builder import build_graph_from_records
from backend.app.domain.graph.db_loader import (
    load_graph_from_committed_records,
    records_to_raw_graph_dict,
)
from backend.app.domain.importing.validator import build_preview_summary, validate_import_sheets
from backend.app.models.importing import ImportPreviewSummary
from backend.app.services.graph_service import GraphService


def test_validator_passes_valid_sheets_and_builds_preview():
    sheets = {
        "suppliers": [
            {"__row_number__": 2, "supplier_id": "SUP-10", "name": "Nova Supply", "recovery_lead_time_hours": 4.0},
        ],
        "parts": [
            {"__row_number__": 2, "part_id": "PART-10", "name": "Controller Chip", "stock_on_hand": 0, "hourly_consumption_units": 1.0},
        ],
        "products": [
            {"__row_number__": 2, "product_id": "PROD-10", "name": "Edge Gateway"},
        ],
        "supplies": [
            {"__row_number__": 2, "supplier_id": "SUP-10", "part_id": "PART-10"},
        ],
        "bom": [
            {"__row_number__": 2, "part_id": "PART-10", "product_id": "PROD-10", "quantity_per_unit": 2},
        ],
        "orders": [
            {"__row_number__": 2, "order_id": "ORD-100", "product_id": "PROD-10", "quantity": 5, "delivery_deadline_hours": 24},
        ],
    }

    errors, warnings = validate_import_sheets(sheets)
    assert errors == []
    assert len(warnings) == 1
    assert warnings[0].code == "ZERO_STOCK_WARNING"

    preview = build_preview_summary(sheets, errors, warnings, import_id="IMP-TEST", filename="supply.xlsx")
    assert isinstance(preview, ImportPreviewSummary)
    assert preview.can_execute is True
    assert preview.total_incoming_rows == 6
    assert preview.blocking_error_count == 0
    assert preview.warning_count == 1

    strict_preview = build_preview_summary(sheets, errors, warnings, strict_warnings=True)
    assert strict_preview.can_execute is False


def test_validator_catches_field_uniqueness_fk_and_cycle_errors():
    sheets = {
        "suppliers": [
            {"__row_number__": 2, "supplier_id": "SUP-01", "name": "Dup A", "recovery_lead_time_hours": -2},
            {"__row_number__": 3, "supplier_id": "SUP-01", "name": "Dup B", "recovery_lead_time_hours": "bad"},
            {"__row_number__": 4, "name": "Missing ID"},
        ],
        "orders": [
            {"__row_number__": 2, "order_id": "ORD-99", "product_id": "PROD-UNKNOWN"},
        ],
        "supplies": [
            {"__row_number__": 2, "supplier_id": "NODE-A", "part_id": "NODE-B"},
        ],
        "bom": [
            {"__row_number__": 2, "part_id": "NODE-B", "product_id": "NODE-A"},
        ],
    }

    errors, _warnings = validate_import_sheets(sheets)
    codes = {e.code for e in errors}
    assert "NEGATIVE_VALUE" in codes
    assert "INVALID_NUMBER" in codes
    assert "DUPLICATE_ID" in codes
    assert "MISSING_PRIMARY_ID" in codes
    assert "FOREIGN_KEY_VIOLATION" in codes
    assert "CYCLE_DETECTED" in codes


def test_db_loader_supports_orm_like_objects_and_builds_graph():
    class OrmRow:
        def __init__(self, **kwargs):
            self._sa_instance_state = object()
            for k, v in kwargs.items():
                setattr(self, k, v)

    records = {
        "suppliers": [OrmRow(supplier_id="SUP-01", name="Apex")],
        "parts": [OrmRow(part_id="PART-01", name="Board", stock_on_hand=50)],
        "products": [OrmRow(product_id="PROD-01", name="Unit")],
        "orders": [OrmRow(order_id="ORD-01", product_id="PROD-01", quantity=10)],
        "supplies": [OrmRow(supplier_id="SUP-01", part_id="PART-01")],
        "bom": [OrmRow(part_id="PART-01", product_id="PROD-01")],
    }

    raw = records_to_raw_graph_dict(records)
    assert len(raw["nodes"]["suppliers"]) == 1
    assert len(raw["edges"]["fulfills"]) == 1

    g1 = load_graph_from_committed_records(records)
    g2 = build_graph_from_records(records)
    assert g1.number_of_nodes() == 4
    assert g1.number_of_edges() == 3
    assert g2.number_of_nodes() == 4


def test_graph_service_refresh_is_atomic_on_invalid_or_cyclic_data():
    svc = GraphService(use_database=False)
    assert svc.get_graph().number_of_nodes() == 19

    # Invalid/cyclic payload must raise and leave the baseline 19-node graph intact (IMP-11)
    cyclic_payload = {
        "nodes": {
            "suppliers": [{"id": "SUP-X", "kind": "supplier", "name": "Bad Sup"}],
            "parts": [{"id": "PART-X", "kind": "part", "name": "Bad Part"}],
            "products": [],
            "orders": [],
        },
        "edges": {
            "supplies": [{"source": "SUP-X", "target": "PART-X", "relation": "SUPPLIES"}],
            "used_in": [{"source": "PART-X", "target": "SUP-X", "relation": "USED_IN"}],
            "fulfills": [],
        },
    }

    with pytest.raises(ValueError, match="Refusing graph refresh"):
        svc.refresh_from_committed_data(cyclic_payload)

    assert svc.get_graph().number_of_nodes() == 19
    assert svc.get_graph().number_of_edges() == 21

    # Valid committed payload refreshes cleanly
    valid_payload = {
        "suppliers": [{"supplier_id": "SUP-A", "name": "Clean Supplier"}],
        "parts": [{"part_id": "PART-A", "name": "Clean Part"}],
        "products": [{"product_id": "PROD-A", "name": "Clean Product"}],
        "orders": [{"order_id": "ORD-A", "product_id": "PROD-A"}],
        "supplies": [{"supplier_id": "SUP-A", "part_id": "PART-A"}],
        "bom": [{"part_id": "PART-A", "product_id": "PROD-A"}],
    }
    res = svc.refresh_from_committed_data(valid_payload)
    assert res == {"refreshed": True, "node_count": 4, "edge_count": 3}
    assert svc.get_graph().number_of_nodes() == 4
    assert svc.get_graph().number_of_edges() == 3


def test_validator_and_db_loader_support_postgres_entity_names_and_code_keys():
    """Validator, db_loader, and ImportService map DB table/column names cleanly."""
    import uuid

    from backend.app.services.import_service import ImportService

    db_sheets = {
        "suppliers": [
            {"__row_number__": 2, "supplier_code": "SUP-20", "name": "Deccan Metals"},
        ],
        "materials": [
            {"__row_number__": 2, "material_code": "PART-20", "name": "Alloy Plate", "stock_on_hand": 25},
        ],
        "products": [
            {"__row_number__": 2, "product_code": "PROD-20", "name": "Housing Assembly"},
        ],
        "supplier_materials": [
            {"__row_number__": 2, "supplier_code": "SUP-20", "material_code": "PART-20", "lead_time_hours": 12},
        ],
        "bom_items": [
            {"__row_number__": 2, "material_code": "PART-20", "product_code": "PROD-20", "quantity_per_unit": 2},
        ],
        "orders": [
            {"__row_number__": 2, "order_code": "ORD-200", "product_code": "PROD-20", "quantity": 4, "delivery_deadline_hours": 24},
        ],
    }

    errors, warnings = validate_import_sheets(db_sheets)
    assert errors == []
    assert warnings == []

    # Simulate ORM objects carrying UUID primary keys alongside *_code business keys
    class OrmWithUuid:
        def __init__(self, **kwargs):
            self._sa_instance_state = object()
            self.id = uuid.uuid4()
            for k, v in kwargs.items():
                setattr(self, k, v)

    orm_records = {
        "suppliers": [OrmWithUuid(supplier_code="SUP-20", name="Deccan Metals")],
        "materials": [OrmWithUuid(material_code="PART-20", name="Alloy Plate", stock_on_hand=25)],
        "products": [OrmWithUuid(product_code="PROD-20", name="Housing Assembly")],
        "orders": [OrmWithUuid(order_code="ORD-200", product_code="PROD-20", quantity=4)],
        "supplier_materials": [OrmWithUuid(supplier_code="SUP-20", material_code="PART-20")],
        "bom_items": [OrmWithUuid(material_code="PART-20", product_code="PROD-20")],
    }
    graph = load_graph_from_committed_records(orm_records)
    assert set(graph.nodes) == {"SUP-20", "PART-20", "PROD-20", "ORD-200"}
    assert graph.number_of_edges() == 3

    svc = ImportService()
    payload = svc.build_database_import_payload(db_sheets)
    assert len(payload.suppliers) == 1 and payload.suppliers[0]["supplier_code"] == "SUP-20"
    assert len(payload.materials) == 1 and payload.materials[0]["material_code"] == "PART-20"
    assert len(payload.supplier_materials) == 1 and payload.supplier_materials[0]["material_code"] == "PART-20"
    assert len(payload.boms) == 1 and payload.boms[0]["product_code"] == "PROD-20"
    assert len(payload.bom_items) == 1 and payload.bom_items[0]["material_code"] == "PART-20"
