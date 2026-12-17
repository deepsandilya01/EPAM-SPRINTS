from __future__ import annotations

import json
import logging
import pathlib
from typing import Any

from backend.app.models.recovery import RecoveryOrder, SupplierOption

logger = logging.getLogger(__name__)

BASE_DIR = pathlib.Path(__file__).resolve().parent
BACKEND_DIR = BASE_DIR.parent.parent

CANONICAL_DATASET_PATH = BASE_DIR / "datasets" / "scenario_dataset.json"
FIXTURES_DIR = BACKEND_DIR / "tests" / "fixtures"
SAMPLE_FIXTURE_PATH = FIXTURES_DIR / "sample_scenario.json"


def get_data_file_path(
    custom_path: str | pathlib.Path | None = None,
    *,
    allow_fixture_fallback: bool = False,
) -> pathlib.Path:
    """
    Resolve explicit JSON scenario dataset location without silent production fallback.

    When ``custom_path`` is supplied, it is returned directly so missing paths fail
    explicitly rather than switching silently to another dataset. Falling back to
    ``sample_scenario.json`` is disabled by default and requires
    ``allow_fixture_fallback=True``.
    """
    if custom_path is not None:
        return pathlib.Path(custom_path)

    if CANONICAL_DATASET_PATH.exists():
        return CANONICAL_DATASET_PATH

    if allow_fixture_fallback and SAMPLE_FIXTURE_PATH.exists():
        return SAMPLE_FIXTURE_PATH

    return CANONICAL_DATASET_PATH


def load_scenario_dataset(
    data_path: str | pathlib.Path | None = None,
    *,
    allow_fixture_fallback: bool = False,
) -> dict[str, Any]:
    """Explicitly load and parse a JSON scenario dataset from disk (for fixtures, seeds, or tools)."""
    file_path = get_data_file_path(
        data_path,
        allow_fixture_fallback=allow_fixture_fallback,
    )
    if not file_path.exists():
        raise FileNotFoundError(f"Scenario dataset not found at {file_path}")

    try:
        with open(file_path, encoding="utf-8") as f:
            data = json.load(f)
        if "simulation" not in data:
                raise ValueError(
                    "Simulation pipeline initialization failed: Missing required 'simulation' "
                    "configuration block from dataset schema! Re-run oracle data integration."
                )

        data.setdefault("recovery_options", {})

        return data

    except json.JSONDecodeError as e:
        logger.error(f"Failed to decode JSON from {file_path}: {e}")
        raise

def get_recovery_supplier_options(
    part_id: str,
    dataset: dict[str, Any] | None = None,
) -> list[SupplierOption]:
    """Return validated SupplierOption objects for a part with safe fallback defaults."""
    data = dataset if dataset is not None else load_scenario_dataset()
    recovery_map = data.get("recovery_options") or {}
    raw_options = recovery_map.get(part_id, [])

    supplier_options: list[SupplierOption] = []
    for item in raw_options:
        express_available = bool(item.get("express_available", False))
        supplier_options.append(
            SupplierOption(
                supplier_id=item["supplier_id"],
                available_quantity=int(item.get("available_quantity", 0)),
                capacity_units=int(item.get("capacity_units", 0)),
                lead_time_hours=float(item.get("lead_time_hours", 0.0)),
                unit_cost=float(item.get("unit_cost", 0.0)),
                express_available=express_available,
                express_lead_time_hours=(
                    float(item["express_lead_time_hours"])
                    if express_available
                    and item.get("express_lead_time_hours") is not None
                    else None
                ),
                      express_unit_cost=(
                    float(item["express_unit_cost"])
                    if express_available
                    and item.get("express_unit_cost") is not None
                    else None
                ),
            )
        )
    return supplier_options

def get_recovery_orders(
    part_id: str,
    affected_order_ids: list[str] | None = None,
    dataset: dict[str, Any] | None = None,
) -> list[RecoveryOrder]:
    """Build RecoveryOrder objects for affected orders using BOM part multipliers and safe defaults."""
    data = dataset if dataset is not None else load_scenario_dataset()
    nodes = data.get("nodes", {})
    edges = data.get("edges", {})

    # Map product_id -> required part quantity from USED_IN edges
    part_per_product: dict[str, int] = {
        edge["target"]: int(edge.get("quantity_per_unit", 1))
        for edge in edges.get("used_in", [])
        if edge.get("source") == part_id
    }
    product_by_order: dict[str, str] = {
        str(edge.get("to_order") or edge.get("target")): str(
            edge.get("from_product") or edge.get("source")
        )
        for edge in edges.get("fulfills", [])
        if edge.get("to_order") or edge.get("target")
    }

    target_ids = set(affected_order_ids) if affected_order_ids is not None else None
    recovery_orders: list[RecoveryOrder] = []

    for order in nodes.get("orders", []):
        order_id = order.get("order_id") or order.get("id")
        if target_ids is not None and order_id not in target_ids:
            continue

        product_id = order.get("product_id") or product_by_order.get(str(order_id))
        if part_per_product and product_id not in part_per_product:
            continue

        bom_multiplier = max(1, part_per_product.get(str(product_id), 1))
        raw_qty = int(order.get("quantity", 0))
        scaled_qty = raw_qty * bom_multiplier
        if scaled_qty <= 0:
            continue

        recovery_orders.append(
            RecoveryOrder(
                order_id=order_id,
                required_quantity=scaled_qty,
                deadline_hours=float(order.get("delivery_deadline_hours", 0.0)),
                priority=int(order.get("priority", 3)),
            )
        )

    return recovery_orders

# Aliases for compatibility with original PHOTON source code
def load_fixture_dataset(
    fixture_name: str | None = None,
    *,
    data_path: str | pathlib.Path | None = None,
) -> dict[str, Any]:
    """Explicitly load a JSON test fixture or canonical reference dataset by name or path."""
    if data_path is not None:
        return load_scenario_dataset(data_path=data_path)
    if fixture_name:
        if fixture_name == "scenario_dataset.json":
            return load_scenario_dataset(CANONICAL_DATASET_PATH)
        return load_scenario_dataset(FIXTURES_DIR / fixture_name)
    return load_scenario_dataset(CANONICAL_DATASET_PATH)


_load_raw_data = load_scenario_dataset
get_dataset_path = get_data_file_path
DATA_FILE = CANONICAL_DATASET_PATH
