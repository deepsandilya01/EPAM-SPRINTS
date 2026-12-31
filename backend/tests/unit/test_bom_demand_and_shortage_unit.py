"""Stage 2 Unit Tests: BOM-scaled demand, inventory availability, and net shortages."""

from __future__ import annotations

import pytest

from backend.app.data.loader import get_recovery_orders, load_scenario_dataset
from backend.app.domain.recovery.shortage import (
    ShortageCalculationError,
    allocate_stock_to_recovery_orders,
    calculate_bom_scaled_demand,
    calculate_material_shortage,
    resolve_material_inventory_availability,
)


@pytest.mark.unit
def test_canonical_120_harness_demand_and_shortage_from_dataset():
    """Test 1: Canonical ORD-01 (40) + ORD-02 (25) on PROD-01 (PART-05 x2) with stock 10 -> 130 gross, 120 net."""
    dataset = load_scenario_dataset()
    bom_by_product: dict[str, list[dict]] = {}
    for edge in dataset["edges"]["used_in"]:
        bom_by_product.setdefault(edge["target"], []).append(
            {"material_id": edge["source"], "quantity_per_unit": edge["quantity_per_unit"]}
        )

    orders = [
        o for o in dataset["nodes"]["orders"] if o["order_id"] in {"ORD-01", "ORD-02"}
    ]
    demand = calculate_bom_scaled_demand(
        [{"order_id": o["order_id"], "product_id": o["product_id"], "quantity": o["quantity"]} for o in orders],
        bom_by_product,
        target_material_ids={"PART-05"},
    )
    part_05 = next(p for p in dataset["nodes"]["parts"] if p["part_id"] == "PART-05")
    availability = resolve_material_inventory_availability("PART-05", scenario_part=part_05)
    shortage = calculate_material_shortage(
        "PART-05",
        demand.gross_by_material["PART-05"],
        availability,
        order_contributions=demand.contributions_by_material["PART-05"],
    )

    assert shortage.gross_demand == 130.0
    assert shortage.available_inventory == 10.0
    assert shortage.net_shortage == 120.0
    assert shortage.inventory_source == "scenario_fixture"
    assert shortage.status == "SHORTAGE"

    rec_orders = allocate_stock_to_recovery_orders(
        [
            {
                "order_id": o["order_id"],
                "deadline_hours": o["delivery_deadline_hours"],
                "priority": o["priority"],
            }
            for o in orders
        ],
        gross_by_order={
            o["order_id"]: demand.order_material_gross[(o["order_id"], "PART-05")]
            for o in orders
        },
        available_stock=availability.available_qty,
    )
    assert [(ro.order_id, ro.required_quantity) for ro in rec_orders] == [
        ("ORD-01", 70),
        ("ORD-02", 50),
    ]
    assert sum(ro.required_quantity for ro in rec_orders) == 120


@pytest.mark.unit
def test_canonical_two_products_shared_2x_multiplier_produces_120():
    """Test 1b: Explicit 40 PROD-01 + 25 PROD-02 both with 2x multiplier and 10 stock -> 130 gross, 120 net."""
    order_lines = [
        {"order_id": "ORD-A", "product_id": "PROD-01", "quantity": 40},
        {"order_id": "ORD-B", "product_id": "PROD-02", "quantity": 25},
    ]
    bom_by_product = {
        "PROD-01": [{"material_id": "PART-05", "quantity_per_unit": 2}],
        "PROD-02": [{"material_id": "PART-05", "quantity_per_unit": 2}],
    }
    demand = calculate_bom_scaled_demand(order_lines, bom_by_product)
    availability = resolve_material_inventory_availability(
        "PART-05",
        material_stock={"initial_stock_units": 10.0, "stock_on_hand": 10},
    )
    shortage = calculate_material_shortage("PART-05", demand.gross_by_material["PART-05"], availability)

    assert shortage.gross_demand == 130.0
    assert shortage.available_inventory == 10.0
    assert shortage.net_shortage == 120.0


