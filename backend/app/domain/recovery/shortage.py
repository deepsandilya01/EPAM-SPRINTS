"""Deterministic BOM-scaled demand, inventory availability, and net shortage calculations.

Separates pure arithmetic and validation rules from SQLAlchemy / JSON IO so
PostgreSQL-backed and scenario-backed paths execute identical supply-chain logic.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from backend.app.models.recovery import RecoveryOrder


class ShortageCalculationError(ValueError):
    """Raised when BOM, order, or inventory inputs contain invalid or missing values."""


def _validate_non_negative_number(value: Any, *, field_name: str, context: str) -> float:
    """Parse ``value`` as a finite float >= 0 without coercing booleans or None."""
    if isinstance(value, bool) or value is None:
        raise ShortageCalculationError(
            f"Invalid {field_name} in {context}: expected non-negative number, got {value!r}."
        )
    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise ShortageCalculationError(
            f"Invalid {field_name} in {context}: expected numeric value, got {value!r}."
        ) from exc
    if not math.isfinite(numeric) or numeric < 0.0:
        raise ShortageCalculationError(
            f"Invalid {field_name} in {context}: must be finite and >= 0, got {numeric!r}."
        )
    return numeric


def _validate_positive_number(value: Any, *, field_name: str, context: str) -> float:
    """Parse ``value`` as a finite float > 0."""
    numeric = _validate_non_negative_number(value, field_name=field_name, context=context)
    if numeric <= 0.0:
        raise ShortageCalculationError(
            f"Invalid {field_name} in {context}: must be > 0, got {numeric!r}."
        )
    return numeric


def _clean_number(value: float) -> float:
    """Round tiny floating-point noise while preserving exact decimals."""
    return round(float(value), 6)


@dataclass(frozen=True)
class InventoryAvailability:
    """Resolved usable inventory balance and provenance for a single material."""

    material_id: str
    physical_qty: float
    reserved_qty: float
    damaged_qty: float
    available_qty: float | None
    usable_available_qty: float
    inventory_source: str
    status: str
    warehouse_codes: tuple[str, ...] = ()
    warehouse_breakdown: tuple[dict[str, Any], ...] = ()
    assumptions: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "material_id": self.material_id,
            "physical_qty": self.physical_qty,
            "reserved_qty": self.reserved_qty,
            "damaged_qty": self.damaged_qty,
            "available_qty": self.available_qty,
            "usable_available_qty": self.usable_available_qty,
            "inventory_source": self.inventory_source,
            "status": self.status,
            "warehouse_codes": list(self.warehouse_codes),
            "warehouse_breakdown": list(self.warehouse_breakdown),
            "assumptions": list(self.assumptions),
        }


@dataclass(frozen=True)
class MaterialShortageResult:
    """Deterministic component shortage calculation keeping demand and stock fields distinct."""

    material_id: str
    gross_demand: float
    physical_inventory: float
    reserved_inventory: float
    damaged_inventory: float
    available_inventory: float | None
    net_shortage: float | None
    inventory_source: str
    status: str
    assumptions: tuple[str, ...] = ()
    order_breakdown: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "material_id": self.material_id,
            "gross_demand": self.gross_demand,
            "physical_inventory": self.physical_inventory,
            "reserved_inventory": self.reserved_inventory,
            "damaged_inventory": self.damaged_inventory,
            "available_inventory": self.available_inventory,
            "net_shortage": self.net_shortage,
            "inventory_source": self.inventory_source,
            "status": self.status,
            "assumptions": list(self.assumptions),
            "order_breakdown": list(self.order_breakdown),
        }


@dataclass(frozen=True)
class BOMDemandSummary:
    """Aggregated BOM-scaled demand by material and per-order component contributions."""

    gross_by_material: dict[str, float] = field(default_factory=dict)
    contributions_by_material: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    order_material_gross: dict[tuple[str, str], float] = field(default_factory=dict)


def resolve_material_inventory_availability(
    material_code: str,
    *,
    warehouse_records: Sequence[Mapping[str, Any]] | None = None,
    material_stock: Mapping[str, Any] | None = None,
    scenario_part: Mapping[str, Any] | None = None,
    allow_material_fallback: bool = True,
) -> InventoryAvailability:
    """Compute usable inventory from warehouse balances with explicit fallback precedence.

    Precedence:
    1. Active PostgreSQL ``inventory`` records (deduplicated per warehouse/record ID).
       Each warehouse balance is clamped via ``max(0.0, physical - reserved - damaged)``
       before summing so over-reserved stock in one warehouse cannot subtract valid
       unreserved stock held in another warehouse.
    2. PostgreSQL ``materials`` baseline stock (`initial_stock_units` then `stock_on_hand`)
       ONLY when active warehouse records are absent and ``allow_material_fallback=True``.
    3. Scenario fixture part stock (`initial_stock_units` then `stock_on_hand`) when DB
       data is unavailable.
    4. Explicit ``MISSING_INVENTORY`` (`available_qty=None`) when no source exists.

    Uses explicit ``None`` checks so valid ``0.0`` balances are never overwritten.
    """
    code = str(material_code or "").strip()
    if not code:
        raise ShortageCalculationError("material_code is required for inventory resolution.")

    # Tier 1: Explicit warehouse inventory records
    if warehouse_records:
        total_physical = 0.0
        total_reserved = 0.0
        total_damaged = 0.0
        total_available = 0.0
        seen_keys: set[str] = set()
        warehouse_codes: list[str] = []
        breakdown: list[dict[str, Any]] = []

        for idx, rec in enumerate(warehouse_records):
            if rec.get("warehouse_is_active") is False or rec.get("is_active") is False:
                continue

            rec_mat = rec.get("material_code") or rec.get("material_id") or code
            if str(rec_mat).strip() != code:
                raise ShortageCalculationError(
                    f"Inventory record material '{rec_mat}' does not match expected '{code}'."
                )

            wh_code = str(
                rec.get("warehouse_code")
                or rec.get("warehouse_id")
                or f"WH-ROW-{idx}"
            ).strip()
            dedup_key = str(rec.get("record_id") or f"{wh_code}::{code}")
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            phys = _validate_non_negative_number(
                rec.get("physical_qty"),
                field_name="physical_qty",
                context=f"inventory({wh_code}, {code})",
            )
            res = _validate_non_negative_number(
                rec.get("reserved_qty", 0.0),
                field_name="reserved_qty",
                context=f"inventory({wh_code}, {code})",
            )
            dmg = _validate_non_negative_number(
                rec.get("damaged_qty", 0.0),
                field_name="damaged_qty",
                context=f"inventory({wh_code}, {code})",
            )
            wh_avail = max(0.0, phys - res - dmg)

            total_physical += phys
            total_reserved += res
            total_damaged += dmg
            total_available += wh_avail
            warehouse_codes.append(wh_code)
            breakdown.append(
                {
                    "warehouse_code": wh_code,
                    "physical_qty": _clean_number(phys),
                    "reserved_qty": _clean_number(res),
                    "damaged_qty": _clean_number(dmg),
                    "available_qty": _clean_number(wh_avail),
                }
            )

        if warehouse_codes:
            avail_clean = _clean_number(total_available)
            return InventoryAvailability(
                material_id=code,
                physical_qty=_clean_number(total_physical),
                reserved_qty=_clean_number(total_reserved),
                damaged_qty=_clean_number(total_damaged),
                available_qty=avail_clean,
                usable_available_qty=avail_clean,
                inventory_source="postgresql_inventory",
                status="AVAILABLE" if avail_clean > 0.0 else "ZERO_STOCK",
                warehouse_codes=tuple(warehouse_codes),
                warehouse_breakdown=tuple(breakdown),
                assumptions=(
                    "Available stock aggregated across active warehouses as sum(max(0, physical_qty - reserved_qty - damaged_qty)).",
                ),
            )

    # Tier 2: PostgreSQL Material baseline stock fallback (when inventory table has no rows)
    if allow_material_fallback and material_stock is not None:
        raw_initial = material_stock.get("initial_stock_units")
        raw_hand = material_stock.get("stock_on_hand")
        chosen_raw = raw_initial if raw_initial is not None else raw_hand
        if chosen_raw is not None:
            stock_val = _clean_number(
                _validate_non_negative_number(
                    chosen_raw,
                    field_name="initial_stock_units"
                    if raw_initial is not None
                    else "stock_on_hand",
                    context=f"material({code})",
                )
            )
            return InventoryAvailability(
                material_id=code,
                physical_qty=stock_val,
                reserved_qty=0.0,
                damaged_qty=0.0,
                available_qty=stock_val,
                usable_available_qty=stock_val,
                inventory_source="postgresql_material_fallback",
                status="FALLBACK_MATERIAL_STOCK" if stock_val > 0.0 else "ZERO_STOCK",
                assumptions=(
                    "No active warehouse inventory rows present; used Material baseline stock without separate reserved/damaged breakdown.",
                ),
            )

    # Tier 3: Scenario fixture fallback
    if allow_material_fallback and scenario_part is not None:
        raw_initial = scenario_part.get("initial_stock_units")
        raw_hand = scenario_part.get("stock_on_hand")
        chosen_raw = raw_initial if raw_initial is not None else raw_hand
        if chosen_raw is not None:
            stock_val = _clean_number(
                _validate_non_negative_number(
                    chosen_raw,
                    field_name="initial_stock_units"
                    if raw_initial is not None
                    else "stock_on_hand",
                    context=f"scenario_part({code})",
                )
            )
            return InventoryAvailability(
                material_id=code,
                physical_qty=stock_val,
                reserved_qty=0.0,
                damaged_qty=0.0,
                available_qty=stock_val,
                usable_available_qty=stock_val,
                inventory_source="scenario_fixture",
                status="FALLBACK_SCENARIO_STOCK" if stock_val > 0.0 else "ZERO_STOCK",
                assumptions=(
                    "Used scenario fixture part baseline stock without separate reserved/damaged breakdown.",
                ),
            )

    # Tier 4: Missing / unconfigured inventory
    return InventoryAvailability(
        material_id=code,
        physical_qty=0.0,
        reserved_qty=0.0,
        damaged_qty=0.0,
        available_qty=None,
        usable_available_qty=0.0,
        inventory_source="none",
        status="MISSING_INVENTORY",
        assumptions=(
            "No warehouse inventory records and no supported fallback stock exist; missing inventory is not fabricated as stock.",
        ),
    )


def calculate_bom_scaled_demand(
    order_lines: Sequence[Mapping[str, Any]],
    bom_by_product: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    known_material_ids: set[str] | None = None,
    target_material_ids: set[str] | None = None,
    require_bom_for_every_product: bool = True,
) -> BOMDemandSummary:
    """Multiply finished-product order quantities by active BOM multipliers.

    Deduplicates duplicate component rows within the same product BOM so a component
    is never counted twice for a single BOM version, while properly aggregating demand
    across multiple order lines and multiple finished products sharing a component.
    """
    # Normalize and deduplicate BOM entries per product
    normalized_bom: dict[str, list[tuple[str, float]]] = {}
    for raw_prod_id, bom_rows in bom_by_product.items():
        prod_id = str(raw_prod_id or "").strip()
        if not prod_id:
            raise ShortageCalculationError("BOM entry contains empty product_id.")
        seen_materials: set[str] = set()
        entries: list[tuple[str, float]] = []
        for row in bom_rows:
            mat_id = str(
                row.get("material_id") or row.get("part_id") or row.get("source") or ""
            ).strip()
            if not mat_id:
                raise ShortageCalculationError(
                    f"BOM for product '{prod_id}' contains a component with missing material_id."
                )
            if known_material_ids is not None and mat_id not in known_material_ids:
                raise ShortageCalculationError(
                    f"BOM for product '{prod_id}' references unknown material '{mat_id}'."
                )
            qpu = _validate_positive_number(
                row.get("quantity_per_unit")
                if row.get("quantity_per_unit") is not None
                else row.get("quantity_per_product"),
                field_name="quantity_per_unit",
                context=f"BOM({prod_id} -> {mat_id})",
            )
            if mat_id in seen_materials:
                continue
            seen_materials.add(mat_id)
            entries.append((mat_id, qpu))
        normalized_bom[prod_id] = entries

    gross_by_material: dict[str, float] = {}
    contributions_by_material: dict[str, list[dict[str, Any]]] = {}
    order_material_gross: dict[tuple[str, str], float] = {}

    for idx, line in enumerate(order_lines):
        order_id = str(line.get("order_id") or f"LINE-{idx}").strip()
        prod_id = str(line.get("product_id") or "").strip()
        if not prod_id:
            raise ShortageCalculationError(
                f"Order '{order_id}' contains an order line without product_id."
            )
        product_qty = _validate_non_negative_number(
            line.get("quantity"),
            field_name="quantity",
            context=f"order({order_id}, {prod_id})",
        )

        if prod_id not in normalized_bom or not normalized_bom[prod_id]:
            if require_bom_for_every_product:
                raise ShortageCalculationError(
                    f"Missing active BOM for product '{prod_id}' referenced by order '{order_id}'."
                )
            continue

        for mat_id, qpu in normalized_bom[prod_id]:
            if target_material_ids is not None and mat_id not in target_material_ids:
                continue
            scaled_qty = _clean_number(product_qty * qpu)
            gross_by_material[mat_id] = _clean_number(
                gross_by_material.get(mat_id, 0.0) + scaled_qty
            )
            key = (order_id, mat_id)
            order_material_gross[key] = _clean_number(
                order_material_gross.get(key, 0.0) + scaled_qty
            )
            contributions_by_material.setdefault(mat_id, []).append(
                {
                    "order_id": order_id,
                    "product_id": prod_id,
                    "product_quantity": _clean_number(product_qty),
                    "bom_multiplier": _clean_number(qpu),
                    "gross_component_demand": scaled_qty,
                }
            )

    return BOMDemandSummary(
        gross_by_material=gross_by_material,
        contributions_by_material=contributions_by_material,
        order_material_gross=order_material_gross,
    )


def calculate_material_shortage(
    material_code: str,
    gross_demand: float,
    availability: InventoryAvailability,
    *,
    order_contributions: Sequence[Mapping[str, Any]] | None = None,
) -> MaterialShortageResult:
    """Calculate deterministic net shortage while keeping gross and stock metrics distinct.

    Stage 2 stock-offset policy: ``available_inventory`` offsets affected-order gross
    component demand directly (``net_shortage = max(0, gross_demand - available_inventory)``).
    Separate background plant consumption is not deducted again here so simulation burn
    and recovery procurement never double-count the same starting stock.

    When ``availability.status == 'MISSING_INVENTORY'`` (``available_qty is None``),
    ``net_shortage`` remains ``None`` and ``status`` is ``'MISSING_INVENTORY'`` so missing
    stock data is never silently fabricated as zero stock.
    """
    code = str(material_code or "").strip()
    if not code:
        raise ShortageCalculationError("material_code is required for shortage calculation.")

    clean_gross = _clean_number(
        _validate_non_negative_number(
            gross_demand,
            field_name="gross_demand",
            context=f"shortage({code})",
        )
    )

    assumptions = list(availability.assumptions)
    assumptions.append(
        "Stage 2 offset policy: available_inventory directly offsets breached/affected order gross demand without double-deducting baseline plant burn."
    )

    if availability.available_qty is None or availability.status == "MISSING_INVENTORY":
        return MaterialShortageResult(
            material_id=code,
            gross_demand=clean_gross,
            physical_inventory=availability.physical_qty,
            reserved_inventory=availability.reserved_qty,
            damaged_inventory=availability.damaged_qty,
            available_inventory=None,
            net_shortage=None,
            inventory_source=availability.inventory_source,
            status="MISSING_INVENTORY",
            assumptions=tuple(assumptions),
            order_breakdown=tuple(dict(item) for item in (order_contributions or ())),
        )

    net = max(0.0, _clean_number(clean_gross - availability.available_qty))
    status = "SHORTAGE" if net > 0.0 else "NO_SHORTAGE"

    return MaterialShortageResult(
        material_id=code,
        gross_demand=clean_gross,
        physical_inventory=availability.physical_qty,
        reserved_inventory=availability.reserved_qty,
        damaged_inventory=availability.damaged_qty,
        available_inventory=availability.available_qty,
        net_shortage=net,
        inventory_source=availability.inventory_source,
        status=status,
        assumptions=tuple(assumptions),
        order_breakdown=tuple(dict(item) for item in (order_contributions or ())),
    )


def allocate_stock_to_recovery_orders(
    order_specs: Sequence[Mapping[str, Any]],
    *,
    gross_by_order: Mapping[str, float],
    available_stock: float | None,
) -> list[RecoveryOrder]:
    """Convert order-level gross BOM requirements into net ``RecoveryOrder`` entries.

    Allocates ``available_stock`` deterministically by urgency
    ``(-priority, deadline_hours, order_id)`` so:
    - Individual order net requirements sum exactly to ``max(0, sum(gross) - available)``.
    - Missing inventory (``available_stock is None``) performs zero stock offset rather
      than inventing stock, leaving conservative gross requirements on recovery orders.
    """
    candidates: list[dict[str, Any]] = []
    for spec in order_specs:
        order_id = str(spec.get("order_id") or "").strip()
        if not order_id:
            continue
        gross_qty = float(gross_by_order.get(order_id, 0.0))
        if gross_qty <= 0.0:
            continue
        deadline = float(spec["deadline_hours"])
        priority = int(spec["priority"])
        candidates.append(
            {
                "order_id": order_id,
                "gross_qty": gross_qty,
                "deadline_hours": max(0.0, deadline),
                "priority": priority,
            }
        )

    candidates.sort(key=lambda item: (-item["priority"], item["deadline_hours"], item["order_id"]))

    remaining_stock = float(available_stock) if available_stock is not None else 0.0
    recovery_orders: list[RecoveryOrder] = []
    for item in candidates:
        gross = item["gross_qty"]
        offset = min(gross, remaining_stock) if remaining_stock > 0.0 else 0.0
        remaining_stock = max(0.0, remaining_stock - offset)
        net_qty = max(0.0, _clean_number(gross - offset))
        if net_qty <= 0.0:
            continue
        required_int = int(math.ceil(net_qty))
        recovery_orders.append(
            RecoveryOrder(
                order_id=item["order_id"],
                required_quantity=required_int,
                deadline_hours=item["deadline_hours"],
                priority=item["priority"],
            )
        )

    return recovery_orders


__all__ = [
    "BOMDemandSummary",
    "InventoryAvailability",
    "MaterialShortageResult",
    "ShortageCalculationError",
    "allocate_stock_to_recovery_orders",
    "calculate_bom_scaled_demand",
    "calculate_material_shortage",
    "resolve_material_inventory_availability",
]
