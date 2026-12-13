from __future__ import annotations

from backend.app.domain.graph.traversal import trace_downstream_with_metrics
from backend.app.domain.validation.cycles import evaluate_acyclicity
from backend.app.domain.validation.edges import (
    validate_edge_records,
    validate_edge_relationships,
)
from backend.app.domain.validation.models import (
    AcyclicityPolicy,
    BaselineCounts,
    CheckStatus,
    Severity,
    ValidationCheck,
    ValidationError,
    ValidationPolicy,
    ValidationReport,
)
from backend.app.domain.validation.nodes import validate_node_records
from backend.app.domain.validation.reporting import format_console_report, save_json_report
from backend.app.domain.validation.validator import (
    validate_dataset_schema,
    validate_graph,
    validate_graph_topology,
    validate_networkx_graph,
    validate_raw_graph_data,
)

__all__ = [
    "AcyclicityPolicy",
    "BaselineCounts",
    "CheckStatus",
    "Severity",
    "ValidationCheck",
    "ValidationError",
    "ValidationPolicy",
    "ValidationReport",
    "evaluate_acyclicity",
    "format_console_report",
    "save_json_report",
    "trace_downstream_with_metrics",
    "validate_dataset_schema",
    "validate_edge_records",
    "validate_edge_relationships",
    "validate_graph",
    "validate_graph_topology",
    "validate_networkx_graph",
    "validate_node_records",
    "validate_raw_graph_data",
]
