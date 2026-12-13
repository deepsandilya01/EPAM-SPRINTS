"""
Project: RE:Flow
Sprint: 3
File: backend/app/importing/normalizer.py

Primary Owner: Divyanshu Jain
Role: CSV/XLSX Parsing & Normalization (IMP-02, IMP-03, IMP-04)

Purpose:
Pure, I/O-free value normalization primitives for CSV/XLSX cell values and
structured row-level normalization against declarative EntitySpec schemas.
Never coerces invalid data into valid-looking values.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from backend.app.domain.importing.templates import (
    IDENTIFIER_POLICY,
    EntitySpec,
    FieldSpec,
    FieldType,
)

# Invisible / BOM / zero-width characters stripped or treated as whitespace.
_INVISIBLE_CHARS = "\ufeff\u200b\u200c\u200d\u2060"
_INVISIBLE_TRANS = str.maketrans("", "", _INVISIBLE_CHARS)
_WHITESPACE_RE = re.compile(r"[\s\u00a0\u2007\u202f]+")
_INT_STR_RE = re.compile(r"^[+-]?\d+(?:\.0+)?$")
_FLOAT_STR_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ISO_DATETIME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?$"
)


class NormalizationError(ValueError):
    """Structured normalization failure carrying a stable error code and message."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class RowNormalizationIssue:
    """Field-level normalization failure emitted by ``normalize_row``."""

    column: str
    code: str
    message: str
    raw_value: Any


def _strip_invisible(raw: str) -> str:
    return raw.translate(_INVISIBLE_TRANS)


def _clean_whitespace(raw: str) -> str:
    cleaned = _strip_invisible(raw)
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def normalize_header(raw: Any) -> str:
    """Normalize a raw column header: trim, lowercase, spaces/hyphens -> underscore."""
    if raw is None:
        return ""
    text = _clean_whitespace(str(raw)).lower()
    if not text:
        return ""
    text = re.sub(r"[\s\-]+", "_", text)
    return re.sub(r"_+", "_", text).strip("_")


def normalize_text(raw: Any) -> Optional[str]:
    """Trim outer whitespace, collapse inner whitespace runs, and treat empty as None."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        if isinstance(raw, float) and (math.isnan(raw) or math.isinf(raw)):
            raise NormalizationError(
                "INVALID_TEXT", f"Non-finite numeric value {raw!r} is not valid text."
            )
    cleaned = _clean_whitespace(str(raw))
    return cleaned if cleaned else None


def normalize_identifier(
    raw: Any,
    *,
    policy: str = IDENTIFIER_POLICY,
) -> Optional[str]:
    """Normalize an identifier while preserving case and leading zeros in text."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise NormalizationError(
            "MISSING_REQUIRED_VALUE",
            f"Boolean value {raw!r} is not a valid identifier.",
        )
    if isinstance(raw, int):
        val = str(raw)
    elif isinstance(raw, float):
        if not math.isfinite(raw):
            raise NormalizationError(
                "MISSING_REQUIRED_VALUE",
                f"Non-finite value {raw!r} is not a valid identifier.",
            )
        val = str(int(raw)) if raw.is_integer() else str(raw)
    else:
        cleaned = _strip_invisible(str(raw)).replace("\u00a0", " ").strip()
        if not cleaned:
            return None
        val = cleaned

    if policy == "upper":
        return val.upper()
    if policy == "lower":
        return val.lower()
    return val


