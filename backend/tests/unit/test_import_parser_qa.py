"""IMP-02 / IMP-03 / IMP-04 — CSV and XLSX parsing, normalization and rejection tests.

Covers ``ImportService.upload_file`` and its CSV / XLSX parsers. Parsing must be
side-effect free: nothing is committed and the active graph is never touched.
"""

from __future__ import annotations

import io

import openpyxl
import pytest

from backend.app.schemas.importing import ImportJobStatus
from backend.app.services.import_service import MAX_UPLOAD_BYTES, ImportService


def _xlsx(sheets: dict[str, list[list[object]]]) -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(title=name)
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


@pytest.fixture()
def svc() -> ImportService:
    return ImportService()


# --------------------------------------------------------------------------- #
# IMP-02  Approved-template CSV files upload and parse cleanly
# --------------------------------------------------------------------------- #
@pytest.mark.unit
class TestCsvParsing:
    def test_valid_supplier_csv_is_staged(self, svc):
        csv_bytes = (
            b"supplier_id,name,location,recovery_lead_time_hours\n"
            b"SUP-10,Orion Metals,Indore,6\n"
            b"SUP-11,Zenith Alloys,Bhopal,3.5\n"
        )
        res = svc.upload_file("suppliers.csv", csv_bytes)

        assert res.import_id.startswith("IMP-")
        assert res.file_type == "csv"
        assert res.status == ImportJobStatus.STAGED
        assert res.detected_sheets == ["suppliers"]
        assert res.row_counts_by_sheet == {"suppliers": 2}
        assert res.file_size_bytes == len(csv_bytes)

    def test_entity_inferred_from_filename_tokens(self, svc):
        res = svc.upload_file("my_parts_export.csv", b"part_id,name\nPART-90,Bolt\n")
        assert res.detected_sheets == ["parts"]

    def test_entity_inferred_from_headers_when_filename_is_generic(self, svc):
        res = svc.upload_file("data.csv", b"supplier_id,name\nSUP-20,Acme\n")
        assert res.detected_sheets == ["suppliers"]

    def test_explicit_entity_type_overrides_inference(self, svc):
        res = svc.upload_file("data.csv", b"id,name\nWH-1,Main\n", entity_type="warehouses")
        assert res.detected_sheets == ["warehouses"]

    def test_unknown_entity_is_rejected_with_guidance(self, svc):
        with pytest.raises(ValueError, match="Could not determine entity type"):
            svc.upload_file("data.csv", b"foo,bar\n1,2\n")

    def test_whitespace_is_trimmed_and_blanks_become_none(self, svc):
        res = svc.upload_file(
            "suppliers.csv",
            b"Supplier ID , Name ,Location\n  SUP-30  ,  Padded Ltd  ,   \n",
        )
        rec = svc._staged[res.import_id]
        row = rec.parsed_sheets["suppliers"][0]
        assert row["supplier_id"] == "SUP-30"          # header + value normalized
        assert row["name"] == "Padded Ltd"
        assert row["location"] is None                  # blank optional cell
        assert rec.sheet_headers["suppliers"] == ["supplier_id", "name", "location"]

    def test_row_numbers_are_one_based_including_header(self, svc):
        res = svc.upload_file("suppliers.csv", b"supplier_id,name\nA,One\nB,Two\n")
        rows = svc._staged[res.import_id].parsed_sheets["suppliers"]
        assert [r["__row_number__"] for r in rows] == [2, 3]

    def test_fully_blank_rows_are_skipped(self, svc):
        res = svc.upload_file("suppliers.csv", b"supplier_id,name\nA,One\n,\n  ,  \nB,Two\n")
        assert res.row_counts_by_sheet == {"suppliers": 2}

    def test_utf8_bom_is_tolerated(self, svc):
        res = svc.upload_file("suppliers.csv", b"\xef\xbb\xbfsupplier_id,name\nA,One\n")
        rec = svc._staged[res.import_id]
        assert "supplier_id" in rec.parsed_sheets["suppliers"][0]

    def test_short_rows_are_padded_with_none(self, svc):
        res = svc.upload_file("suppliers.csv", b"supplier_id,name,location\nA,One\n")
        row = svc._staged[res.import_id].parsed_sheets["suppliers"][0]
        assert row["location"] is None

    def test_header_only_csv_stages_zero_rows(self, svc):
        res = svc.upload_file("suppliers.csv", b"supplier_id,name\n")
        assert res.row_counts_by_sheet == {"suppliers": 0}

    def test_parsing_does_not_touch_committed_store(self, svc):
        before = svc._committed_store
        svc.upload_file("suppliers.csv", b"supplier_id,name\nA,One\n")
        assert svc._committed_store is before

    def test_staged_jobs_appear_newest_first_in_history_order(self, svc):
        a = svc.upload_file("suppliers.csv", b"supplier_id,name\nA,One\n")
        b = svc.upload_file("suppliers.csv", b"supplier_id,name\nB,Two\n")
        assert svc._history_order[:2] == [b.import_id, a.import_id]


