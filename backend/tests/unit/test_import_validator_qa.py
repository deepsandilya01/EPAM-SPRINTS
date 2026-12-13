"""IMP-05 / IMP-06 — field, uniqueness, FK, cross-file validation; blocking-vs-warning and preview counts.

Exercises ``backend.app.importing.validator`` directly (pure functions, no DB, no graph)
plus the service-level contract that blocking errors gate execution.
"""

from __future__ import annotations

import pytest

from backend.app.importing.validator import (
    build_preview_summary,
    extract_record_key,
    validate_import_sheets,
)
from backend.app.schemas.importing import ImportErrorSeverity
from backend.app.services.import_service import ImportService


def _row(n: int, **fields):
    return {"__row_number__": n, **fields}


def _codes(issues):
    return [i.code for i in issues]


# --------------------------------------------------------------------------- #
# Key extraction
# --------------------------------------------------------------------------- #
@pytest.mark.unit
class TestRecordKeys:
    @pytest.mark.parametrize(
        "entity,row,expected",
        [
            ("suppliers", {"supplier_id": " SUP-1 "}, "SUP-1"),
            ("suppliers", {"id": "SUP-2"}, "SUP-2"),
            ("parts", {"material_id": "PART-9"}, "PART-9"),
            ("bom", {"part_id": "P1", "product_id": "PR1"}, "P1->PR1"),
            ("supplies", {"supplier_id": "S1", "part_id": "P1"}, "S1->P1"),
            ("order_lines", {"order_id": "O1", "product_id": "PR1"}, "O1:PR1"),
            ("order_lines", {"order_line_id": "OL-1", "order_id": "O1", "product_id": "PR1"}, "OL-1"),
        ],
    )
    def test_key_forms(self, entity, row, expected):
        assert extract_record_key(entity, row) == expected

    def test_blank_or_missing_key_returns_none(self):
        assert extract_record_key("suppliers", {"supplier_id": "   "}) is None
        assert extract_record_key("suppliers", {"name": "no id"}) is None


# --------------------------------------------------------------------------- #
# IMP-05  Field + uniqueness rules (blocking)
# --------------------------------------------------------------------------- #
@pytest.mark.unit
class TestFieldAndUniqueness:
    def test_clean_sheet_has_no_issues(self):
        errors, warnings = validate_import_sheets(
            {"suppliers": [_row(2, supplier_id="S1", name="A", recovery_lead_time_hours=4)]}
        )
        assert errors == [] and warnings == []

    def test_missing_primary_id_is_blocking(self):
        errors, _ = validate_import_sheets({"suppliers": [_row(2, supplier_id=None, name="A")]})
        assert _codes(errors) == ["MISSING_PRIMARY_ID"]
        assert errors[0].row_number == 2
        assert errors[0].severity == ImportErrorSeverity.BLOCKING

    def test_duplicate_ids_flag_every_repeat_but_not_the_first(self):
        rows = [_row(2, supplier_id="S1"), _row(3, supplier_id="S1"), _row(4, supplier_id="S1")]
        errors, _ = validate_import_sheets({"suppliers": rows})
        assert _codes(errors) == ["DUPLICATE_ID", "DUPLICATE_ID"]
        assert [e.row_number for e in errors] == [3, 4]

    def test_same_id_in_different_sheets_is_not_a_duplicate(self):
        errors, _ = validate_import_sheets(
            {"suppliers": [_row(2, supplier_id="X1")], "customers": [_row(2, customer_id="X1")]}
        )
        assert errors == []

    @pytest.mark.parametrize("bad", ["abc", "12x", "1,5", "NaN?"])
    def test_non_numeric_value_is_blocking(self, bad):
        errors, _ = validate_import_sheets(
            {"suppliers": [_row(2, supplier_id="S1", recovery_lead_time_hours=bad)]}
        )
        assert _codes(errors) == ["INVALID_NUMBER"]
        assert errors[0].field == "recovery_lead_time_hours"

    @pytest.mark.parametrize("neg", [-1, "-0.5", -100.0])
    def test_negative_value_is_blocking(self, neg):
        errors, _ = validate_import_sheets({"parts": [_row(2, part_id="P1", stock_on_hand=neg)]})
        assert _codes(errors) == ["NEGATIVE_VALUE"]

    def test_zero_is_valid_for_non_negative_fields(self):
        errors, _ = validate_import_sheets({"parts": [_row(2, part_id="P1", stock_on_hand=0)]})
        assert errors == []

    def test_blank_numeric_cell_is_treated_as_absent_not_invalid(self):
        errors, _ = validate_import_sheets(
            {"suppliers": [_row(2, supplier_id="S1", recovery_lead_time_hours=None)]}
        )
        assert errors == []

    def test_multiple_problems_on_one_row_are_all_reported(self):
        errors, _ = validate_import_sheets(
            {"parts": [_row(2, part_id="P1", stock_on_hand=-1, quantity="oops")]}
        )
        assert sorted(_codes(errors)) == ["INVALID_NUMBER", "NEGATIVE_VALUE"]


