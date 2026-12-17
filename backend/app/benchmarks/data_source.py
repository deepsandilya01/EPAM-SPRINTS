"""Shared PostgreSQL and explicit fixture data-loading helpers for CLI & benchmark scripts.

Reuses the existing database configuration, connection, GraphDataService, and explicit
JSON fixture loader without duplicating connection management or introducing silent JSON
fallbacks. All database connections remain strictly lazy (never triggered at import time).
"""

from __future__ import annotations

import pathlib
import re
from typing import Any, Literal

import networkx as nx
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from backend.app.core.config import get_database_url
from backend.app.core.exceptions import ReflowException
from backend.app.data.loader import load_scenario_dataset
from backend.app.database.connection import (
    DatabaseConfigError,
    DatabaseConnectionError,
    DatabaseEmptyError,
    mask_database_url,
    normalize_database_url,
    reset_engine,
)
from backend.app.domain.graph.builder import build_graph
from backend.app.domain.graph.traversal import get_downstream
from backend.app.services.graph_data_service import GraphDataService, graph_data_service

DataSourceChoice = Literal["db", "fixture"]
VALID_DATA_SOURCES: tuple[DataSourceChoice, ...] = ("db", "fixture")

CANONICAL_SUPPLIER_ID = "SUP-01"
CANONICAL_PART_ID = "PART-05"
CANONICAL_ORDERS: tuple[str, ...] = ("ORD-01", "ORD-02")

_DB_URI_RE = re.compile(r"postgres(?:ql)?(?:\+[a-z0-9_]+)?://[^\s'\"<>]+", re.IGNORECASE)


class BenchmarkPrerequisiteError(RuntimeError):
    """Raised when required canonical benchmark entities or relationships are missing."""


def sanitize_error_text(text: str) -> str:
    """Redact any accidental PostgreSQL connection URIs from error output."""
    return _DB_URI_RE.sub(lambda m: mask_database_url(m.group(0)), text)


def format_cli_error(exc: Exception) -> str:
    """Format an exception cleanly for CLI stderr without exposing database credentials."""
    if isinstance(exc, (DatabaseConfigError, DatabaseConnectionError, DatabaseEmptyError)):
        return sanitize_error_text(f"[{exc.code}] {exc.message}")
    if isinstance(exc, ReflowException):
        return sanitize_error_text(f"[{exc.code}] {exc.message}")
    if isinstance(exc, SQLAlchemyError):
        return (
            "[DATABASE_CONNECTION_ERROR] PostgreSQL database operation failed "
            f"({type(exc).__name__})."
        )
    if isinstance(exc, BenchmarkPrerequisiteError):
        return sanitize_error_text(f"[BENCHMARK_PREREQUISITE_ERROR] {exc}")
    return sanitize_error_text(f"[{type(exc).__name__}] {exc}")


def resolve_data_source(
    data_source: str | None = None,
    fixture_path: str | pathlib.Path | None = None,
) -> DataSourceChoice:
    """Resolve the authoritative data source mode ('db' by default, or explicit 'fixture')."""
    if data_source is None:
        return "fixture" if fixture_path is not None else "db"

    normalized = data_source.strip().lower()
    if normalized not in VALID_DATA_SOURCES:
        raise ValueError(
            f"Unsupported data source '{data_source}'. Expected 'db' or 'fixture'."
        )
    if normalized == "db" and fixture_path is not None:
        raise ValueError(
            "Cannot specify a fixture path when data_source is explicitly set to 'db'."
        )
    return normalized  # type: ignore[return-value]


def load_scenario_for_script(
    *,
    data_source: str | None = None,
    fixture_path: str | pathlib.Path | None = None,
    engine: Engine | None = None,
    data_service: GraphDataService | None = None,
) -> tuple[dict[str, Any], str]:
    """Load scenario payload strictly from PostgreSQL ('db') or explicit JSON fixture.

    Returns ``(scenario_dict, source_label)`` where ``source_label`` is
    ``"postgresql"`` or ``"json_fixture"``. Never falls back silently from
    PostgreSQL to JSON when the database is unconfigured, unreachable, or empty.
    """
    resolved = resolve_data_source(data_source, fixture_path)
    if resolved == "fixture":
        raw = load_scenario_dataset(fixture_path)
        return raw, "json_fixture"

    owns_engine = engine is None
    service = data_service or graph_data_service
    try:
        if owns_engine:
            normalize_database_url(get_database_url())
        raw = service.load_scenario(engine=engine)
        return raw, "postgresql"
    finally:
        if owns_engine:
            reset_engine()


