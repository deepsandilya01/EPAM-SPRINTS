"""
Project: RE:Flow
Sprint: 2
File: backend/app/services/simulation_service.py

Primary Owner: Ansh
Role: Engine Pipeline Architect & Technical Integration Lead

Purpose:
Service layer wrapping the simulation engine for use by API routes
and test harnesses. Manages graph reuse, dataset caching, and provides
a clean interface for Preetam's /api/disruptions endpoint.

Responsibilities:
- Expose SimulationService class with simulate() method.
- Cache one read-only graph instance for repeated simulations (no rebuild).
- Provide factory helpers for the benchmark scenario (SUP-01, 8h delay).
- Validate input parameters before delegating to the engine.

Dependencies:
- Ansh: simulation engine (backend/app/simulation/engine.py)
- Divyanshu: create_disruption_event (backend/app/simulation/events.py)
- GraphService: Sprint 1 graph (backend/app/services/graph_service.py)
- Kanak: scenario_dataset.json (backend/app/data/datasets/)

Deliverables:
- SimulationService class with simulate(), simulate_benchmark(), get_scenario().
- Thread-safe graph access.

Output Goes To:
- Preetam: SimulationService → disruptions route (backend/app/api/routes/disruptions.py)
- Soumya: functions to test (backend/tests/)
- Shanu: function to benchmark (backend/benchmarks/)
"""

from __future__ import annotations

import copy
import logging
import threading
from datetime import datetime, timezone
from typing import Any, Dict
from uuid import uuid4

import networkx as nx

from backend.app.models.disruption import DisruptionEvent, DisruptionType
from backend.app.services.graph_service import GraphService, service_instance
from backend.app.simulation.engine import run_disruption_simulation
from backend.app.simulation.events import create_disruption_event

logger = logging.getLogger(__name__)

_SIM_LOCK = threading.RLock()