@pytest.mark.unit
def test_missing_inventory_explicit_status_without_stock_fabrication():
    """Test 2: No warehouse inventory and no fallback stock returns MISSING_INVENTORY with None available/net."""
    avail_none = resolve_material_inventory_availability("PART-05")
    assert avail_none.status == "MISSING_INVENTORY"
    assert avail_none.inventory_source == "none"
    assert avail_none.available_qty is None

    shortage = calculate_material_shortage("PART-05", 50.0, avail_none)
    assert shortage.gross_demand == 50.0
    assert shortage.available_inventory is None
    assert shortage.net_shortage is None
    assert shortage.status == "MISSING_INVENTORY"

    # When fallback is explicitly disallowed and warehouse table is empty, do not invent fallback stock
    avail_strict = resolve_material_inventory_availability(
        "PART-05",
        warehouse_records=[],
        material_stock={"initial_stock_units": 10.0},
        allow_material_fallback=False,
    )
    assert avail_strict.status == "MISSING_INVENTORY"
    assert avail_strict.available_qty is None


@pytest.mark.unit
def test_reserved_inventory_excluded_from_usable_stock():
    """Test 3: Reserved stock is preserved separately and excluded from available stock."""
    avail = resolve_material_inventory_availability(
        "PART-05",
        warehouse_records=[
            {
                "warehouse_code": "WH-01",
                "material_code": "PART-05",
                "physical_qty": 50.0,
                "reserved_qty": 35.0,
                "damaged_qty": 0.0,
            }
        ],
    )
    shortage = calculate_material_shortage("PART-05", 40.0, avail)

    assert shortage.physical_inventory == 50.0
    assert shortage.reserved_inventory == 35.0
    assert shortage.damaged_inventory == 0.0
    assert shortage.available_inventory == 15.0
    assert shortage.net_shortage == 25.0


@pytest.mark.unit
def test_damaged_inventory_excluded_and_negative_warehouse_balance_clamped():
    """Test 4: Damaged stock is excluded and over-reserved negative warehouse balances clamp at 0."""
    avail = resolve_material_inventory_availability(
        "PART-05",
        warehouse_records=[
            {
                "warehouse_code": "WH-OVER",
                "material_code": "PART-05",
                "physical_qty": 10.0,
                "reserved_qty": 8.0,
                "damaged_qty": 5.0,
            },
            {
                "warehouse_code": "WH-CLEAN",
                "material_code": "PART-05",
                "physical_qty": 50.0,
                "reserved_qty": 0.0,
                "damaged_qty": 20.0,
            },
        ],
    )
    shortage = calculate_material_shortage("PART-05", 45.0, avail)

    assert shortage.physical_inventory == 60.0
    assert shortage.reserved_inventory == 8.0
    assert shortage.damaged_inventory == 25.0
    # WH-OVER clamps at 0.0 rather than -3.0 subtracting from WH-CLEAN's 30.0
    assert shortage.available_inventory == 30.0
    assert shortage.net_shortage == 15.0


@pytest.mark.unit
def test_multiple_warehouses_aggregate_active_without_duplicate_counting():
    """Test 5: Active warehouses aggregate cleanly, inactive excluded, duplicates ignored."""
    avail = resolve_material_inventory_availability(
        "PART-05",
        warehouse_records=[
            {
                "record_id": "rec-1",
                "warehouse_code": "WH-EAST",
                "warehouse_is_active": True,
                "material_code": "PART-05",
                "physical_qty": 15.0,
                "reserved_qty": 5.0,
                "damaged_qty": 2.0,
            },
            {
                "record_id": "rec-1",  # duplicate record must not be double-counted
                "warehouse_code": "WH-EAST",
                "warehouse_is_active": True,
                "material_code": "PART-05",
                "physical_qty": 15.0,
                "reserved_qty": 5.0,
                "damaged_qty": 2.0,
            },
            {
                "record_id": "rec-2",
                "warehouse_code": "WH-WEST",
                "warehouse_is_active": True,
                "material_code": "PART-05",
                "physical_qty": 20.0,
                "reserved_qty": 8.0,
                "damaged_qty": 0.0,
            },
            {
                "record_id": "rec-3",
                "warehouse_code": "WH-CLOSED",
                "warehouse_is_active": False,
                "material_code": "PART-05",
                "physical_qty": 500.0,
                "reserved_qty": 0.0,
                "damaged_qty": 0.0,
            },
        ],
    )
    assert avail.available_qty == 20.0  # (15-5-2=8) + (20-8-0=12)
    assert avail.physical_qty == 35.0
    assert avail.reserved_qty == 13.0
    assert avail.damaged_qty == 2.0
    assert avail.warehouse_codes == ("WH-EAST", "WH-WEST")


