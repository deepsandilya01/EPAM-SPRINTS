"""Sprint 2 end-to-end disruption simulation CLI demo."""

from __future__ import annotations

import json
import pathlib
import sys
from datetime import datetime, timezone
from uuid import uuid4

_REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.app.data.loader import load_scenario_dataset  # noqa: E402
from backend.app.graph.builder import build_graph  # noqa: E402
from backend.app.models.disruption import (  # noqa: E402
    DisruptionEvent,
    DisruptionType,
)
from backend.app.simulation.engine import run_disruption_simulation  # noqa: E402


def main() -> None:
    print("\n========== RE:FLOW SPRINT 2 ==========")

    # 1. Load actual scenario dataset
    scenario = load_scenario_dataset()
    print("\n[1] Scenario dataset loaded successfully")

    # 2. Construct NetworkX graph using canonical builder
    graph = build_graph(scenario)
    print("[2] Supply chain graph constructed")
    print(f"    Nodes: {graph.number_of_nodes()}")
    print(f"    Edges: {graph.number_of_edges()}")

    # 3. Create 8-hour supplier disruption
    event = DisruptionEvent(
        event_id=str(uuid4()),
        supplier_id="SUP-01",
        disruption_type=DisruptionType.SUPPLIER_DELAY,
        delay_duration_hours=8.0,
        created_at=datetime.now(timezone.utc),
        description="8-hour supplier delay demo",
    )

    print("\n[3] Disruption event created")
    print("    Supplier: SUP-01")
    print("    Delay: 8 hours")

    # 4. Execute complete simulation pipeline
    result = run_disruption_simulation(
        event=event,
        graph=graph,
        scenario=scenario,
    )

    # 5. Display results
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