def build_graph_for_script(
    *,
    data_source: str | None = None,
    fixture_path: str | pathlib.Path | None = None,
    engine: Engine | None = None,
    data_service: GraphDataService | None = None,
) -> tuple[nx.DiGraph, dict[str, Any], str]:
    """Load scenario data and build its NetworkX DiGraph without silent fallback."""
    scenario, source_label = load_scenario_for_script(
        data_source=data_source,
        fixture_path=fixture_path,
        engine=engine,
        data_service=data_service,
    )
    graph = build_graph(scenario)
    return graph, scenario, source_label


def extract_supplier_ids(graph: nx.DiGraph) -> frozenset[str]:
    """Extract authoritative supplier node identifiers from a constructed supply-chain graph."""
    return frozenset(
        str(node_id)
        for node_id, attrs in graph.nodes(data=True)
        if attrs.get("kind") == "supplier"
    )


def validate_canonical_benchmark_prerequisites(
    graph: nx.DiGraph,
    *,
    supplier_id: str = CANONICAL_SUPPLIER_ID,
    part_id: str = CANONICAL_PART_ID,
    expected_orders: tuple[str, ...] = CANONICAL_ORDERS,
    source_label: str = "postgresql",
) -> None:
    """Verify all canonical 8-hour SUP-01 benchmark prerequisites exist in ``graph``.

    Never substitutes another supplier or silently falls back to JSON fixtures.
    """
    missing: list[str] = []

    if supplier_id not in graph or graph.nodes[supplier_id].get("kind") != "supplier":
        missing.append(f"supplier node '{supplier_id}'")
    if part_id not in graph or graph.nodes[part_id].get("kind") != "part":
        missing.append(f"critical part node '{part_id}'")
    else:
        part_attrs = graph.nodes[part_id]
        stock_val = part_attrs.get("stock_on_hand", part_attrs.get("initial_stock_units"))
        if stock_val is None or float(stock_val) <= 0.0:
            missing.append(f"part '{part_id}' stock_on_hand")
        rate_val = part_attrs.get("daily_consumption", part_attrs.get("hourly_consumption_units"))
        if rate_val is None or float(rate_val) <= 0.0:
            missing.append(f"part '{part_id}' positive consumption rate")

    if supplier_id in graph and part_id in graph and not graph.has_edge(supplier_id, part_id):
        missing.append(f"supply edge '{supplier_id} -> {part_id}'")

    downstream = set(get_downstream(graph, supplier_id)) if supplier_id in graph else set()
    for order_id in expected_orders:
        if order_id not in graph or graph.nodes[order_id].get("kind") != "order":
            missing.append(f"customer order node '{order_id}'")
        elif supplier_id in graph and order_id not in downstream:
            missing.append(f"downstream path '{supplier_id} -> {order_id}'")

    if missing:
        raise BenchmarkPrerequisiteError(
            f"Canonical 8-hour SUP-01 benchmark prerequisites missing in {source_label}: "
            + ", ".join(missing)
            + ". No supplier substitution or JSON fallback was performed."
        )


__all__ = [
    "BenchmarkPrerequisiteError",
    "CANONICAL_ORDERS",
    "CANONICAL_PART_ID",
    "CANONICAL_SUPPLIER_ID",
    "DataSourceChoice",
    "VALID_DATA_SOURCES",
    "build_graph_for_script",
    "extract_supplier_ids",
    "format_cli_error",
    "load_scenario_for_script",
    "resolve_data_source",
    "sanitize_error_text",
    "validate_canonical_benchmark_prerequisites",
]
