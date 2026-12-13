"""Unit and contract tests for Sprint 3 CSV/XLSX parser and adapters (IMP-02..IMP-04)."""

from __future__ import annotations

import hashlib
import io
import json
import pathlib
from datetime import datetime

import openpyxl
import pytest
from alembic.config import Config
from sqlalchemy import create_engine, event

from alembic import command
from backend.app.database.import_persistence import (
    ImportDatasetPayload,
    execute_transactional_import,
)
from backend.app.domain.importing import (
    ENTITY_ORDER,
    MAX_FILE_SIZE_BYTES,
    REQUIRED_SHEETS,
    ordered_entities,
    parse_bytes,
    parse_file,
    parse_import_bytes,
    to_persistence_payload,
    to_validator_sheets,
    validate_import_sheets,
)
from backend.app.services.import_service import MAX_UPLOAD_BYTES

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
TEMPLATES_DIR = REPO_ROOT / "backend" / "app" / "data" / "templates"
ALEMBIC_INI = REPO_ROOT / "alembic.ini"


def _make_xlsx_bytes(sheets: dict[str, list[list[object]]]) -> bytes:
    wb = openpyxl.Workbook()
    first = True
    for name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(title=name)
        if first:
            ws.title = name
            first = False
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def _minimal_10_sheets() -> dict[str, list[list[object]]]:
    return {
        "Warehouses": [["warehouse_id", "name"], ["WH-01", "Central"]],
        "Suppliers": [["supplier_id", "name"], ["SUP-01", "Apex"]],
        "Materials": [["material_id", "name", "stock_on_hand"], ["PART-01", "Board", 10]],
        "Products": [["product_id", "name"], ["PROD-01", "Controller"]],
        "Customers": [["customer_id", "name"], ["CUST-01", "Meridian"]],
        "Production_Units": [["production_unit_id", "name"], ["UNIT-01", "Line A"]],
        "BOM": [["product_id", "material_id", "required_quantity"], ["PROD-01", "PART-01", 2]],
        "Inventory": [
            ["warehouse_id", "item_type", "item_id", "quantity"],
            ["WH-01", "material", "PART-01", 10],
        ],
        "Orders": [["order_id", "customer_id", "deadline_date"], ["ORD-01", "CUST-01", "2026-11-05"]],
        "Order_Lines": [
            ["order_line_id", "order_id", "product_id", "ordered_quantity"],
            ["ORD-01-L01", "ORD-01", "PROD-01", 5],
        ],
    }


@pytest.mark.unit
def test_valid_csv_utf8_bom_row_numbers_and_file_immutability(tmp_path):
    csv_text = (
        "\ufeffsupplier_id,name,location,recovery_lead_time_hours\n"
        "0042,  Apex\tComponents  ,Pune,5.0\n"
        "\n"
        "Sup-Beta,  Bharat\u00a0Parts  ,,6\n"
    )
    csv_path = tmp_path / "suppliers.csv"
    csv_path.write_bytes(csv_text.encode("utf-8"))
    digest_before = hashlib.sha256(csv_path.read_bytes()).hexdigest()

    result = parse_file(csv_path)
    assert result.status == "success"
    assert result.file_type == "csv"
    assert result.errors == []
    assert result.warnings == []

    rows = result.records["suppliers"]
    assert len(rows) == 2
    assert rows[0]["__row_number__"] == 2
    assert rows[0]["supplier_id"] == "0042"
    assert rows[0]["name"] == "Apex Components"
    assert rows[0]["recovery_lead_time_hours"] == 5.0
    assert rows[1]["__row_number__"] == 4
    assert rows[1]["supplier_id"] == "Sup-Beta"
    assert rows[1]["name"] == "Bharat Parts"
    assert rows[1]["location"] is None

    # Source file must remain completely untouched.
    assert hashlib.sha256(csv_path.read_bytes()).hexdigest() == digest_before