# --------------------------------------------------------------------------- #
# IMP-05  Foreign-key and cross-file rules (blocking)
# --------------------------------------------------------------------------- #
@pytest.mark.unit
class TestRelationships:
    def test_order_with_unknown_product_in_same_file(self):
        sheets = {
            "products": [_row(2, product_id="PR1")],
            "orders": [_row(2, order_id="O1", product_id="GHOST")],
        }
        errors, _ = validate_import_sheets(sheets)
        assert _codes(errors) == ["FOREIGN_KEY_VIOLATION"]
        assert errors[0].field == "product_id" and errors[0].category == "relationship"

    def test_reference_resolves_against_committed_store(self):
        committed = {"products": {"PR-OLD": {"product_id": "PR-OLD"}}}
        errors, _ = validate_import_sheets(
            {"orders": [_row(2, order_id="O1", product_id="PR-OLD")]}, committed_store=committed
        )
        assert errors == []

    def test_order_with_unknown_customer(self):
        sheets = {
            "customers": [_row(2, customer_id="C1")],
            "products": [_row(2, product_id="PR1")],
            "orders": [_row(2, order_id="O1", product_id="PR1", customer_id="C-GHOST")],
        }
        errors, _ = validate_import_sheets(sheets)
        assert [(e.field, e.category) for e in errors] == [("customer_id", "cross_file")]

    def test_order_line_unknown_order_and_product_reported_separately(self):
        sheets = {
            "orders": [_row(2, order_id="O1", product_id="PR1")],
            "products": [_row(2, product_id="PR1")],
            "order_lines": [_row(2, order_id="O-GHOST", product_id="PR-GHOST")],
        }
        errors, _ = validate_import_sheets(sheets)
        assert sorted(e.field for e in errors if e.code == "FOREIGN_KEY_VIOLATION") == [
            "order_id",
            "product_id",
        ]

    def test_bom_unknown_part_and_product(self):
        sheets = {
            "parts": [_row(2, part_id="P1")],
            "products": [_row(2, product_id="PR1")],
            "bom": [_row(2, part_id="P-GHOST", product_id="PR-GHOST")],
        }
        errors, _ = validate_import_sheets(sheets)
        assert sorted(e.field for e in errors) == ["part_id", "product_id"]

    def test_supplies_unknown_supplier_and_part(self):
        sheets = {
            "suppliers": [_row(2, supplier_id="S1")],
            "parts": [_row(2, part_id="P1")],
            "supplies": [_row(2, supplier_id="S-GHOST", part_id="P-GHOST")],
        }
        errors, _ = validate_import_sheets(sheets)
        assert sorted(e.field for e in errors) == ["part_id", "supplier_id"]

    def test_inventory_unknown_part_and_warehouse(self):
        sheets = {
            "parts": [_row(2, part_id="P1")],
            "warehouses": [_row(2, warehouse_id="W1")],
            "inventory": [_row(2, part_id="P-GHOST", warehouse_id="W-GHOST", stock_on_hand=5)],
        }
        errors, _ = validate_import_sheets(sheets)
        assert sorted(e.field for e in errors) == ["part_id", "warehouse_id"]

    def test_self_loop_is_blocking(self):
        errors, _ = validate_import_sheets({"bom": [_row(2, part_id="X", product_id="X")]})
        assert "SELF_LOOP_DETECTED" in _codes(errors)

    def test_cycle_across_bom_and_orders_is_blocking(self):
        # P -> PR (bom) ; PR -> P (orders: product -> order id reused as P)
        sheets = {
            "bom": [_row(2, part_id="P", product_id="PR")],
            "orders": [_row(2, order_id="P", product_id="PR")],
        }
        errors, _ = validate_import_sheets(sheets)
        assert "CYCLE_DETECTED" in _codes(errors) or "SELF_LOOP_DETECTED" in _codes(errors)

    def test_acyclic_chain_is_accepted(self):
        sheets = {
            "supplies": [_row(2, supplier_id="S1", part_id="P1")],
            "bom": [_row(2, part_id="P1", product_id="PR1")],
            "orders": [_row(2, order_id="O1", product_id="PR1")],
        }
        errors, _ = validate_import_sheets(sheets)
        assert "CYCLE_DETECTED" not in _codes(errors)


