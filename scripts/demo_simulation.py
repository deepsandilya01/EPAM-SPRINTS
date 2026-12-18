"""End-to-end disruption simulation CLI demo."""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from typing import Any

from sqlalchemy.engine import Engine

_REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.app.benchmarks.data_source import (  # noqa: E402
    CANONICAL_SUPPLIER_ID,
    build_graph_for_script,
    extract_supplier_ids,
    format_cli_error,
    validate_canonical_benchmark_prerequisites,
)
from backend.app.domain.simulation.engine import run_disruption_simulation  # noqa: E402
from backend.app.domain.simulation.events import create_disruption_event  # noqa: E402
from backend.app.models.disruption import DisruptionType  # noqa: E402


def run_demo(
    *,
    data_source: str | None = None,
    fixture_path: str | pathlib.Path | None = None,
    supplier_id: str = CANONICAL_SUPPLIER_ID,
    delay_hours: float = 8.0,
    engine: Engine | None = None,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Load graph data from PostgreSQL (default) or explicit fixture and run simulation."""
    graph, scenario, source_label = build_graph_for_script(
        data_source=data_source,
        fixture_path=fixture_path,
        engine=engine,
    )

    is_canonical = (
        supplier_id == CANONICAL_SUPPLIER_ID and float(delay_hours) == 8.0
    )
    if is_canonical:
        validate_canonical_benchmark_prerequisites(
            graph,
            supplier_id=supplier_id,
            source_label=source_label,
        )

    valid_suppliers = extract_supplier_ids(graph)
    event = create_disruption_event(
        supplier_id=supplier_id,
        disruption_type=DisruptionType.SUPPLIER_DELAY,
        delay_duration_hours=delay_hours,
        description=f"{delay_hours:g}-hour supplier delay demo",
        valid_supplier_ids=valid_suppliers,
    )
    result = run_disruption_simulation(
        event=event,
        graph=graph,
        scenario=scenario,
    )
    graph_summary = {
        "nodes": graph.number_of_nodes(),
        "edges": graph.number_of_edges(),
        "data_source": source_label,
    }
    return result, graph_summary, source_label


def main() -> None:
    parser = argparse.ArgumentParser(
        description="RE:Flow End-to-End Disruption Simulation CLI Demo"
    )
    parser.add_argument(
        "--data-source",
        choices=["db", "fixture"],
        default=None,
        help="Authoritative data source: 'db' (PostgreSQL, default) or 'fixture' (explicit JSON)",
    )
    parser.add_argument(
        "--fixture-path",
        type=str,
        default=None,
        help="Optional JSON fixture file path (implies --data-source fixture unless --data-source db)",
    )
    parser.add_argument(
        "--supplier-id",
        type=str,
        default=CANONICAL_SUPPLIER_ID,
        help=f"Supplier ID to disrupt (default canonical: {CANONICAL_SUPPLIER_ID})",
    )
    parser.add_argument(
        "--delay-hours",
        type=float,
        default=8.0,
        help="Delay duration in hours (default canonical: 8.0)",
    )
    args = parser.parse_args()

    print("\n========== RE:FLOW DISRUPTION SIMULATION ==========")

    try:
        result, graph_summary, source_label = run_demo(
            data_source=args.data_source,
            fixture_path=args.fixture_path,
            supplier_id=args.supplier_id,
            delay_hours=args.delay_hours,
        )
    except Exception as exc:
        print(format_cli_error(exc), file=sys.stderr)
        sys.exit(1)

    print(f"\n[1] Scenario dataset loaded successfully (source={source_label})")
    print("[2] Supply chain graph constructed")
    print(f"    Nodes: {graph_summary['nodes']}")
    print(f"    Edges: {graph_summary['edges']}")

    print("\n[3] Disruption event created")
    print(f"    Supplier: {args.supplier_id}")
    print(f"    Delay: {args.delay_hours:g} hours")

    print("\n========== SIMULATION RESULTS ==========")
    print("\nStatus:", result["status"])
    print("\nAffected parts:")
    print(result["impact"]["affected_parts"])
    print("\nAffected products:")
    print(result["impact"]["affected_products"])
    print("\nRipple-affected orders:")
    print(result["impact"]["affected_orders"])
    print("\nCritical part:")
    print(result["critical_part"])
    print("\nStockout prediction:")
    print(json.dumps(result["stockout"], indent=4, default=str))
    print("\nIntervention window:")
    print(json.dumps(result["intervention"], indent=4, default=str))
    print("\nPipeline execution time:")
    print(result["pipeline_elapsed_ms"], "ms")
    print("\nUnder 25 ms:", result["under_25ms"])
    print("\n========== DEMO COMPLETED ==========")


if __name__ == "__main__":
    main()