@pytest.mark.unit
def test_valid_xlsx_all_10_sheets_shuffled_outputs_in_entity_order(tmp_path):
    sheets = _minimal_10_sheets()
    # Add Excel datetime and numeric ID 1001.0 to verify normalization.
    sheets["Orders"] = [
        ["order_id", "customer_id", "deadline_date"],
        [1001.0, "CUST-01", datetime(2026, 11, 5, 9, 0)],
    ]
    sheets["Order_Lines"] = [
        ["order_line_id", "order_id", "product_id", "ordered_quantity"],
        ["ORD-1001-L01", 1001.0, "PROD-01", 5.0],
    ]
    shuffled_names = list(reversed(list(sheets.keys())))
    shuffled = {name: sheets[name] for name in shuffled_names}

    xlsx_path = tmp_path / "shuffled.xlsx"
    xlsx_path.write_bytes(_make_xlsx_bytes(shuffled))

    result = parse_file(xlsx_path)
    assert result.status == "success"
    assert result.errors == []
    assert list(result.records.keys()) == [k for k in ENTITY_ORDER if k in result.records]
    assert [e.entity for e in ordered_entities(result)] == list(result.records.keys())
    assert result.records["orders"][0]["order_id"] == "1001"
    assert result.records["orders"][0]["deadline_date"].isoformat() == "2026-11-05"
    assert result.records["order_lines"][0]["ordered_quantity"] == 5


@pytest.mark.unit
def test_missing_file_unsupported_extension_empty_and_size_limit(tmp_path):
    missing = parse_file(tmp_path / "does_not_exist.csv")
    assert missing.status == "failed"
    assert missing.errors[0].code == "FILE_NOT_FOUND"

    bad_ext = tmp_path / "suppliers.txt"
    bad_ext.write_text("supplier_id,name\nSUP-01,Apex\n", encoding="utf-8")
    ext_res = parse_file(bad_ext)
    assert ext_res.status == "failed"
    assert ext_res.errors[0].code == "UNSUPPORTED_EXTENSION"

    empty_csv = tmp_path / "suppliers.csv"
    empty_csv.write_bytes(b"")
    empty_res = parse_file(empty_csv)
    assert empty_res.status == "failed"
    assert empty_res.errors[0].code == "EMPTY_FILE"

    assert MAX_FILE_SIZE_BYTES == MAX_UPLOAD_BYTES
    too_big = parse_bytes("suppliers.csv", b"a" * (MAX_FILE_SIZE_BYTES + 1))
    assert too_big.status == "failed"
    assert too_big.errors[0].code == "FILE_TOO_LARGE"


@pytest.mark.unit
def test_empty_worksheet_and_corrupt_xlsx_and_encoding_error(tmp_path):
    sheets = _minimal_10_sheets()
    sheets["Suppliers"] = []
    empty_ws = tmp_path / "empty_ws.xlsx"
    empty_ws.write_bytes(_make_xlsx_bytes(sheets))
    empty_res = parse_file(empty_ws)
    assert empty_res.status == "failed"
    assert any(e.code == "EMPTY_SHEET" and e.sheet == "Suppliers" for e in empty_res.errors)

    corrupt = tmp_path / "corrupt.xlsx"
    corrupt.write_bytes(b"not-a-valid-zip-or-xlsx-file")
    corrupt_res = parse_file(corrupt)
    assert corrupt_res.status == "failed"
    assert corrupt_res.errors[0].code == "CORRUPT_WORKBOOK"

    bad_enc = parse_bytes("suppliers.csv", b"\xff\xfe\x00\x00supplier_id,name")
    assert bad_enc.status == "failed"
    assert bad_enc.errors[0].code == "ENCODING_ERROR"


@pytest.mark.unit
def test_malformed_csv_unclosed_quote_and_ragged_rows():
    unclosed = parse_bytes("suppliers.csv", b'supplier_id,name\nSUP-01,"Apex\nSUP-02,Beta\n')
    assert unclosed.status == "failed"
    assert unclosed.errors[0].code == "MALFORMED_CSV"

    ragged = parse_bytes(
        "suppliers.csv",
        b"supplier_id,name,location\n"
        b"SUP-01,Apex\n"
        b"SUP-02,Beta,Pune,EXTRA_CELL\n",
    )
    assert ragged.status == "partial"
    assert len(ragged.records["suppliers"]) == 1
    assert ragged.records["suppliers"][0]["location"] is None
    assert ragged.errors[0].code == "MALFORMED_CSV"
    assert ragged.errors[0].row_number == 3