def normalize_int(raw: Any) -> Optional[int]:
    """Parse an integer strictly, accepting exact ``5.0`` and rejecting ``5.7``, commas, bools."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise NormalizationError(
            "INVALID_INTEGER",
            f"Boolean value {raw!r} is not a valid integer.",
        )
    if isinstance(raw, int):
        return raw
    if isinstance(raw, float):
        if not math.isfinite(raw) or not raw.is_integer():
            raise NormalizationError(
                "INVALID_INTEGER",
                f"Value {raw!r} is not a valid integer.",
            )
        return int(raw)
    if isinstance(raw, Decimal):
        if not raw.is_finite() or raw != raw.to_integral_value():
            raise NormalizationError(
                "INVALID_INTEGER",
                f"Value {raw!r} is not a valid integer.",
            )
        return int(raw)
    if isinstance(raw, str):
        cleaned = _clean_whitespace(raw)
        if not cleaned:
            return None
        if not _INT_STR_RE.match(cleaned):
            raise NormalizationError(
                "INVALID_INTEGER",
                f"Value {raw!r} is not a valid integer.",
            )
        if "." in cleaned:
            return int(cleaned.split(".", 1)[0])
        return int(cleaned)
    raise NormalizationError("INVALID_INTEGER", f"Value {raw!r} is not a valid integer.")


def normalize_float(raw: Any) -> Optional[float]:
    """Parse a finite float strictly, rejecting bools, NaN/inf, thousands separators, and units."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise NormalizationError(
            "INVALID_NUMBER",
            f"Boolean value {raw!r} is not a valid number.",
        )
    if isinstance(raw, (int, float, Decimal)):
        val = float(raw)
        if not math.isfinite(val):
            raise NormalizationError(
                "INVALID_NUMBER",
                f"Non-finite value {raw!r} is not a valid number.",
            )
        return val
    if isinstance(raw, str):
        cleaned = _clean_whitespace(raw)
        if not cleaned:
            return None
        if not _FLOAT_STR_RE.match(cleaned):
            raise NormalizationError(
                "INVALID_NUMBER",
                f"Value {raw!r} is not a valid number.",
            )
        val = float(cleaned)
        if not math.isfinite(val):
            raise NormalizationError(
                "INVALID_NUMBER",
                f"Non-finite value {raw!r} is not a valid number.",
            )
        return val
    raise NormalizationError("INVALID_NUMBER", f"Value {raw!r} is not a valid number.")


def normalize_decimal(raw: Any) -> Optional[Decimal]:
    """Parse a finite Decimal strictly, rejecting bools, NaN/inf, commas, and units."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise NormalizationError(
            "INVALID_NUMBER",
            f"Boolean value {raw!r} is not a valid decimal number.",
        )
    if isinstance(raw, Decimal):
        if not raw.is_finite():
            raise NormalizationError(
                "INVALID_NUMBER",
                f"Non-finite value {raw!r} is not a valid decimal number.",
            )
        return raw
    if isinstance(raw, int):
        return Decimal(raw)
    if isinstance(raw, float):
        if not math.isfinite(raw):
            raise NormalizationError(
                "INVALID_NUMBER",
                f"Non-finite value {raw!r} is not a valid decimal number.",
            )
        return Decimal(str(raw))
    if isinstance(raw, str):
        cleaned = _clean_whitespace(raw)
        if not cleaned:
            return None
        if not _FLOAT_STR_RE.match(cleaned):
            raise NormalizationError(
                "INVALID_NUMBER",
                f"Value {raw!r} is not a valid decimal number.",
            )
        try:
            val = Decimal(cleaned)
        except InvalidOperation as exc:
            raise NormalizationError(
                "INVALID_NUMBER",
                f"Value {raw!r} is not a valid decimal number.",
            ) from exc
        if not val.is_finite():
            raise NormalizationError(
                "INVALID_NUMBER",
                f"Non-finite value {raw!r} is not a valid decimal number.",
            )
        return val
    raise NormalizationError(
        "INVALID_NUMBER",
        f"Value {raw!r} is not a valid decimal number.",
    )


def normalize_date(raw: Any) -> Optional[date]:
    """Parse native date/datetime or strict ISO-8601 dates; reject ambiguous formats."""
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    if isinstance(raw, (bool, int, float)):
        raise NormalizationError(
            "INVALID_DATE",
            f"Invalid date {raw!r}; numeric/serial dates are rejected, use ISO-8601 YYYY-MM-DD.",
        )
    if isinstance(raw, str):
        cleaned = _clean_whitespace(raw)
        if not cleaned:
            return None
        if _ISO_DATE_RE.match(cleaned):
            try:
                return date.fromisoformat(cleaned)
            except ValueError as exc:
                raise NormalizationError(
                    "INVALID_DATE",
                    f"Invalid calendar date {raw!r}; use ISO-8601 YYYY-MM-DD.",
                ) from exc
        if _ISO_DATETIME_RE.match(cleaned):
            iso_candidate = f"{cleaned[:-1]}+00:00" if cleaned.endswith("Z") else cleaned
            try:
                return datetime.fromisoformat(iso_candidate).date()
            except ValueError as exc:
                raise NormalizationError(
                    "INVALID_DATE",
                    f"Invalid ISO datetime {raw!r}; use ISO-8601 YYYY-MM-DD.",
                ) from exc
        raise NormalizationError(
            "INVALID_DATE",
            f"Invalid or ambiguous date {raw!r}; use ISO-8601 YYYY-MM-DD.",
        )
    raise NormalizationError(
        "INVALID_DATE",
        f"Invalid date {raw!r}; use ISO-8601 YYYY-MM-DD.",
    )


def normalize_bool(raw: Any) -> Optional[bool]:
    """Parse booleans from native bool/0/1 or true/false/yes/no/1/0 strings."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, int) and raw in (0, 1):
        return bool(raw)
    if isinstance(raw, float) and math.isfinite(raw) and raw in (0.0, 1.0):
        return bool(int(raw))
    if isinstance(raw, str):
        cleaned = _clean_whitespace(raw).lower()
        if not cleaned:
            return None
        if cleaned in {"true", "yes", "1"}:
            return True
        if cleaned in {"false", "no", "0"}:
            return False
    raise NormalizationError(
        "INVALID_BOOLEAN",
        f"Invalid boolean {raw!r}; expected true/false, yes/no, or 1/0.",
    )