# --------------------------------------------------------------------------- #
# IMP-06  Blocking errors vs warnings (+ preview impact counts)
# --------------------------------------------------------------------------- #
@pytest.mark.unit
class TestBlockingVsWarning:
    def test_zero_stock_is_warning_only(self):
        errors, warnings = validate_import_sheets({"parts": [_row(2, part_id="P1", stock_on_hand=0)]})
        assert errors == []
        assert _codes(warnings) == ["ZERO_STOCK_WARNING"]
        assert warnings[0].severity == ImportErrorSeverity.WARNING

    def test_zero_stock_warning_applies_to_inventory_and_initial_stock_alias(self):
        _, w1 = validate_import_sheets({"inventory": [_row(2, part_id="P1", stock_on_hand="0")]})
        _, w2 = validate_import_sheets({"parts": [_row(2, part_id="P1", initial_stock_units=0)]})
        assert _codes(w1) == ["ZERO_STOCK_WARNING"] and _codes(w2) == ["ZERO_STOCK_WARNING"]

    def test_positive_stock_raises_no_warning(self):
        _, warnings = validate_import_sheets({"parts": [_row(2, part_id="P1", stock_on_hand=3)]})
        assert warnings == []

    def test_custom_business_rule_hook_results_are_merged(self):
        sentinel_err = validate_import_sheets({"suppliers": [_row(2, supplier_id=None)]})[0][0]

        def hook(sheets, committed):
            return [sentinel_err], []

        errors, _ = validate_import_sheets(
            {"suppliers": [_row(2, supplier_id="S1")]}, business_rule_hooks=[hook]
        )
        assert errors == [sentinel_err]

    def test_preview_counts_inserts_updates_and_replace_deletes(self):
        sheets = {"suppliers": [_row(2, supplier_id="NEW"), _row(3, supplier_id="OLD")]}
        committed = {"suppliers": {"OLD": {}, "OTHER": {}}}
        errors, warnings = validate_import_sheets(sheets, committed_store=committed)
        prev = build_preview_summary(sheets, errors, warnings, committed_store=committed)
        ent = prev.entities[0]
        assert (ent.inserts, ent.updates, ent.deletes_on_replace) == (1, 1, 2)
        assert prev.can_execute is True

    def test_preview_blocked_by_errors_and_optionally_by_warnings(self):
        sheets = {"parts": [_row(2, part_id="P1", stock_on_hand=0)]}
        errors, warnings = validate_import_sheets(sheets)
        lenient = build_preview_summary(sheets, errors, warnings)
        strict = build_preview_summary(sheets, errors, warnings, strict_warnings=True)
        assert lenient.can_execute is True
        assert strict.can_execute is False

        bad = {"parts": [_row(2, part_id=None)]}
        e2, w2 = validate_import_sheets(bad)
        assert build_preview_summary(bad, e2, w2).can_execute is False


# --------------------------------------------------------------------------- #
# Service-level contract: blocking errors gate execution (IMP-06) + known defects
# --------------------------------------------------------------------------- #
@pytest.mark.unit
class TestServiceValidationGate:
    def test_valid_upload_validates_and_can_execute(self):
        svc = ImportService()
        up = svc.upload_file("suppliers.csv", b"supplier_id,name\nSUP-91,Fresh\n")
        res = svc.validate_import(up.import_id)
        assert res.is_valid and res.can_execute and res.blocking_error_count == 0

    def test_warnings_do_not_block_unless_strict(self):
        svc = ImportService()
        up = svc.upload_file("parts.csv", b"part_id,name,stock_on_hand\nPART-91,Gear,0\n")
        lenient = svc.validate_import(up.import_id)
        strict = svc.validate_import(up.import_id, strict_warnings=True)
        assert lenient.can_execute is True and lenient.warning_count == 1
        assert strict.can_execute is False and strict.is_valid is True

    def test_blocking_errors_set_validation_failed(self):
        svc = ImportService()
        up = svc.upload_file("suppliers.csv", b"supplier_id,name\nS1,A\nS1,B\n")
        res = svc.validate_import(up.import_id)
        assert res.is_valid is False and res.can_execute is False
        assert "DUPLICATE_ID" in [e.code for e in res.errors]

    @pytest.mark.xfail(
        strict=True,
        reason="DEFECT DEF-02: REQUIRED_COLUMNS / MISSING_REQUIRED_HEADER is only enforced by the "
        "fallback _validate_record(); the delegated validator.py never checks required headers, "
        "so a suppliers CSV with no 'name' column validates as clean (violates IMP-04).",
    )
    def test_missing_required_header_is_rejected(self):
        svc = ImportService()
        up = svc.upload_file("suppliers.csv", b"supplier_id\nSUP-92\n")
        res = svc.validate_import(up.import_id)
        assert res.is_valid is False
