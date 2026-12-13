"""
Project: RE:Flow
Sprint: 3
File: backend/app/importing/parser.py

Primary Owner: Divyanshu Jain
Role: CSV/XLSX Parsing & Normalization (IMP-02, IMP-03, IMP-04)

Purpose:
Strict CSV and multi-sheet XLSX parser producing normalized records,
dependency-ordered entity collections, and structured error/warning issues.
Exposes ``parse_file``, ``parse_bytes``, and the ``parse_import_bytes``
compatibility shim required by ``ImportService``.
"""

from __future__ import annotations

import csv
import importlib
import io
import pathlib
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from backend.app.domain.importing.adapters import to_validator_bundle
from backend.app.domain.importing.normalizer import normalize_header, normalize_row
from backend.app.domain.importing.templates import (
    ALLOWED_EXTENSIONS,
    ENTITY_ORDER,
    ENTITY_SPECS,
    MAX_FILE_SIZE_BYTES,
    REQUIRED_SHEETS,
    EntitySpec,
    resolve_entity,
)


def _json_safe(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


@dataclass(frozen=True)
class ParseIssue:
    """Structured file-, sheet-, header-, or row-level parse error/warning."""

    code: str
    message: str
    severity: str = "error"  # "error" | "warning"
    file: str = ""
    sheet: Optional[str] = None
    row_number: Optional[int] = None
    column: Optional[str] = None
    value: Any = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize issue to a plain dictionary."""
        data = asdict(self)
        data["value"] = _json_safe(self.value)
        return data


@dataclass
class ParsedEntity:
    """Normalized rows and header metadata for one parsed supply-chain entity."""

    entity: str
    sheet_name: str
    source_file: str
    headers: List[str]
    records: List[Dict[str, Any]] = field(default_factory=list)
    row_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Serialize entity summary and normalized records to a plain dictionary."""
        return {
            "entity": self.entity,
            "sheet_name": self.sheet_name,
            "source_file": self.source_file,
            "headers": list(self.headers),
            "row_count": self.row_count,
            "records": [
                {k: _json_safe(v) for k, v in rec.items()} for rec in self.records
            ],
        }


@dataclass
class ParseResult:
    """Complete outcome returned by ``parse_file`` and ``parse_bytes``."""

    status: str  # "success" | "partial" | "failed"
    entities: Dict[str, ParsedEntity] = field(default_factory=dict)
    records: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)
    errors: List[ParseIssue] = field(default_factory=list)
    warnings: List[ParseIssue] = field(default_factory=list)
    source_file: str = ""
    file_type: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the full ParseResult to a JSON-friendly dictionary."""
        return {
            "status": self.status,
            "source_file": self.source_file,
            "file_type": self.file_type,
            "entities": {k: v.to_dict() for k, v in self.entities.items()},
            "records": {
                k: [{rk: _json_safe(rv) for rk, rv in row.items()} for row in rows]
                for k, rows in self.records.items()
            },
            "errors": [err.to_dict() for err in self.errors],
            "warnings": [warn.to_dict() for warn in self.warnings],
        }


def ordered_entities(result: ParseResult) -> List[ParsedEntity]:
    """Return ParsedEntity objects in canonical ``ENTITY_ORDER`` dependency order."""
    return [result.entities[key] for key in ENTITY_ORDER if key in result.entities]


def _failed_result(
    *,
    source_file: str,
    file_type: str,
    code: str,
    message: str,
    sheet: Optional[str] = None,
    row_number: Optional[int] = None,
    column: Optional[str] = None,
    value: Any = None,
) -> ParseResult:
    return ParseResult(
        status="failed",
        source_file=source_file,
        file_type=file_type,
        errors=[
            ParseIssue(
                code=code,
                message=message,
                severity="error",
                file=source_file,
                sheet=sheet,
                row_number=row_number,
                column=column,
                value=value,
            )
        ],
    )


def _has_unclosed_csv_quote(text: str) -> bool:
    """Detect EOF inside an unclosed CSV quoted field (not flagged by stdlib csv)."""
    in_quotes = False
    at_field_start = True
    i = 0
    length = len(text)
    while i < length:
        ch = text[i]
        if in_quotes:
            if ch == '"':
                if i + 1 < length and text[i + 1] == '"':
                    i += 2
                    continue
                in_quotes = False
            i += 1
            continue
        if at_field_start and ch == '"':
            in_quotes = True
            at_field_start = False
        elif ch in (",", "\n", "\r"):
            at_field_start = True
        else:
            at_field_start = False
        i += 1
    return in_quotes


def _infer_entity_from_headers(raw_headers: Sequence[str]) -> Optional[str]:
    """Infer entity from CSV headers ONLY when unambiguous; never guess."""
    normalized = {normalize_header(h) for h in raw_headers if normalize_header(h)}
    if not normalized:
        return None

    candidates: List[str] = []
    for key in ENTITY_ORDER:
        spec = ENTITY_SPECS[key]
        mapped = {spec.alias_map[h] for h in normalized if h in spec.alias_map}
        req_names = {f.name for f in spec.required_fields}
        if not req_names.issubset(mapped):
            continue
        # Require at least one entity-specific (non-generic 'id') primary key match.
        primary_field = spec.fields[0]
        non_generic_tokens = {primary_field.name, *(a for a in primary_field.aliases if a != "id")}
        if not (normalized & non_generic_tokens):
            continue
        candidates.append(key)

    # Disambiguate strict supersets when composite/line keys are present.
    if len(candidates) > 1:
        filtered = list(candidates)
        if "order_lines" in filtered and "orders" in filtered:
            if "order_line_id" in normalized or "order_line_code" in normalized or "ordered_quantity" in normalized:
                filtered.remove("orders")
        if "supplier_materials" in filtered and ("suppliers" in filtered or "materials" in filtered):
            if "name" not in normalized:
                filtered = [c for c in filtered if c not in ("suppliers", "materials")]
        if "bom" in filtered and ("materials" in filtered or "products" in filtered):
            if "name" not in normalized:
                filtered = [c for c in filtered if c not in ("materials", "products")]
        if "inventory" in filtered and "warehouses" in filtered:
            if "item_type" in normalized or "item_id" in normalized:
                filtered.remove("warehouses")
        candidates = filtered

    return candidates[0] if len(candidates) == 1 else None


def _trim_trailing_empty_headers(raw_header_row: Sequence[Any]) -> List[Any]:
    cells = list(raw_header_row)
    while cells and normalize_header(cells[-1]) == "":
        cells.pop()
    return cells


def _is_blank_row(values: Sequence[Any]) -> bool:
    for val in values:
        if val is None:
            continue
        if isinstance(val, str):
            if val.replace("\u00a0", " ").strip() != "":
                return False
        else:
            return False
    return True


def _parse_entity_table(
    *,
    spec: EntitySpec,
    sheet_name: str,
    source_file: str,
    raw_header_row: Sequence[Any],
    data_rows: List[Tuple[int, Sequence[Any]]],
    errors: List[ParseIssue],
    warnings: List[ParseIssue],
) -> Optional[ParsedEntity]:
    """Validate headers and normalize rows for one resolved CSV or XLSX table."""
    trimmed_headers = _trim_trailing_empty_headers(raw_header_row)
    if not trimmed_headers:
        errors.append(
            ParseIssue(
                code="EMPTY_SHEET",
                message=f"Sheet '{sheet_name}' contains an empty header row.",
                severity="error",
                file=source_file,
                sheet=sheet_name,
                row_number=1,
            )
        )
        return None

    col_mapping: List[Optional[str]] = []
    seen_headers: Set[str] = set()
    canonical_headers: List[str] = []
    has_blocking_header_error = False

    for idx, raw_h in enumerate(trimmed_headers):
        norm_h = normalize_header(raw_h)
        if not norm_h:
            has_non_empty_data = any(
                idx < len(vals) and not _is_blank_row([vals[idx]])
                for _, vals in data_rows
            )
            if has_non_empty_data:
                warnings.append(
                    ParseIssue(
                        code="UNKNOWN_HEADER",
                        message=f"Blank column header at column {idx + 1} in '{sheet_name}' was dropped.",
                        severity="warning",
                        file=source_file,
                        sheet=sheet_name,
                        row_number=1,
                        column=f"column_{idx + 1}",
                        value=raw_h,
                    )
                )
            col_mapping.append(None)
            continue

        canonical_col = spec.alias_map.get(norm_h)
        dedup_key = canonical_col or norm_h
        if dedup_key in seen_headers:
            errors.append(
                ParseIssue(
                    code="DUPLICATE_HEADER",
                    message=(
                        f"Duplicate header '{raw_h}' (maps to '{dedup_key}') in '{sheet_name}'."
                    ),
                    severity="error",
                    file=source_file,
                    sheet=sheet_name,
                    row_number=1,
                    column=dedup_key,
                    value=raw_h,
                )
            )
            has_blocking_header_error = True
            col_mapping.append(None)
            continue

        seen_headers.add(dedup_key)
        if canonical_col is None:
            # ASSUMPTION: Unknown/extra columns emit UNKNOWN_HEADER warnings and are dropped.
            warnings.append(
                ParseIssue(
                    code="UNKNOWN_HEADER",
                    message=f"Unknown column '{raw_h}' in '{sheet_name}' was ignored and dropped.",
                    severity="warning",
                    file=source_file,
                    sheet=sheet_name,
                    row_number=1,
                    column=norm_h,
                    value=raw_h,
                )
            )
            col_mapping.append(None)
        else:
            col_mapping.append(canonical_col)
            canonical_headers.append(canonical_col)

    present_canonical = set(canonical_headers)
    for req_field in spec.required_fields:
        if req_field.name not in present_canonical:
            errors.append(
                ParseIssue(
                    code="MISSING_REQUIRED_HEADER",
                    message=f"Sheet '{sheet_name}' is missing required header '{req_field.name}'.",
                    severity="error",
                    file=source_file,
                    sheet=sheet_name,
                    row_number=1,
                    column=req_field.name,
                )
            )
            has_blocking_header_error = True

    if has_blocking_header_error:
        return None

    valid_records: List[Dict[str, Any]] = []
    header_width = len(trimmed_headers)

    for row_num, values in data_rows:
        if _is_blank_row(values):
            continue

        if len(values) > header_width and not _is_blank_row(values[header_width:]):
            errors.append(
                ParseIssue(
                    code="MALFORMED_CSV",
                    message=(
                        f"Row {row_num} in '{sheet_name}' has {len(values)} columns "
                        f"but header defines {header_width}."
                    ),
                    severity="error",
                    file=source_file,
                    sheet=sheet_name,
                    row_number=row_num,
                    value=list(values[header_width:]),
                )
            )
            continue

        raw_row: Dict[str, Any] = {"__row_number__": row_num}
        for col_idx, col_name in enumerate(col_mapping):
            if col_name is None:
                continue
            raw_row[col_name] = values[col_idx] if col_idx < len(values) else None

        normalized_record, row_issues = normalize_row(spec, raw_row)
        if row_issues:
            for issue in row_issues:
                errors.append(
                    ParseIssue(
                        code=issue.code,
                        message=issue.message,
                        severity="error",
                        file=source_file,
                        sheet=sheet_name,
                        row_number=row_num,
                        column=issue.column,
                        value=issue.raw_value,
                    )
                )
            continue

        # Restrict emitted row fields to present canonical headers + __row_number__
        # while retaining missing optional canonical fields as None.
        valid_records.append(normalized_record)

    return ParsedEntity(
        entity=spec.key,
        sheet_name=sheet_name,
        source_file=source_file,
        headers=canonical_headers,
        records=valid_records,
        row_count=len(valid_records),
    )


def _finalize_result(
    *,
    source_file: str,
    file_type: str,
    parsed_entities: Dict[str, ParsedEntity],
    errors: List[ParseIssue],
    warnings: List[ParseIssue],
    file_or_sheet_blocking: bool,
) -> ParseResult:
    ordered_map: Dict[str, ParsedEntity] = {}
    ordered_records: Dict[str, List[Dict[str, Any]]] = {}
    for key in ENTITY_ORDER:
        if key in parsed_entities:
            ordered_map[key] = parsed_entities[key]
            ordered_records[key] = parsed_entities[key].records

    total_valid_rows = sum(len(rows) for rows in ordered_records.values())
    if not errors:
        status = "success"
    elif file_or_sheet_blocking or (not ordered_map) or (total_valid_rows == 0 and errors):
        status = "failed"
    else:
        status = "partial"

    return ParseResult(
        status=status,
        entities=ordered_map,
        records=ordered_records,
        errors=errors,
        warnings=warnings,
        source_file=source_file,
        file_type=file_type,
    )


def parse_csv(
    *,
    filename: str,
    content: bytes,
    entity_type: Optional[str] = None,
    source_file: Optional[str] = None,
) -> ParseResult:
    """Parse UTF-8 comma-delimited CSV bytes into a normalized ParseResult."""
    display_file = source_file or filename
    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        return _failed_result(
            source_file=display_file,
            file_type="csv",
            code="ENCODING_ERROR",
            message=f"CSV file must be UTF-8 encoded: {exc}",
        )

    if not decoded.strip():
        return _failed_result(
            source_file=display_file,
            file_type="csv",
            code="EMPTY_FILE",
            message="CSV file is empty.",
        )

    if _has_unclosed_csv_quote(decoded):
        return _failed_result(
            source_file=display_file,
            file_type="csv",
            code="MALFORMED_CSV",
            message="Malformed CSV: unclosed quote before end of file.",
        )

    try:
        # ASSUMPTION: Comma-delimited only; strict quoting rejects malformed quotes.
        reader = csv.reader(io.StringIO(decoded), delimiter=",", strict=True)
        raw_rows = list(reader)
    except csv.Error as exc:
        return _failed_result(
            source_file=display_file,
            file_type="csv",
            code="MALFORMED_CSV",
            message=f"Malformed CSV syntax: {exc}",
        )

    if not raw_rows or not _trim_trailing_empty_headers(raw_rows[0]):
        return _failed_result(
            source_file=display_file,
            file_type="csv",
            code="EMPTY_SHEET",
            message="CSV file contains no header row.",
            row_number=1,
        )

    resolved_key: Optional[str] = None
    if entity_type is not None:
        resolved_key = resolve_entity(entity_type)
        if resolved_key is None:
            return _failed_result(
                source_file=display_file,
                file_type="csv",
                code="UNREADABLE_FILE",
                message=f"Unknown entity_type '{entity_type}'.",
            )
    else:
        resolved_key = resolve_entity(filename)
        if resolved_key is None:
            resolved_key = _infer_entity_from_headers(raw_rows[0])
        if resolved_key is None:
            return _failed_result(
                source_file=display_file,
                file_type="csv",
                code="MISSING_REQUIRED_SHEET",
                message=(
                    f"Could not unambiguously determine entity type for '{filename}'. "
                    "Use an official CSV filename or pass entity_type."
                ),
            )

    spec = ENTITY_SPECS[resolved_key]
    data_rows = [(idx, row) for idx, row in enumerate(raw_rows[1:], start=2)]
    errors: List[ParseIssue] = []
    warnings: List[ParseIssue] = []
    parsed_entity = _parse_entity_table(
        spec=spec,
        sheet_name=spec.sheet_name,
        source_file=display_file,
        raw_header_row=raw_rows[0],
        data_rows=data_rows,
        errors=errors,
        warnings=warnings,
    )

    parsed_entities: Dict[str, ParsedEntity] = {}
    if parsed_entity is not None:
        parsed_entities[spec.key] = parsed_entity

    header_or_sheet_blocking = parsed_entity is None
    return _finalize_result(
        source_file=display_file,
        file_type="csv",
        parsed_entities=parsed_entities,
        errors=errors,
        warnings=warnings,
        file_or_sheet_blocking=header_or_sheet_blocking,
    )


def parse_xlsx(
    *,
    filename: str,
    content: bytes,
    entity_type: Optional[str] = None,
    require_all_sheets: bool = True,
    source_file: Optional[str] = None,
) -> ParseResult:
    """Parse an XLSX workbook into a dependency-ordered ParseResult."""
    display_file = source_file or filename
    try:
        openpyxl = importlib.import_module("openpyxl")
    except ImportError as exc:  # pragma: no cover
        return _failed_result(
            source_file=display_file,
            file_type="xlsx",
            code="UNREADABLE_FILE",
            message=f"openpyxl is required to parse .xlsx workbooks: {exc}",
        )

    explicit_key: Optional[str] = None
    if entity_type is not None:
        explicit_key = resolve_entity(entity_type)
        if explicit_key is None:
            return _failed_result(
                source_file=display_file,
                file_type="xlsx",
                code="UNREADABLE_FILE",
                message=f"Unknown entity_type '{entity_type}'.",
            )

    wb = None
    errors: List[ParseIssue] = []
    warnings: List[ParseIssue] = []
    parsed_entities: Dict[str, ParsedEntity] = {}
    present_sheet_keys: Set[str] = set()
    header_or_sheet_blocking = False

    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sheet_names = list(wb.sheetnames)
        if not sheet_names:
            return _failed_result(
                source_file=display_file,
                file_type="xlsx",
                code="EMPTY_FILE",
                message="XLSX workbook contains no worksheets.",
            )

        for sheet_name in sheet_names:
            canonical_key = resolve_entity(sheet_name)
            if canonical_key is None and len(sheet_names) == 1 and explicit_key is not None:
                canonical_key = explicit_key

            if canonical_key is None:
                warnings.append(
                    ParseIssue(
                        code="UNKNOWN_HEADER",
                        message=f"Ignored unrelated worksheet '{sheet_name}'.",
                        severity="warning",
                        file=display_file,
                        sheet=sheet_name,
                    )
                )
                continue

            if canonical_key in present_sheet_keys:
                errors.append(
                    ParseIssue(
                        code="DUPLICATE_HEADER",
                        message=(
                            f"Worksheet '{sheet_name}' duplicates entity '{canonical_key}' "
                            "already present in workbook."
                        ),
                        severity="error",
                        file=display_file,
                        sheet=sheet_name,
                    )
                )
                header_or_sheet_blocking = True
                continue

            present_sheet_keys.add(canonical_key)
            ws = wb[sheet_name]
            rows_iter = ws.iter_rows(values_only=True)
            header_row = next(rows_iter, None)
            if header_row is None or not _trim_trailing_empty_headers(header_row):
                errors.append(
                    ParseIssue(
                        code="EMPTY_SHEET",
                        message=f"Worksheet '{sheet_name}' is empty or missing a header row.",
                        severity="error",
                        file=display_file,
                        sheet=sheet_name,
                        row_number=1,
                    )
                )
                header_or_sheet_blocking = True
                continue

            data_rows = [(idx, values) for idx, values in enumerate(rows_iter, start=2)]
            spec = ENTITY_SPECS[canonical_key]
            parsed_entity = _parse_entity_table(
                spec=spec,
                sheet_name=sheet_name,
                source_file=display_file,
                raw_header_row=header_row,
                data_rows=data_rows,
                errors=errors,
                warnings=warnings,
            )
            if parsed_entity is None:
                header_or_sheet_blocking = True
            else:
                parsed_entities[canonical_key] = parsed_entity
    except Exception as exc:
        return _failed_result(
            source_file=display_file,
            file_type="xlsx",
            code="CORRUPT_WORKBOOK",
            message=f"Corrupt or unreadable .xlsx workbook: {exc}",
        )
    finally:
        if wb is not None:
            wb.close()

    if require_all_sheets and explicit_key is None:
        for req_sheet in REQUIRED_SHEETS:
            req_key = resolve_entity(req_sheet)
            if req_key and req_key not in present_sheet_keys:
                errors.append(
                    ParseIssue(
                        code="MISSING_REQUIRED_SHEET",
                        message=f"Required worksheet '{req_sheet}' is missing from workbook.",
                        severity="error",
                        file=display_file,
                        sheet=req_sheet,
                    )
                )
                header_or_sheet_blocking = True

    if not present_sheet_keys and not errors:
        errors.append(
            ParseIssue(
                code="MISSING_REQUIRED_SHEET",
                message=(
                    "XLSX workbook contained no recognized template worksheets "
                    f"(expected sheets such as {', '.join(REQUIRED_SHEETS[:5])}, ...)."
                ),
                severity="error",
                file=display_file,
            )
        )
        header_or_sheet_blocking = True

    return _finalize_result(
        source_file=display_file,
        file_type="xlsx",
        parsed_entities=parsed_entities,
        errors=errors,
        warnings=warnings,
        file_or_sheet_blocking=header_or_sheet_blocking,
    )


def parse_bytes(
    filename: str,
    content: bytes,
    entity_type: Optional[str] = None,
    *,
    require_all_sheets: bool = True,
    source_file: Optional[str] = None,
) -> ParseResult:
    """Parse raw CSV or XLSX bytes into a validated, normalized ParseResult."""
    display_file = source_file or filename or ""
    if not filename or "." not in filename:
        return _failed_result(
            source_file=display_file,
            file_type="",
            code="UNSUPPORTED_EXTENSION",
            message="Uploaded file must include a .csv or .xlsx extension.",
        )

    ext = f".{filename.rsplit('.', 1)[-1].lower()}"
    file_type = ext.lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        return _failed_result(
            source_file=display_file,
            file_type=file_type,
            code="UNSUPPORTED_EXTENSION",
            message=f"Unsupported file extension '{ext}'. Only .csv and .xlsx are supported.",
        )

    if not content:
        return _failed_result(
            source_file=display_file,
            file_type=file_type,
            code="EMPTY_FILE",
            message="File is empty.",
        )

    if len(content) > MAX_FILE_SIZE_BYTES:
        return _failed_result(
            source_file=display_file,
            file_type=file_type,
            code="FILE_TOO_LARGE",
            message=(
                f"File size ({len(content)} bytes) exceeds maximum allowed limit "
                f"of {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB."
            ),
        )

    if ext == ".csv":
        return parse_csv(
            filename=filename,
            content=content,
            entity_type=entity_type,
            source_file=display_file,
        )

    return parse_xlsx(
        filename=filename,
        content=content,
        entity_type=entity_type,
        require_all_sheets=require_all_sheets,
        source_file=display_file,
    )


def parse_file(
    path: str | pathlib.Path,
    entity_type: Optional[str] = None,
    *,
    require_all_sheets: bool = True,
) -> ParseResult:
    """Parse a CSV or XLSX file on disk without mutating the source file."""
    file_path = pathlib.Path(path)
    source_str = str(file_path)

    if not file_path.exists() or not file_path.is_file():
        return _failed_result(
            source_file=source_str,
            file_type=file_path.suffix.lower().lstrip("."),
            code="FILE_NOT_FOUND",
            message=f"File not found: '{source_str}'.",
        )

    ext = file_path.suffix.lower()
    file_type = ext.lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        return _failed_result(
            source_file=source_str,
            file_type=file_type,
            code="UNSUPPORTED_EXTENSION",
            message=f"Unsupported file extension '{ext or '(none)'}'. Only .csv and .xlsx are supported.",
        )

    try:
        file_size = file_path.stat().st_size
    except OSError as exc:
        return _failed_result(
            source_file=source_str,
            file_type=file_type,
            code="UNREADABLE_FILE",
            message=f"Could not inspect file '{source_str}': {exc}",
        )

    if file_size == 0:
        return _failed_result(
            source_file=source_str,
            file_type=file_type,
            code="EMPTY_FILE",
            message=f"File '{source_str}' is empty.",
        )

    if file_size > MAX_FILE_SIZE_BYTES:
        return _failed_result(
            source_file=source_str,
            file_type=file_type,
            code="FILE_TOO_LARGE",
            message=(
                f"File size ({file_size} bytes) exceeds maximum allowed limit "
                f"of {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB."
            ),
        )

    try:
        raw_bytes = file_path.read_bytes()
    except OSError as exc:
        return _failed_result(
            source_file=source_str,
            file_type=file_type,
            code="UNREADABLE_FILE",
            message=f"Could not read file '{source_str}': {exc}",
        )

    return parse_bytes(
        filename=file_path.name,
        content=raw_bytes,
        entity_type=entity_type,
        require_all_sheets=require_all_sheets,
        source_file=source_str,
    )


def parse_import_bytes(
    filename: str,
    content: bytes,
    entity_type: Optional[str] = None,
) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, List[str]], Dict[str, str]]:
    """
    Compatibility shim for ``ImportService._parse_payload``.

    Accepts partial/scoped workbooks (``require_all_sheets=False``), adapts
    entity/field names to Aadee's validator vocabulary, and raises
    ``ValueError`` on file-level or blocking structural failures.
    """
    result = parse_bytes(
        filename=filename,
        content=content,
        entity_type=entity_type,
        require_all_sheets=False,
    )
    if result.status == "failed" or not result.records:
        message = (
            result.errors[0].message
            if result.errors
            else f"Could not parse import file '{filename}'."
        )
        raise ValueError(message)

    return to_validator_bundle(result)


__all__ = [
    "ParseIssue",
    "ParseResult",
    "ParsedEntity",
    "ordered_entities",
    "parse_bytes",
    "parse_csv",
    "parse_file",
    "parse_import_bytes",
    "parse_xlsx",
]
