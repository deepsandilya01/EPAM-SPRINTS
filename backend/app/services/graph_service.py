from __future__ import annotations

import json
import logging
import os
import pathlib
import sys
import threading
import time
from typing import Any

import networkx as nx
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from backend.app.data.loader import load_scenario_dataset
from backend.app.database.connection import (
    DatabaseConfigError,
    DatabaseConnectionError,
    DatabaseEmptyError,
)
from backend.app.domain.graph.builder import build_graph
from backend.app.domain.graph.operations import graph_to_json, restore_graph, snapshot_graph
from backend.app.domain.graph.traversal import get_downstream
from backend.app.domain.validation import validate_raw_graph_data
from backend.app.services.graph_data_service import (
    GraphDataService,
    graph_data_service,
)

logger = logging.getLogger(__name__)

# Serverless and multi-client state tracking constants
STATE_COOKIE = "photon_history"
_STATE_LOCK = threading.RLock()


class GraphService:
    """Service managing in-memory graph state, undo stack, mutations, and traversals."""

    def __init__(
        self,
        data_path: str | pathlib.Path | None = None,
        *,
        use_database: bool = True,
        engine: Engine | None = None,
        data_service: GraphDataService | None = None,
        lazy_init: bool = False,
    ) -> None:
        self.data_path = data_path
        self.use_database = use_database and (data_path is None)
        self._engine = engine
        self._data_service = data_service or graph_data_service
        self.data_source: str = "uninitialized" if lazy_init else "json_file"
        self.last_db_error: str | None = None
        self.undo_stack: list[dict[str, Any]] = []
        self.history: list[str] = []
        self.version: int = 0
        self.graph: nx.DiGraph = nx.DiGraph()
        self.raw_data: dict[str, Any] = {}
        self.startup_report: Any = None
        self._initialized: bool = False

        if not lazy_init:
            self._initialize_state()

    @classmethod
    def from_fixture(
        cls, data_path: str | pathlib.Path | None = None
    ) -> GraphService:
        """Create a GraphService explicitly backed by a JSON test fixture."""
        return cls(data_path=data_path, use_database=False)

    def _initialize_state(self) -> None:
        """Load, validate, and build the initial baseline graph."""
        raw_data, data_source, last_db_error = self._load_baseline_data()
        report = validate_raw_graph_data(raw_data)
        if not report.valid:
            logger.warning(
                f"Baseline graph validation warning: {len(report.errors)} errors."
            )
        built_graph = build_graph(raw_data)
        self.raw_data.clear()
        self.raw_data.update(raw_data)
        self.data_source = data_source
        self.last_db_error = last_db_error
        self.startup_report = report
        self._replace_graph_in_place(built_graph)
        self.undo_stack.clear()
        self.history.clear()
        self._initialized = True
        if "backend.app.services.simulation_service" in sys.modules:
            self._sync_singleton_simulation()

    def initialize_from_startup(self) -> dict[str, Any]:
        """Single startup entrypoint invoked by FastAPI lifespan.

        Verifies PostgreSQL connectivity when ``use_database=True`` and loads
        the canonical graph once without redundant resets or silent JSON fallback.
        """
        with _STATE_LOCK:
            if not self.use_database:
                self._ensure_initialized()
                return self.get_source_status()

            from backend.app.core.config import get_database_url, get_settings
            from backend.app.database.connection import (
                normalize_database_url,
                verify_database_connection,
            )

            get_settings()
            if self._engine is None:
                normalize_database_url(get_database_url())

            verify_database_connection(engine=self._engine)

            if not self._initialized:
                self._initialize_state()
            elif self.data_source != "postgresql":
                self._initialize_state()

            return self.get_source_status()

    def _ensure_initialized(self) -> None:
        """Lazily initialize baseline graph state if constructed with ``lazy_init=True``."""
        if self._initialized:
            return
        with _STATE_LOCK:
            if not self._initialized:
                self._initialize_state()

    def configure_fixture_mode(
        self, data_path: str | pathlib.Path | None = None
    ) -> None:
        """Explicitly switch an existing service instance into JSON fixture mode for tests."""
        with _STATE_LOCK:
            self.data_path = data_path
            self.use_database = False
            self._initialize_state()
            self.version += 1

    def _load_baseline_data(
        self,
        *,
        engine: Engine | None = None,
    ) -> tuple[dict[str, Any], str, str | None]:
        """Load baseline scenario from PostgreSQL in production or explicit JSON fixture."""
        if self.use_database:
            try:
                raw = self._data_service.load_scenario(engine=engine or self._engine)
                return raw, "postgresql", None
            except (
                DatabaseConfigError,
                DatabaseConnectionError,
                DatabaseEmptyError,
            ) as exc:
                self.last_db_error = type(exc).__name__
                logger.error(
                    "PostgreSQL baseline graph load failed (%s): %s",
                    exc.code,
                    exc.message,
                )
                raise
            except SQLAlchemyError as exc:
                self.last_db_error = type(exc).__name__
                logger.error(
                    "Unexpected SQLAlchemy error during PostgreSQL graph load: %s",
                    type(exc).__name__,
                )
                raise DatabaseConnectionError(
                    "Unable to load baseline graph from PostgreSQL database.",
                    details={"reason": type(exc).__name__},
                ) from exc

        return load_scenario_dataset(self.data_path), "json_file", None

    def get_scenario_data(self) -> dict[str, Any]:
        """Return the active baseline scenario dictionary backing this graph."""
        return self.raw_data

    def get_readiness_snapshot(self) -> dict[str, Any]:
        """Inspect readiness state without triggering a full database graph reload."""
        with _STATE_LOCK:
            node_count = self.graph.number_of_nodes()
            edge_count = self.graph.number_of_edges()
            return {
                "initialized": bool(self._initialized),
                "use_database": bool(self.use_database),
                "data_source": self.data_source,
                "database_backed": self.data_source == "postgresql",
                "graph_ready": bool(self._initialized and node_count > 0),
                "node_count": node_count,
                "edge_count": edge_count,
                "last_db_error": self.last_db_error,
            }

    def get_source_status(self) -> dict[str, Any]:
        """Return explicit storage mode and graph readiness metadata."""
        self._ensure_initialized()
        return {
            "data_source": self.data_source,
            "database_backed": self.data_source == "postgresql",
            "node_count": self.graph.number_of_nodes(),
            "edge_count": self.graph.number_of_edges(),
        }

    def refresh_from_database(self, engine: Engine | None = None) -> dict[str, Any]:
        """Reload the NetworkX graph strictly from committed PostgreSQL state."""
        with _STATE_LOCK:
            try:
                fresh_raw = self._data_service.load_scenario(engine=engine or self._engine)
                fresh_report = validate_raw_graph_data(fresh_raw)
                fresh_graph = build_graph(fresh_raw)
            except (
                DatabaseConfigError,
                DatabaseConnectionError,
                DatabaseEmptyError,
            ) as exc:
                self.last_db_error = type(exc).__name__
                logger.warning("PostgreSQL graph refresh failed cleanly: %s", type(exc).__name__)
                raise
            except SQLAlchemyError as exc:
                self.last_db_error = type(exc).__name__
                logger.warning("PostgreSQL graph refresh failed cleanly: %s", type(exc).__name__)
                raise DatabaseConnectionError(
                    "Database error occurred while refreshing the graph.",
                    details={"reason": type(exc).__name__},
                ) from exc
            except Exception as exc:
                self.last_db_error = type(exc).__name__
                logger.warning("PostgreSQL graph refresh failed cleanly: %s", type(exc).__name__)
                raise

            self.raw_data.clear()
            self.raw_data.update(fresh_raw)
            self.startup_report = fresh_report
            self.data_source = "postgresql"
            self.last_db_error = None
            self._replace_graph_in_place(fresh_graph)
            self.undo_stack.clear()
            self.history.clear()
            self.version += 1
            self._initialized = True
            self._sync_singleton_simulation()

            return {
                "status": "refreshed",
                "data_source": self.data_source,
                "node_count": self.graph.number_of_nodes(),
                "edge_count": self.graph.number_of_edges(),
                "graph": graph_to_json(self.graph),
            }

    def _sync_singleton_simulation(self) -> None:
        """Keep global SimulationService synchronized after singleton graph reset/DB refresh."""
        if self is globals().get("service_instance"):
            from backend.app.services.simulation_service import simulation_service

            simulation_service.reset_to_baseline()

    def _replace_graph_in_place(self, fresh: nx.DiGraph) -> None:
        """Replace graph contents in-place so shared ``GRAPH`` references stay valid."""
        self.graph.clear()
        self.graph.graph.update(fresh.graph)
        self.graph.add_nodes_from(fresh.nodes(data=True))
        self.graph.add_edges_from(fresh.edges(data=True))

    def get_graph(self) -> nx.DiGraph:
        """Return the active NetworkX graph instance."""
        return self.graph

    def get_domain_graph(self) -> Any | None:
        """Return the SupplyChainGraph domain model aggregate if available."""
        self._ensure_initialized()
        return self.graph.graph.get("domain_model")

    def get_graph_json(self) -> dict[str, Any]:
        """Return graph nodes and edges serializable to JSON."""
        self._ensure_initialized()
        return graph_to_json(self.graph)

    def get_downstream_reachability(self, node_id: str) -> dict[str, Any] | None:
        """Compute downstream reachable node IDs from starting node."""
        self._ensure_initialized()
        if node_id not in self.graph:
            return None

        reachable = get_downstream(self.graph, node_id)
        downstream_list = sorted(list(reachable))
        return {
            "root": node_id,
            "node_id": node_id,
            "downstream": downstream_list,
            "count": len(downstream_list),
        }

    def get_downstream_impact(self, node_id: str) -> dict[str, Any] | None:
        """Compute comprehensive blast-radius and cascading deletion impact preview."""
        self._ensure_initialized()
        if node_id not in self.graph:
            return None

        node_attrs = dict(self.graph.nodes[node_id])
        direct_outgoing = [
            {"source": u, "target": v, **d}
            for u, v, d in self.graph.out_edges(node_id, data=True)
        ]
        direct_incoming = [
            {"source": u, "target": v, **d}
            for u, v, d in self.graph.in_edges(node_id, data=True)
        ]

        downstream_nodes = get_downstream(self.graph, node_id)
        downstream_details = []
        for nid in sorted(downstream_nodes):
            attrs = dict(self.graph.nodes[nid])
            downstream_details.append(
                {
                    "id": nid,
                    "kind": attrs.get("kind", ""),
                    "label": attrs.get("label", nid),
                    **attrs,
                }
            )

        all_impacted_nodes = downstream_nodes | {node_id}
        edges_to_remove = []
        for u, v, attrs in self.graph.edges(data=True):
            if u in all_impacted_nodes or v in all_impacted_nodes:
                edges_to_remove.append(
                    {
                        "source": u,
                        "target": v,
                        "relation": attrs.get("relation", ""),
                    }
                )

        return {
            "node": {"id": node_id, **node_attrs},
            "target_node": {
                "id": node_id,
                "kind": node_attrs.get("kind", ""),
                "label": node_attrs.get("label", node_id),
                **node_attrs,
            },
            "outgoing_edges": direct_outgoing,
            "incoming_edges": direct_incoming,
            "direct_outgoing_edges": direct_outgoing,
            "direct_incoming_edges": direct_incoming,
            "downstream_nodes": sorted(list(downstream_nodes)),
            "downstream_node_ids": sorted(list(downstream_nodes)),
            "affected_nodes_details": downstream_details,
            "downstream_nodes_detailed": downstream_details,
            "total_nodes_affected": len(all_impacted_nodes),
            "total_edges_affected": len(edges_to_remove),
            "edges_to_remove": edges_to_remove,
            "time_complexity": "O(V + E)",
            "time_complexity_explanation": (
                f"Traversal & cascade removal visits {len(all_impacted_nodes)} vertices "
                f"and inspects {len(edges_to_remove)} edges in O(V + E) time."
            ),
        }

    def apply_delete(self, node_id: str) -> dict[str, Any]:
        """Delete node_id plus downstream cascade, push an undo snapshot, and return metrics."""
        self._ensure_initialized()
        t0 = time.perf_counter()
        snap = snapshot_graph(self.graph)

        to_remove = get_downstream(self.graph, node_id) | {node_id}
        removed_nodes_info = []
        for nid in sorted(to_remove):
            attrs = dict(self.graph.nodes[nid])
            removed_nodes_info.append(
                {
                    "id": nid,
                    "kind": attrs.get("kind", ""),
                    "label": attrs.get("label", nid),
                }
            )

        edges_removed_list = []
        for u, v, attrs in list(self.graph.edges(data=True)):
            if u in to_remove or v in to_remove:
                edges_removed_list.append(
                    {
                        "source": u,
                        "target": v,
                        "relation": attrs.get("relation", ""),
                    }
                )

        target_attrs = dict(self.graph.nodes[node_id])
        target_label = target_attrs.get("label", node_id)
        target_kind = target_attrs.get("kind", "")

        self.graph.remove_nodes_from(list(to_remove))
        elapsed_ms = (time.perf_counter() - t0) * 1000

        snap["deleted_node_id"] = node_id
        snap["deleted_label"] = target_label
        snap["deleted_kind"] = target_kind
        snap["deleted_ids"] = list(to_remove)
        snap["deleted_details"] = removed_nodes_info
        snap["edges_removed"] = len(edges_removed_list)
        snap["edges_removed_list"] = edges_removed_list
        snap["delete_elapsed_ms"] = round(elapsed_ms, 3)
        snap["time_complexity"] = "O(V + E)"
        snap["time_complexity_details"] = "O(V + E) NetworkX Graph Traversal"

        self.undo_stack.append(snap)
        self.history.append(node_id)

        return {
            "deleted_node_id": node_id,
            "deleted_label": target_label,
            "deleted_kind": target_kind,
            "deleted": list(to_remove),
            "deleted_details": removed_nodes_info,
            "edges_removed": len(edges_removed_list),
            "edges_removed_list": edges_removed_list,
            "elapsed_ms": round(elapsed_ms, 3),
            "time_complexity": "O(V + E)",
            "time_complexity_details": snap["time_complexity_details"],
            "graph": graph_to_json(self.graph),
        }

    def undo(self) -> dict[str, Any] | None:
        """Undo the last deletion by restoring the previous snapshot."""
        self._ensure_initialized()
        if not self.undo_stack:
            return None

        snap = self.undo_stack.pop()
        if self.history:
            self.history.pop()

        t0 = time.perf_counter()
        restore_graph(self.graph, snap)
        elapsed_ms = (time.perf_counter() - t0) * 1000

        return {
            "graph": graph_to_json(self.graph),
            "restored_node_id": snap.get("deleted_node_id"),
            "restored_label": snap.get("deleted_label"),
            "restored_kind": snap.get("deleted_kind"),
            "deleted_details": snap.get("deleted_details", []),
            "edges_removed": snap.get("edges_removed", 0),
            "delete_elapsed_ms": snap.get("delete_elapsed_ms", 0.0),
            "time_complexity": snap.get("time_complexity", "O(V + E)"),
            "time_complexity_details": snap.get(
                "time_complexity_details", "O(V + E) NetworkX Graph Traversal"
            ),
            "undo_elapsed_ms": round(elapsed_ms, 3),
        }

    def reset(self) -> dict[str, Any]:
        """Reset graph strictly to PostgreSQL state when ``use_database=True``, else explicit fixture."""
        with _STATE_LOCK:
            if self.use_database:
                return self.refresh_from_database()
            self._ensure_initialized()
            self.rebuild_from_history([])
            self._sync_singleton_simulation()
            return {
                "graph": graph_to_json(self.graph),
                "node_count": self.graph.number_of_nodes(),
                "data_source": self.data_source,
            }

    def refresh_from_committed_data(
        self,
        committed_data: dict[str, Any],
        *,
        data_source: str = "in_memory_import",
    ) -> dict[str, Any]:
        """
        Atomically refresh the active NetworkX graph from committed import/DB data.

        Builds and validates the candidate DiGraph before swapping ``self.graph`` so
        failed or invalid payloads never mutate or corrupt the live graph (IMP-11).
        """
        if not isinstance(committed_data, dict):
            raise ValueError("Committed graph refresh payload must be a dictionary.")

        from backend.app.domain.graph.db_loader import load_graph_from_committed_records
        from backend.app.domain.validation import (
            AcyclicityPolicy,
            ValidationPolicy,
            validate_networkx_graph,
        )

        candidate = load_graph_from_committed_records(committed_data)
        report = validate_networkx_graph(
            candidate,
            policy=ValidationPolicy(
                check_baseline_counts=False,
                acyclicity_policy=AcyclicityPolicy.REQUIRE_DAG,
            ),
        )
        if not report.valid:
            error_summary = "; ".join(err.message for err in report.errors) or "Candidate graph failed validation."
            raise ValueError(f"Refusing graph refresh from invalid data: {error_summary}")

        with _STATE_LOCK:
            self.data_source = data_source
            self.graph.clear()
            self.graph.add_nodes_from(candidate.nodes(data=True))
            self.graph.add_edges_from(candidate.edges(data=True))
            if "domain_model" in candidate.graph:
                self.graph.graph["domain_model"] = candidate.graph["domain_model"]
            self.undo_stack.clear()
            self.history.clear()
            self.version += 1
            self._initialized = True

        return {
            "refreshed": True,
            "node_count": self.graph.number_of_nodes(),
            "edge_count": self.graph.number_of_edges(),
        }

    def rebuild_from_history(self, history: list[str]) -> None:
        """Replay deletion history onto a fresh baseline graph."""
        self._ensure_initialized()
        fresh = build_graph(self.raw_data)
        self._replace_graph_in_place(fresh)
        self.undo_stack.clear()
        self.history.clear()
        self.version += 1

        for node_id in history:
            if node_id in self.graph:
                self.apply_delete(node_id)

    def sync_state_from_cookie(self, cookie_val: str | None = None) -> None:
        """Synchronize in-memory graph state from HTTP cookie."""
        if not cookie_val:
            return
        try:
            wanted = json.loads(cookie_val)
            if not isinstance(wanted, list):
                return
            with _STATE_LOCK:
                if wanted != self.history:
                    self.rebuild_from_history(wanted)
        except Exception:
            pass

    def persist_state_cookie(self, response: Any) -> Any:
        """Persist current deletion history into cookie for serverless/session safety."""
        secure_cookie = os.getenv("COOKIE_SECURE", "").strip().lower() in {"1", "true", "yes"}
        with _STATE_LOCK:
            if self.history:
                response.set_cookie(
                    STATE_COOKIE,
                    json.dumps(self.history, separators=(",", ":")),
                    path="/",
                    httponly=True,
                    secure=secure_cookie,
                    samesite="lax",
                    max_age=86400,
                )
            else:
                response.delete_cookie(STATE_COOKIE, path="/")
        return response


service_instance = GraphService(lazy_init=True)
GRAPH = service_instance.graph
UNDO_STACK = service_instance.undo_stack
HISTORY = service_instance.history
RAW = service_instance.raw_data

_apply_delete = service_instance.apply_delete
_rebuild_from_history = service_instance.rebuild_from_history
_sync_state_from_cookie = service_instance.sync_state_from_cookie
_persist_state_cookie = service_instance.persist_state_cookie