@pytest.mark.unit
def test_missing_required_sheet_missing_headers_duplicate_and_extra_columns(tmp_path):
    partial_sheets = {
        "Suppliers": [["supplier_id", "name"], ["SUP-01", "Apex"]],
        "Materials": [["material_id", "name"], ["PART-01", "Board"]],
    }
    missing_sheet_res = parse_bytes("partial.xlsx", _make_xlsx_bytes(partial_sheets))
    assert missing_sheet_res.status == "failed"
    missing_sheets = {e.sheet for e in missing_sheet_res.errors if e.code == "MISSING_REQUIRED_SHEET"}
    assert set(REQUIRED_SHEETS) - {"Suppliers", "Materials"} == missing_sheets

    misspelled = parse_bytes(
        "suppliers.csv",
        b"suplier_id,name,extra_col\nSUP-01,Apex,ignore_me\n",
    )
    assert misspelled.status == "failed"
    assert any(e.code == "MISSING_REQUIRED_HEADER" and e.column == "supplier_id" for e in misspelled.errors)
    assert any(w.code == "UNKNOWN_HEADER" and w.column == "extra_col" for w in misspelled.warnings)

    extra_only = parse_bytes(
        "suppliers.csv",
        b"supplier_id,name,mystery_col\nSUP-01,Apex,should_be_dropped\n",
    )
    assert extra_only.status == "success"
    assert len(extra_only.warnings) == 1
    assert extra_only.warnings[0].code == "UNKNOWN_HEADER"
    assert "mystery_col" not in extra_only.records["suppliers"][0]

    dup_header = parse_bytes(
        "materials.csv",
        b"part_id,material_id,name\nPART-01,PART-01,Board\n",
    )
    assert dup_header.status == "failed"
    assert dup_header.errors[0].code == "DUPLICATE_HEADER"


@pytest.mark.unit
def test_mixed_valid_and_invalid_rows_partial_retains_valid_and_reports_details():
    csv_bytes = (
        b"material_id,name,stock_on_hand,hourly_consumption_units\n"
        b"PART-01,Control Board,120,0.8333\n"
        b"PART-02,Battery Pack,5.7,1.0\n"
        b"PART-03,Motor Assembly,\"1,200\",bad_num\n"
        b"PART-04,Casing,150,0.625\n"
    )
    res = parse_bytes("materials.csv", csv_bytes)
    assert res.status == "partial"
    rows = res.records["materials"]
    assert [r["material_id"] for r in rows] == ["PART-01", "PART-04"]
    assert [r["__row_number__"] for r in rows] == [2, 5]

    err_tuples = {(e.row_number, e.column, e.code, e.value) for e in res.errors}
    assert (3, "stock_on_hand", "INVALID_INTEGER", "5.7") in err_tuples
    assert (4, "stock_on_hand", "INVALID_INTEGER", "1,200") in err_tuples
    assert (4, "hourly_consumption_units", "INVALID_NUMBER", "bad_num") in err_tuples

    # Verify JSON-safe to_dict serialization.
    serialized = json.dumps(res.to_dict())
    assert "PART-01" in serialized


