"""Service layer wrapping the disruption simulation engine for API routes and tests."""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING, Any, Dict, Optional

import networkx as nx

from backend.app.domain.simulation.engine import run_disruption_simulation
from backend.app.domain.simulation.events import create_disruption_event
from backend.app.domain.simulation.intervention import DEFAULT_AT_RISK_THRESHOLD_HOURS
from backend.app.models.disruption import DisruptionEvent, DisruptionType
from backend.app.services.graph_service import service_instance

if TYPE_CHECKING:
    from backend.app.services.graph_service import GraphService

logger = logging.getLogger(__name__)

_SIM_LOCK = threading.RLock()


class SimulationService:
    """High-level service orchestrating disruption simulations.

    Reuses the active supply-chain graph from GraphService (read-only) and caches
    scenario metadata for repeated simulation runs.
    """

    def __init__(
        self,
        graph: nx.DiGraph | None = None,
        scenario: Dict[str, Any] | None = None,
        graph_service: Optional[GraphService] = None,
    ) -> None:
        target_gs = graph_service or service_instance
        self._graph_service = target_gs
        self._graph = graph or target_gs.get_graph()
        self._scenario = scenario or target_gs.get_scenario_data()
        self._sim_config = self._scenario.get("simulation", {})

    def simulate(
        self,
        event: DisruptionEvent,
        *,
        simulation_horizon_hours: int | None = None,
        recovery_lead_time_hours: float | None = None,
        current_hour: float = 0.0,
        production_duration_hours: float | None = None,
        at_risk_threshold_hours: float = DEFAULT_AT_RISK_THRESHOLD_HOURS,
    ) -> Dict[str, Any]:
        """Run the full disruption pipeline for the given event.

        Parameters
        ----------
        event : DisruptionEvent
            Validated disruption event payload.
        simulation_horizon_hours : int, optional
            Override simulation window (default: from dataset or 72).
        recovery_lead_time_hours : float, optional
            Explicit recovery lead time override in hours (preserves 0.0).
        current_hour : float, default 0.0
            Current simulation elapsed hour (>= 0.0).
        production_duration_hours : float, optional
            Explicit production duration override in hours.
        at_risk_threshold_hours : float, default 2.0
            Window threshold in hours below which feasible orders are flagged AT_RISK.

        Returns
        -------
        dict
            Complete simulation result with event, impact, depletion,
            stockout, intervention, Stage 4 per-material/per-order intervention windows,
            material_impacts, aggregate_impact, production_unit_feasibility, timing,
            and pipeline_elapsed_ms.

        Raises
        ------
        ValueError
            If the supplier_id is missing or current_hour is negative.
        """
        if event.supplier_id not in self._graph:
            raise ValueError(
                f"Supplier '{event.supplier_id}' not found in graph. "
                f"Available suppliers: {[n for n, d in self._graph.nodes(data=True) if d.get('kind') == 'supplier']}"
            )

        with _SIM_LOCK:
            return run_disruption_simulation(
                event=event,
                graph=self._graph,
                scenario=self._scenario,
                simulation_horizon_hours=simulation_horizon_hours,
                recovery_lead_time_hours=recovery_lead_time_hours,
                current_hour=current_hour,
                production_duration_hours=production_duration_hours,
                at_risk_threshold_hours=at_risk_threshold_hours,
            )

    def _get_valid_supplier_ids(self) -> set[str]:
        """Collect active supplier node IDs from the authoritative active graph."""
        return {
            str(n)
            for n, attrs in self._graph.nodes(data=True)
            if attrs.get("kind") == "supplier"
        }

    def simulate_from_params(
        self,
        supplier_id: str,
        delay_duration_hours: float = 8.0,
        disruption_type: str = "SUPPLIER_DELAY",
        description: str = "",
        *,
        simulation_horizon_hours: int | None = None,
        recovery_lead_time_hours: float | None = None,
        current_hour: float = 0.0,
        production_duration_hours: float | None = None,
        at_risk_threshold_hours: float = DEFAULT_AT_RISK_THRESHOLD_HOURS,
    ) -> Dict[str, Any]:
        """Create a DisruptionEvent from raw request parameters and run the simulation."""
        dtype = DisruptionType(disruption_type)
        valid_suppliers = self._get_valid_supplier_ids()
        event = create_disruption_event(
            supplier_id=supplier_id,
            disruption_type=dtype,
            delay_duration_hours=delay_duration_hours,
            description=description,
            valid_supplier_ids=valid_suppliers,
        )
        return self.simulate(
            event,
            simulation_horizon_hours=simulation_horizon_hours,
            recovery_lead_time_hours=recovery_lead_time_hours,
            current_hour=current_hour,
            production_duration_hours=production_duration_hours,
            at_risk_threshold_hours=at_risk_threshold_hours,
        )

    def simulate_benchmark(self) -> Dict[str, Any]:
        """Run the canonical benchmark scenario: SUP-01 with 8h delay.

        Expected Results (AC-01 through AC-10)
        --------------------------------------
        - event.delay_duration_hours == 8.0
        - event.supplier_id == "SUP-01"
        - Downstream parts, products, orders identified
        - Critical part PART-05: 10 units, 1.25/hr → stockout at hour 8
        - Exactly 2 breached orders: ORD-01, ORD-02
        - ΔT == 3.0h, status == "FEASIBLE"
        - Pipeline < 25 ms
        """
        disruption_hours = float(
            self._sim_config.get("disruption_duration_hours", 8.0)
        )
        valid_suppliers = self._get_valid_supplier_ids()
        event = create_disruption_event(
            supplier_id="SUP-01",
            disruption_type=DisruptionType.SUPPLIER_DELAY,
            delay_duration_hours=disruption_hours,
            description="Benchmark scenario — 8-hour supplier delay at SUP-01",
            valid_supplier_ids=valid_suppliers,
        )
        return self.simulate(event)

    def get_scenario(self) -> Dict[str, Any]:
        """Return the loaded scenario dataset."""
        return self._scenario

    def get_graph(self) -> nx.DiGraph:
        """Return the read-only graph reference."""
        return self._graph

    def get_simulation_config(self) -> Dict[str, Any]:
        """Return the simulation config block from the dataset."""
        return dict(self._sim_config)

    def refresh_from_committed_data(self, raw_payload: Dict[str, Any]) -> None:
        """Synchronize graph and scenario nodes/edges after a committed dataset import."""
        with _SIM_LOCK:
            self._graph = self._graph_service.get_graph()
            refreshed_scenario = dict(self._scenario)
            refreshed_scenario["nodes"] = raw_payload.get("nodes", refreshed_scenario.get("nodes", {}))
            refreshed_scenario["edges"] = raw_payload.get("edges", refreshed_scenario.get("edges", {}))
            if "simulation" in raw_payload:
                refreshed_scenario["simulation"] = raw_payload["simulation"]
            if "recovery_options" in raw_payload:
                refreshed_scenario["recovery_options"] = raw_payload["recovery_options"]
            if "inventory" in raw_payload:
                refreshed_scenario["inventory"] = raw_payload["inventory"]
            if "production_units" in raw_payload:
                refreshed_scenario["production_units"] = raw_payload["production_units"]
            self._scenario = refreshed_scenario
            self._sim_config = self._scenario.get("simulation", {})

    def reset_to_baseline(self) -> None:
        """Restore scenario and graph reference back to the active GraphService baseline."""
        with _SIM_LOCK:
            self._graph = self._graph_service.get_graph()
            self._scenario = self._graph_service.get_scenario_data()
            self._sim_config = self._scenario.get("simulation", {})


simulation_service = SimulationService()

__all__ = ["SimulationService", "simulation_service"]
