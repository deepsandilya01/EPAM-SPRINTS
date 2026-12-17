from __future__ import annotations

import pathlib
import platform
import sys
import time
from typing import Any

from sqlalchemy.engine import Engine

from backend.app.benchmarks.benchmark_results import BenchmarkResultAggregator
from backend.app.benchmarks.data_source import load_scenario_for_script
from backend.app.domain.graph.builder import build_graph


def run_graph_construction_benchmark(
    iterations: int = 100,
    dataset_path: str | pathlib.Path | None = None,
    *,
    data_source: str | None = None,
    engine: Engine | None = None,
) -> dict[str, Any]:
    """
    Measure NetworkX DiGraph construction latency over multiple iterations.

    Defaults to PostgreSQL via ``GraphDataService`` unless ``data_source='fixture'``
    or an explicit ``dataset_path`` fixture is provided. Never falls back silently
    from PostgreSQL to JSON.
    """
    raw_data, resolved_source = load_scenario_for_script(
        data_source=data_source,
        fixture_path=dataset_path,
        engine=engine,
    )
    aggregator = BenchmarkResultAggregator(
        operation_name="Graph Construction (build_graph)",
        sla_threshold_ms=50.0,
    )

    # Warmup run
    G = build_graph(raw_data)

    for _ in range(iterations):
        t0 = time.perf_counter_ns()
        G = build_graph(raw_data)
        t1 = time.perf_counter_ns()
        aggregator.record((t1 - t0) / 1_000_000.0)

    stats = aggregator.compute_statistics()
    stats["data_source"] = resolved_source
    stats["environment"] = {
        "python_version": sys.version.split()[0],
        "system": platform.system(),
        "release": platform.release(),
    }
    stats["node_count"] = G.number_of_nodes()
    stats["edge_count"] = G.number_of_edges()
    return stats