# --------------------------------------------------------------------------- #
# IMP-03  Approved-structure .xlsx workbooks upload and parse cleanly
# --------------------------------------------------------------------------- #
@pytest.mark.unit
class TestXlsxParsing:
    def test_multi_sheet_workbook_is_staged(self, svc):
        blob = _xlsx(
            {
                "Suppliers": [["supplier_id", "name"], ["SUP-40", "Alpha"]],
                "Materials": [["part_id", "name", "stock_on_hand"], ["PART-40", "Gear", 10]],
                "Products": [["product_id", "name"], ["PROD-40", "Widget"]],
            }
        )
        res = svc.upload_file("supply.xlsx", blob)

        assert res.file_type == "xlsx"
        assert set(res.detected_sheets) == {"suppliers", "parts", "products"}
        assert res.row_counts_by_sheet == {"suppliers": 1, "parts": 1, "products": 1}

    def test_sheet_aliases_and_case_are_canonicalized(self, svc):
        blob = _xlsx(
            {
                "SUPPLIER": [["supplier_id", "name"], ["S1", "One"]],
                "Order Lines": [["order_id", "product_id", "quantity"], ["O1", "P1", 2]],
                "production-units": [["unit_id", "name"], ["U1", "Line A"]],
            }
        )
        res = svc.upload_file("x.xlsx", blob)
        assert set(res.detected_sheets) == {"suppliers", "order_lines", "production_units"}

    def test_original_sheet_name_is_kept_for_display(self, svc):
        blob = _xlsx({"Materials": [["part_id", "name"], ["P1", "Gear"]]})
        res = svc.upload_file("x.xlsx", blob)
        assert svc._staged[res.import_id].sheet_display_names["parts"] == "Materials"

    def test_unrecognized_sheets_are_ignored_not_fatal(self, svc):
        blob = _xlsx(
            {
                "Suppliers": [["supplier_id", "name"], ["S1", "One"]],
                "Notes": [["anything"], ["ignored"]],
            }
        )
        res = svc.upload_file("x.xlsx", blob)
        assert res.detected_sheets == ["suppliers"]

    def test_numeric_cells_keep_their_numeric_type(self, svc):
        blob = _xlsx({"Materials": [["part_id", "name", "stock_on_hand"], ["P1", "Gear", 12.5]]})
        res = svc.upload_file("x.xlsx", blob)
        assert svc._staged[res.import_id].parsed_sheets["parts"][0]["stock_on_hand"] == 12.5

    def test_blank_rows_in_sheet_are_skipped(self, svc):
        blob = _xlsx({"Suppliers": [["supplier_id", "name"], ["S1", "One"], [None, None], ["S2", "Two"]]})
        res = svc.upload_file("x.xlsx", blob)
        assert res.row_counts_by_sheet == {"suppliers": 2}

    def test_single_unnamed_sheet_uses_entity_type_hint(self, svc):
        blob = _xlsx({"Sheet1": [["supplier_id", "name"], ["S1", "One"]]})
        res = svc.upload_file("x.xlsx", blob, entity_type="suppliers")
        assert res.detected_sheets == ["suppliers"]


