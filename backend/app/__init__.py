from __future__ import annotations

from backend.app.data.loader import _load_raw_data, load_scenario_dataset
from backend.app.domain.graph.builder import _build_graph, build_graph
from backend.app.domain.graph.operations import _graph_to_json, _restore, _snapshot
from backend.app.domain.graph.traversal import _downstream, get_downstream
from backend.app.services.graph_service import (
    HISTORY,
    RAW,
    UNDO_STACK,
    _apply_delete,
    _rebuild_from_history,
    service_instance,
)

# On module reload in explicit fixture mode only, reset fixture state cleanly without
# triggering duplicate PostgreSQL initialization (production startup is owned by FastAPI lifespan).
if not getattr(service_instance, "use_database", True) and getattr(
    service_instance, "_initialized", False
):
    service_instance.reset()
GRAPH = service_instance.graph

__all__ = [
    "app",
    "create_app",
    "GRAPH",
    "UNDO_STACK",
    "HISTORY",
    "RAW",
    "service_instance",
    "_load_raw_data",
    "load_scenario_dataset",
    "_build_graph",
    "build_graph",
    "_downstream",
    "get_downstream",
    "_snapshot",
    "_restore",
    "_graph_to_json",
    "_apply_delete",
    "_rebuild_from_history",
]


def __getattr__(name: str):
    """Lazy-load app and create_app to avoid circular import warnings when running main.py."""
    if name in ("app", "create_app"):
        from backend.app.main import app, create_app

        return app if name == "app" else create_app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