def normalize_enum(raw: Any, allowed_values: Iterable[str]) -> Optional[str]:
    """Match a string case-insensitively to canonical enum values."""
    allowed = tuple(allowed_values)
    text = normalize_text(raw)
    if text is None:
        return None
    lookup = {item.lower(): item for item in allowed}
    matched = lookup.get(text.lower())
    if matched is not None:
        return matched
    raise NormalizationError(
        "INVALID_ENUM",
        f"Invalid value {raw!r}; allowed values: {', '.join(allowed)}.",
    )


def _normalize_field_value(field_spec: FieldSpec, raw_value: Any) -> Any:
    if field_spec.type == FieldType.STR:
        return normalize_text(raw_value)
    if field_spec.type == FieldType.ID:
        return normalize_identifier(raw_value)
    if field_spec.type == FieldType.INT:
        return normalize_int(raw_value)
    if field_spec.type == FieldType.FLOAT:
        return normalize_float(raw_value)
    if field_spec.type == FieldType.DECIMAL:
        return normalize_decimal(raw_value)
    if field_spec.type == FieldType.DATE:
        return normalize_date(raw_value)
    if field_spec.type == FieldType.BOOL:
        return normalize_bool(raw_value)
    if field_spec.type == FieldType.ENUM:
        return normalize_enum(raw_value, field_spec.allowed_values)
    raise ValueError(f"Unsupported FieldType {field_spec.type!r}")


def _resolve_raw_value(raw_row: Mapping[str, Any], field_spec: FieldSpec) -> Any:
    if field_spec.name in raw_row:
        return raw_row[field_spec.name]
    for alias in field_spec.aliases:
        if alias in raw_row:
            return raw_row[alias]
    return None


def normalize_row(
    spec: EntitySpec,
    raw_row: Mapping[str, Any],
) -> Tuple[Dict[str, Any], List[RowNormalizationIssue]]:
    """Normalize one raw row dict according to an EntitySpec schema."""
    record: Dict[str, Any] = {}
    if "__row_number__" in raw_row:
        record["__row_number__"] = raw_row["__row_number__"]

    issues: List[RowNormalizationIssue] = []
    for field_spec in spec.fields:
        raw_val = _resolve_raw_value(raw_row, field_spec)
        try:
            normalized = _normalize_field_value(field_spec, raw_val)
        except NormalizationError as exc:
            issues.append(
                RowNormalizationIssue(
                    column=field_spec.name,
                    code=exc.code,
                    message=exc.message,
                    raw_value=raw_val,
                )
            )
            continue

        if normalized is None and field_spec.required:
            issues.append(
                RowNormalizationIssue(
                    column=field_spec.name,
                    code="MISSING_REQUIRED_VALUE",
                    message=f"Required column '{field_spec.name}' is missing or empty.",
                    raw_value=raw_val,
                )
            )
            continue

        record[field_spec.name] = normalized

    return record, issues


__all__ = [
    "NormalizationError",
    "RowNormalizationIssue",
    "normalize_bool",
    "normalize_date",
    "normalize_decimal",
    "normalize_enum",
    "normalize_float",
    "normalize_header",
    "normalize_identifier",
    "normalize_int",
    "normalize_row",
    "normalize_text",
]
