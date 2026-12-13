"""Unit tests for Sprint 3 pure value normalizers (``backend/app/importing/normalizer.py``)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest

from backend.app.domain.importing.normalizer import (
    NormalizationError,
    normalize_bool,
    normalize_date,
    normalize_decimal,
    normalize_enum,
    normalize_float,
    normalize_header,
    normalize_identifier,
    normalize_int,
    normalize_row,
    normalize_text,
)
from backend.app.domain.importing.templates import ENTITY_SPECS


@pytest.mark.unit
def test_normalize_header_and_text_whitespace_and_invisible_chars():
    assert normalize_header("  \ufeffRecovery  Lead-Time\u00a0Hours  ") == "recovery_lead_time_hours"
    assert normalize_header("Order-Line ID") == "order_line_id"
    assert normalize_header(None) == ""

    assert normalize_text(" \ufeff\u200bAlpha\t\tBeta \u00a0 Gamma\n ") == "Alpha Beta Gamma"
    assert normalize_text("  \u00a0\t\u200b  ") is None
    assert normalize_text(None) is None


@pytest.mark.unit
def test_normalize_identifier_preserves_case_and_leading_zeros():
    assert normalize_identifier("  Sup-Alpha_01  ") == "Sup-Alpha_01"
    assert normalize_identifier("0042") == "0042"
    assert normalize_identifier(1001.0) == "1001"
    assert normalize_identifier(1001) == "1001"
    assert normalize_identifier(" \ufeff\u00a0 ") is None

    with pytest.raises(NormalizationError):
        normalize_identifier(True)
    with pytest.raises(NormalizationError):
        normalize_identifier(float("nan"))


@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (5, 5),
        (5.0, 5),
        ("  +42 ", 42),
        (" -7 ", -7),
        ("5.0", 5),
        (Decimal("12.00"), 12),
        ("", None),
        (None, None),
    ],
)
def test_normalize_int_valid(raw, expected):
    assert normalize_int(raw) == expected


@pytest.mark.unit
@pytest.mark.parametrize("raw", [5.7, "5.7", "1,200", "10pcs", "NaN", "inf", float("nan"), float("inf"), True, False])
def test_normalize_int_rejects_invalid(raw):
    with pytest.raises(NormalizationError) as exc_info:
        normalize_int(raw)
    assert exc_info.value.code == "INVALID_INTEGER"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (3, 3.0),
        (3.25, 3.25),
        (" -12.5 ", -12.5),
        (" +0.5 ", 0.5),
        ("1e3", 1000.0),
        (Decimal("14.5"), 14.5),
        ("", None),
        (None, None),
    ],
)
def test_normalize_float_valid(raw, expected):
    assert normalize_float(raw) == expected


@pytest.mark.unit
@pytest.mark.parametrize("raw", ["1,200.5", "12h", "NaN", "inf", "-inf", float("nan"), float("inf"), True, False])
def test_normalize_float_and_decimal_reject_invalid(raw):
    with pytest.raises(NormalizationError) as float_exc:
        normalize_float(raw)
    assert float_exc.value.code == "INVALID_NUMBER"

    with pytest.raises(NormalizationError) as dec_exc:
        normalize_decimal(raw)
    assert dec_exc.value.code == "INVALID_NUMBER"


@pytest.mark.unit
def test_normalize_date_iso_and_rejects_ambiguous_or_serial():
    assert normalize_date(date(2026, 11, 5)) == date(2026, 11, 5)
    assert normalize_date(datetime(2026, 11, 5, 14, 30)) == date(2026, 11, 5)
    assert normalize_date(" 2026-11-05 ") == date(2026, 11, 5)
    assert normalize_date("2026-11-05T08:15:00Z") == date(2026, 11, 5)
    assert normalize_date("   ") is None
    assert normalize_date(None) is None

    for bad in ("01/02/2026", "05-11-2026", "2026-02-30", 46330, 46330.0, True):
        with pytest.raises(NormalizationError) as exc_info:
            normalize_date(bad)
        assert exc_info.value.code == "INVALID_DATE"


@pytest.mark.unit
def test_normalize_bool_and_enum():
    for truthy in (True, 1, 1.0, "true", "TRUE", "Yes", " 1 "):
        assert normalize_bool(truthy) is True
    for falsy in (False, 0, 0.0, "false", "NO", " 0 "):
        assert normalize_bool(falsy) is False
    assert normalize_bool(" ") is None

    with pytest.raises(NormalizationError) as bool_exc:
        normalize_bool("maybe")
    assert bool_exc.value.code == "INVALID_BOOLEAN"

    assert normalize_enum(" MATERIAL ", ("material", "product")) == "material"
    assert normalize_enum("Product", ("material", "product")) == "product"
    with pytest.raises(NormalizationError) as enum_exc:
        normalize_enum("widget", ("material", "product"))
    assert enum_exc.value.code == "INVALID_ENUM"


@pytest.mark.unit
def test_normalize_row_optional_none_and_missing_required():
    spec = ENTITY_SPECS["suppliers"]
    rec, issues = normalize_row(
        spec,
        {"__row_number__": 2, "supplier_id": "SUP-01", "name": "  Apex  Components "},
    )
    assert issues == []
    assert rec["__row_number__"] == 2
    assert rec["supplier_id"] == "SUP-01"
    assert rec["name"] == "Apex Components"
    assert rec["location"] is None
    assert rec["recovery_lead_time_hours"] is None

    _, bad_issues = normalize_row(
        spec,
        {"__row_number__": 3, "supplier_id": "", "name": "Apex", "recovery_lead_time_hours": "abc"},
    )
    codes = {issue.column: issue.code for issue in bad_issues}
    assert codes == {
        "supplier_id": "MISSING_REQUIRED_VALUE",
        "recovery_lead_time_hours": "INVALID_NUMBER",
    }