# --------------------------------------------------------------------------- #
# IMP-04  Unsupported / corrupt / missing-header / missing-sheet files rejected
# --------------------------------------------------------------------------- #
@pytest.mark.unit
class TestRejection:
    @pytest.mark.parametrize("name", ["data.json", "data.xls", "data.txt", "data.pdf", "noextension"])
    def test_unsupported_extensions_are_rejected(self, svc, name):
        with pytest.raises(ValueError, match="Unsupported file type"):
            svc.upload_file(name, b"x")

    def test_missing_filename_is_rejected(self, svc):
        with pytest.raises(ValueError, match="valid filename"):
            svc.upload_file("", b"x")

    def test_extension_check_is_case_insensitive(self, svc):
        res = svc.upload_file("SUPPLIERS.CSV", b"supplier_id,name\nA,One\n")
        assert res.file_type == "csv"

    def test_empty_file_is_rejected(self, svc):
        with pytest.raises(ValueError, match="empty"):
            svc.upload_file("suppliers.csv", b"")

    def test_file_over_size_limit_is_rejected(self, svc):
        with pytest.raises(ValueError, match="maximum allowed size"):
            svc.upload_file("suppliers.csv", b"a" * (MAX_UPLOAD_BYTES + 1))

    def test_file_exactly_at_limit_is_not_size_rejected(self, svc):
        # size guard is strictly '>' — a file at the limit proceeds to parsing
        payload = b"supplier_id,name\nA,One\n"
        padded = payload + b"\n" * (MAX_UPLOAD_BYTES - len(payload))
        res = svc.upload_file("suppliers.csv", padded)
        assert res.file_size_bytes == MAX_UPLOAD_BYTES
        assert res.row_counts_by_sheet == {"suppliers": 1}

    @pytest.mark.xfail(
        strict=True,
        reason="DEFECT DEF-01: csv.Error (field > 128 KB) is not converted to ValueError, "
        "so POST /api/import/upload would answer 500 instead of 400.",
    )
    def test_csv_with_oversized_field_is_rejected_as_value_error(self, svc):
        with pytest.raises(ValueError):
            svc.upload_file("suppliers.csv", b"supplier_id,name\nA," + b"x" * 200_000 + b"\n")

    def test_non_utf8_csv_is_rejected(self, svc):
        with pytest.raises(ValueError, match="UTF-8"):
            svc.upload_file("suppliers.csv", b"supplier_id,name\n\xff\xfe,Bad\n")

    def test_csv_with_blank_header_row_is_rejected(self, svc):
        with pytest.raises(ValueError, match="header row is empty"):
            svc.upload_file("suppliers.csv", b",,\nA,B,C\n")

    def test_corrupt_xlsx_is_rejected(self, svc):
        with pytest.raises(ValueError, match="Corrupt or unreadable"):
            svc.upload_file("x.xlsx", b"this is definitely not a zip archive")

    def test_xlsx_with_no_recognized_sheets_is_rejected(self, svc):
        blob = _xlsx({"Random": [["a", "b"], [1, 2]]})
        with pytest.raises(ValueError, match="no recognized template sheets"):
            svc.upload_file("x.xlsx", blob)

    def test_xlsx_with_empty_recognized_sheet_is_rejected(self, svc):
        blob = _xlsx({"Suppliers": []})
        with pytest.raises(ValueError, match="no recognized template sheets"):
            svc.upload_file("x.xlsx", blob)

    def test_rejected_upload_leaves_no_staged_job(self, svc):
        before = len(svc._staged)
        with pytest.raises(ValueError):
            svc.upload_file("x.xlsx", b"garbage")
        assert len(svc._staged) == before