class SimulationService:
    """High-level service orchestrating disruption simulations.

    Reuses the Sprint 1 graph from GraphService (read-only) and loads
    the scenario dataset once at construction time.

    Attributes
    ----------
    _graph : nx.DiGraph
        Read-only reference to the canonical Sprint 1 graph.
    _scenario : dict
        Full scenario dataset containing node metadata and simulation config.
    """

    def __init__(
        self,
        graph: nx.DiGraph | None = None,
        scenario: Dict[str, Any] | None = None,
        graph_service: GraphService | None = None,
    ) -> None:
        self._graph_service = graph_service or service_instance
        self._custom_graph = graph
        self._custom_scenario = scenario
        self._uses_shared_graph = graph is None
        self._uses_default_scenario = scenario is None
        self._synced_graph_version = getattr(self._graph_service, "version", 0)

    @property
    def _graph(self) -> nx.DiGraph:
        if self._custom_graph is not None:
            return self._custom_graph
        return self._graph_service.get_graph()

    @property
    def _scenario(self) -> Dict[str, Any]:
        if self._custom_scenario is not None:
            return self._custom_scenario
        return self._graph_service.get_scenario_data()

    @property
    def _sim_config(self) -> Dict[str, Any]:
        return self._scenario.get("simulation", {})

    def refresh_from_committed_data(self, committed_data: Dict[str, Any]) -> None:
        """Synchronize scenario data after committed DB/import graph updates."""
        if not isinstance(committed_data, dict):
            return
        with _SIM_LOCK:
            base = self._scenario if isinstance(self._scenario, dict) else {}
            updated: Dict[str, Any] = {
                "nodes": copy.deepcopy(committed_data.get("nodes", {})),
                "edges": copy.deepcopy(committed_data.get("edges", {})),
                "simulation": copy.deepcopy(
                    committed_data.get("simulation") or base.get("simulation", {})
                ),
                "recovery_options": copy.deepcopy(
                    committed_data.get("recovery_options")
                    or base.get("recovery_options", {})
                ),
            }
            if "metadata" in base:
                updated["metadata"] = base["metadata"]

            if self._custom_scenario is not None:
                self._custom_scenario = updated
            else:
                self._graph_service.raw_data = updated
            self._synced_graph_version = getattr(self._graph_service, "version", 0)

    def reset_to_baseline(self) -> None:
        """Restore baseline scenario state from PostgreSQL-backed GraphService."""
        with _SIM_LOCK:
            if self._uses_default_scenario:
                self._custom_scenario = None
                if hasattr(self._graph_service, "reset"):
                    self._graph_service.reset()
            self._synced_graph_version = getattr(self._graph_service, "version", 0)

    def _build_scenario_from_live_graph(self) -> Dict[str, Any]:
        """Project current live NetworkX graph nodes/edges back into scenario dict structure."""
        suppliers: list[Dict[str, Any]] = []
        parts: list[Dict[str, Any]] = []
        products: list[Dict[str, Any]] = []
        orders: list[Dict[str, Any]] = []

        for node_id, attrs in self._graph.nodes(data=True):
            rec = {"id": node_id, **dict(attrs)}
            kind = str(rec.get("kind") or rec.get("tier") or "").strip().lower()
            if kind == "supplier" or str(node_id).startswith("SUP-"):
                rec.setdefault("supplier_id", node_id)
                suppliers.append(rec)
            elif kind in ("part", "material") or str(node_id).startswith("PART-"):
                rec.setdefault("part_id", node_id)
                parts.append(rec)
            elif kind == "product" or str(node_id).startswith("PROD-"):
                rec.setdefault("product_id", node_id)
                products.append(rec)
            elif kind == "order" or str(node_id).startswith("ORD-"):
                rec.setdefault("order_id", node_id)
                orders.append(rec)

        supplies: list[Dict[str, Any]] = []
        used_in: list[Dict[str, Any]] = []
        fulfills: list[Dict[str, Any]] = []
        for u, v, attrs in self._graph.edges(data=True):
            edge_rec = {"source": u, "target": v, **dict(attrs)}
            rel = str(edge_rec.get("relation") or "").strip().upper()
            if rel == "SUPPLIES":
                supplies.append(edge_rec)
            elif rel == "USED_IN":
                used_in.append(edge_rec)
            elif rel == "FULFILLS":
                fulfills.append(edge_rec)

        return {
            "nodes": {
                "suppliers": suppliers,
                "parts": parts,
                "products": products,
                "orders": orders,
            },
            "edges": {
                "supplies": supplies,
                "used_in": used_in,
                "fulfills": fulfills,
            },
        }

    def _sync_with_live_graph_if_needed(self, supplier_id: str | None = None) -> None:
        """Keep scenario metadata coherent with committed graph updates."""
        if not (self._uses_shared_graph and self._uses_default_scenario):
            return

        current_ver = getattr(self._graph_service, "version", 0)
        needs_sync = current_ver != self._synced_graph_version

        if not needs_sync and supplier_id and supplier_id in self._graph:
            live_lead = self._graph.nodes[supplier_id].get("recovery_lead_time_hours")
            if live_lead is not None:
                for sup in self._scenario.get("nodes", {}).get("suppliers", []):
                    if (sup.get("id") or sup.get("supplier_id")) == supplier_id:
                        if sup.get("recovery_lead_time_hours") != float(live_lead):
                            needs_sync = True
                        break
                else:
                    needs_sync = True

        if needs_sync:
            projected = self._build_scenario_from_live_graph()
            self.refresh_from_committed_data(projected)
            self._synced_graph_version = current_ver

    # ── Core simulation method ───────────────────────────────────────

    def simulate(
        self,
        event: DisruptionEvent,
        *,
        simulation_horizon_hours: int | None = None,
    ) -> Dict[str, Any]:
        """Run the full disruption pipeline for the given event.

        Parameters
        ----------
        event : DisruptionEvent
            Disruption event (from Divyanshu's events.py / create_disruption_event).
        simulation_horizon_hours : int, optional
            Override simulation window (default: from dataset or 72).

        Returns
        -------
        dict
            Complete simulation result with event, impact, depletion,
            stockout, intervention, timing, and pipeline_elapsed_ms.

        Raises
        ------
        ValueError
            If the supplier_id in the event is not present in the graph.
        """
        with _SIM_LOCK:
            self._sync_with_live_graph_if_needed(event.supplier_id)
            if event.supplier_id not in self._graph:
                raise ValueError(
                    f"Supplier '{event.supplier_id}' not found in graph. "
                    f"Available suppliers: {[n for n, d in self._graph.nodes(data=True) if d.get('kind') == 'supplier']}"
                )
            return run_disruption_simulation(
                event=event,
                graph=self._graph,
                scenario=self._scenario,
                simulation_horizon_hours=simulation_horizon_hours,
            )

    # ── Convenience factories ────────────────────────────────────────

    def simulate_from_params(
        self,
        supplier_id: str,
        delay_duration_hours: float = 8.0,
        disruption_type: str = "SUPPLIER_DELAY",
        description: str = "",
        *,
        simulation_horizon_hours: int | None = None,
    ) -> Dict[str, Any]:
        """Create a DisruptionEvent from raw parameters and simulate.

        This is the method Preetam's /api/disruptions route should call
        when receiving a POST payload.
        """
        with _SIM_LOCK:
            self._sync_with_live_graph_if_needed(supplier_id)
            dtype = DisruptionType(disruption_type)
            try:
                event = create_disruption_event(
                    supplier_id=supplier_id,
                    disruption_type=dtype,
                    delay_duration_hours=delay_duration_hours,
                    description=description,
                )
            except ValueError:
                node_attrs = self._graph.nodes.get(supplier_id, {})
                is_live_supplier = (
                    supplier_id in self._graph
                    and str(node_attrs.get("kind") or "").lower() == "supplier"
                )
                if not is_live_supplier:
                    raise
                event = DisruptionEvent(
                    event_id=str(uuid4()),
                    supplier_id=supplier_id,
                    disruption_type=dtype,
                    delay_duration_hours=delay_duration_hours,
                    created_at=datetime.now(timezone.utc),
                    description=description,
                )
            return self.simulate(
                event, simulation_horizon_hours=simulation_horizon_hours,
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
        event = create_disruption_event(
            supplier_id="SUP-01",
            disruption_type=DisruptionType.SUPPLIER_DELAY,
            delay_duration_hours=disruption_hours,
            description="Benchmark scenario — 8-hour supplier delay at SUP-01",
        )
        return self.simulate(event)

    # ── Accessors ────────────────────────────────────────────────────

    def get_scenario(self) -> Dict[str, Any]:
        """Return the loaded scenario dataset."""
        with _SIM_LOCK:
            self._sync_with_live_graph_if_needed()
            return self._scenario

    def get_graph(self) -> nx.DiGraph:
        """Return the read-only graph reference."""
        return self._graph

    def get_simulation_config(self) -> Dict[str, Any]:
        """Return the simulation config block from the dataset."""
        return dict(self._sim_config)


# ---------------------------------------------------------------------------
# Module-level singleton (mirrors GraphService pattern)
# ---------------------------------------------------------------------------
simulation_service = SimulationService()

__all__ = ["SimulationService", "simulation_service"]