@pytest.mark.unit
def test_orders_date_and_ambiguous_csv_inference():
    bad_date = parse_bytes(
        "orders.csv",
        b"order_id,customer_id,deadline_date\n"
        b"ORD-01,CUST-01,2026-11-05\n"
        b"ORD-02,CUST-01,01/02/2026\n",
    )
    assert bad_date.status == "partial"
    assert len(bad_date.records["orders"]) == 1
    assert bad_date.errors[0].code == "INVALID_DATE"
    assert bad_date.errors[0].row_number == 3
    assert bad_date.errors[0].column == "deadline_date"
    assert bad_date.errors[0].value == "01/02/2026"

    # Generic filename with unambiguous headers succeeds; ambiguous id,name fails.
    inferred = parse_bytes("upload.csv", b"warehouse_id,name\nWH-01,Hub\n")
    assert inferred.status == "success"
    assert "warehouses" in inferred.records

    ambiguous = parse_bytes("upload.csv", b"id,name\nX-01,Ambiguous\n")
    assert ambiguous.status == "failed"


@pytest.mark.unit
def test_parse_import_bytes_shim_contract():
    csv_bytes = b"supplier_id,name,recovery_lead_time_hours\nSUP-03,Delta Forge,4.0\n"
    sheets, headers, display_names = parse_import_bytes("suppliers.csv", csv_bytes)
    assert "suppliers" in sheets
    assert sheets["suppliers"][0]["__row_number__"] == 2
    assert headers["suppliers"] == ["supplier_id", "name", "recovery_lead_time_hours"]
    assert display_names["suppliers"] == "Suppliers"

    with pytest.raises(ValueError):
        parse_import_bytes("bad.txt", b"hello")


@pytest.mark.unit
def test_committed_templates_regression_validator_and_persistence(tmp_path):
    xlsx_path = TEMPLATES_DIR / "reflow_import_template.xlsx"
    assert xlsx_path.exists()

    xlsx_result = parse_file(xlsx_path)
    assert xlsx_result.status == "success"
    assert xlsx_result.errors == []
    assert list(xlsx_result.entities.keys()) == list(ENTITY_ORDER)
    assert len(xlsx_result.records["suppliers"]) == 2
    assert len(xlsx_result.records["materials"]) == 5
    assert len(xlsx_result.records["supplier_materials"]) == 6
    assert len(xlsx_result.records["products"]) == 2
    assert len(xlsx_result.records["bom"]) == 5
    assert len(xlsx_result.records["inventory"]) == 4
    assert len(xlsx_result.records["customers"]) == 7
    assert len(xlsx_result.records["orders"]) == 10
    assert len(xlsx_result.records["order_lines"]) == 10
    assert len(xlsx_result.records["warehouses"]) == 2
    assert len(xlsx_result.records["production_units"]) == 2

    # Every committed CSV template must also parse cleanly on its own.
    for key in ENTITY_ORDER:
        csv_file = TEMPLATES_DIR / f"{key}.csv"
        assert csv_file.exists()
        csv_res = parse_file(csv_file)
        assert csv_res.status == "success", f"{csv_file.name} failed: {csv_res.errors}"
        assert len(csv_res.records[key]) == len(xlsx_result.records[key])

    # Aadee's validator must accept the adapted template dataset with zero blocking errors.
    validator_sheets = to_validator_sheets(xlsx_result)
    val_errors, val_warnings = validate_import_sheets(validator_sheets)
    assert val_errors == []
    assert val_warnings == []

    # Soumya's ImportDatasetPayload + transactional import must commit cleanly.
    payload = ImportDatasetPayload(**to_persistence_payload(xlsx_result))
    db_file = tmp_path / "template_persist.sqlite"
    db_url = f"sqlite:///{db_file.as_posix()}"
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url)

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _conn_record):
        dbapi_conn.isolation_level = None
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    @event.listens_for(engine, "begin")
    def _do_begin(conn):
        conn.exec_driver_sql("BEGIN")

    try:
        exec_res = execute_transactional_import(
            payload=payload,
            dataset_scope="full_dataset",
            import_mode="replace",
            confirm_replace=True,
            source_filename="reflow_import_template.xlsx",
            file_format="xlsx",
            engine=engine,
        )
        assert exec_res.committed is True
        assert exec_res.status == "completed"
        assert exec_res.inserted_count == payload.total_input_rows() == 57
        assert len(xlsx_result.warnings) == 1
        assert xlsx_result.warnings[0].sheet == "Instructions"
    finally:
        engine.dispose()