@pytest.mark.unit
def test_multiple_products_and_different_multipliers_and_bom_deduplication():
    """Tests 6 & 7: Aggregate across products with distinct BOM multipliers; deduplicate duplicate BOM lines."""
    order_lines = [
        {"order_id": "ORD-1", "product_id": "PROD-A", "quantity": 10},
        {"order_id": "ORD-2", "product_id": "PROD-B", "quantity": 4},
        {"order_id": "ORD-2", "product_id": "PROD-A", "quantity": 2.5},  # fractional supported
    ]
    bom_by_product = {
        "PROD-A": [
            {"material_id": "PART-X", "quantity_per_unit": 3},
            {"material_id": "PART-X", "quantity_per_unit": 3},  # duplicate component line in same BOM
        ],
        "PROD-B": [
            {"material_id": "PART-X", "quantity_per_unit": 5},
        ],
    }

    demand = calculate_bom_scaled_demand(order_lines, bom_by_product)
    # (10 * 3) + (4 * 5) + (2.5 * 3) = 30 + 20 + 7.5 = 57.5
    assert demand.gross_by_material["PART-X"] == 57.5
    assert demand.order_material_gross[("ORD-2", "PART-X")] == 27.5


@pytest.mark.unit
def test_multiple_bom_components_return_independent_shortages():
    """Test 8: Multiple BOM components produce distinct gross, available, and shortage results."""
    order_lines = [
        {"order_id": "ORD-01", "product_id": "PROD-01", "quantity": 40},
        {"order_id": "ORD-02", "product_id": "PROD-01", "quantity": 25},
    ]
    bom_by_product = {
        "PROD-01": [
            {"material_id": "PART-01", "quantity_per_unit": 1},
            {"material_id": "PART-02", "quantity_per_unit": 1},
            {"material_id": "PART-05", "quantity_per_unit": 2},
        ]
    }
    demand = calculate_bom_scaled_demand(order_lines, bom_by_product)
    stocks = {"PART-01": 120.0, "PART-02": 200.0, "PART-05": 10.0}

    shortages = {
        mat: calculate_material_shortage(
            mat,
            gross,
            resolve_material_inventory_availability(mat, material_stock={"initial_stock_units": stocks[mat]}),
        )
        for mat, gross in demand.gross_by_material.items()
    }

    assert shortages["PART-01"].gross_demand == 65.0
    assert shortages["PART-01"].net_shortage == 0.0
    assert shortages["PART-01"].status == "NO_SHORTAGE"

    assert shortages["PART-02"].gross_demand == 65.0
    assert shortages["PART-02"].net_shortage == 0.0

    assert shortages["PART-05"].gross_demand == 130.0
    assert shortages["PART-05"].net_shortage == 120.0
    assert shortages["PART-05"].status == "SHORTAGE"


@pytest.mark.unit
def test_zero_demand_and_explicit_zero_stock_not_overwritten_by_truthiness():
    """Test 9: Explicit 0.0 stock and 0 order quantities are preserved without falsy fallbacks."""
    avail_mat_zero = resolve_material_inventory_availability(
        "PART-ZERO",
        material_stock={"initial_stock_units": 0.0, "stock_on_hand": 99},
    )
    assert avail_mat_zero.available_qty == 0.0
    assert avail_mat_zero.status == "ZERO_STOCK"

    avail_wh_zero = resolve_material_inventory_availability(
        "PART-ZERO",
        warehouse_records=[
            {"warehouse_code": "WH-1", "material_code": "PART-ZERO", "physical_qty": 0.0}
        ],
        material_stock={"initial_stock_units": 50.0},
    )
    assert avail_wh_zero.available_qty == 0.0
    assert avail_wh_zero.inventory_source == "postgresql_inventory"

    demand = calculate_bom_scaled_demand(
        [{"order_id": "ORD-0", "product_id": "PROD-1", "quantity": 0}],
        {"PROD-1": [{"material_id": "PART-ZERO", "quantity_per_unit": 2}]},
    )
    shortage = calculate_material_shortage("PART-ZERO", demand.gross_by_material["PART-ZERO"], avail_wh_zero)
    assert shortage.gross_demand == 0.0
    assert shortage.available_inventory == 0.0
    assert shortage.net_shortage == 0.0
    assert shortage.status == "NO_SHORTAGE"


@pytest.mark.unit
def test_invalid_bom_order_and_inventory_inputs_raise_explicit_errors():
    """Test 10: Negative quantities, missing BOMs, unknown materials, and bad inventory fail explicitly."""
    # Negative order quantity
    with pytest.raises(ShortageCalculationError):
        calculate_bom_scaled_demand(
            [{"order_id": "ORD-NEG", "product_id": "PROD-1", "quantity": -5}],
            {"PROD-1": [{"material_id": "PART-1", "quantity_per_unit": 2}]},
        )

    # Zero or negative BOM multiplier
    with pytest.raises(ShortageCalculationError):
        calculate_bom_scaled_demand(
            [{"order_id": "ORD-1", "product_id": "PROD-1", "quantity": 10}],
            {"PROD-1": [{"material_id": "PART-1", "quantity_per_unit": 0}]},
        )

    # Missing BOM for product
    with pytest.raises(ShortageCalculationError, match="Missing active BOM"):
        calculate_bom_scaled_demand(
            [{"order_id": "ORD-1", "product_id": "PROD-MISSING", "quantity": 10}],
            {"PROD-1": [{"material_id": "PART-1", "quantity_per_unit": 2}]},
        )

    # Unknown material reference in BOM
    with pytest.raises(ShortageCalculationError, match="unknown material"):
        calculate_bom_scaled_demand(
            [{"order_id": "ORD-1", "product_id": "PROD-1", "quantity": 10}],
            {"PROD-1": [{"material_id": "PART-GHOST", "quantity_per_unit": 2}]},
            known_material_ids={"PART-1"},
        )

    # Negative warehouse physical/reserved/damaged inventory
    with pytest.raises(ShortageCalculationError):
        resolve_material_inventory_availability(
            "PART-1",
            warehouse_records=[
                {"warehouse_code": "WH-1", "material_code": "PART-1", "physical_qty": -1.0}
            ],
        )
    with pytest.raises(ShortageCalculationError):
        resolve_material_inventory_availability(
            "PART-1",
            warehouse_records=[
                {
                    "warehouse_code": "WH-1",
                    "material_code": "PART-1",
                    "physical_qty": 10.0,
                    "reserved_qty": -2.0,
                }
            ],
        )


@pytest.mark.unit
def test_legacy_loader_get_recovery_orders_uses_shared_net_shortage_logic():
    """Verify loader.get_recovery_orders delegates cleanly without keeping conflicting 130 math."""
    net_orders = get_recovery_orders("PART-05", ["ORD-01", "ORD-02"])
    assert [(o.order_id, o.required_quantity) for o in net_orders] == [
        ("ORD-01", 70),
        ("ORD-02", 50),
    ]
    assert sum(o.required_quantity for o in net_orders) == 120

    gross_orders = get_recovery_orders("PART-05", ["ORD-01", "ORD-02"], deduct_available_stock=False)
    assert [(o.order_id, o.required_quantity) for o in gross_orders] == [
        ("ORD-01", 80),
        ("ORD-02", 50),
    ]
