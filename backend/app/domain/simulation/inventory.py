"""Discrete-time hourly and continuous exact-timing inventory depletion simulator."""

from __future__ import annotations

import math
from typing import Optional

from backend.app.models.inventory import (
    HourlyStockPoint,
    InventoryDepletionTimeline,
)


def _validate_finite_non_negative(value: float, name: str) -> float:
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{name} must be finite")
    if numeric < 0.0:
        raise ValueError(f"{name} must be non-negative")
    return numeric


def simulate_inventory_depletion(
    part_id: str,
    initial_stock: Optional[float],
    hourly_consumption: Optional[float],
    delay_duration_hours: float,
    simulation_horizon_hours: int = 72,
    recovery_lead_time_hours: Optional[float] = 5.0,
    *,
    inventory_source: Optional[str] = None,
) -> InventoryDepletionTimeline:
    """Calculate exact continuous stockout timing and hourly inventory reporting series.

    Boundary convention:
    - Supply is disrupted for ``delay_duration_hours``; recovery replenishment arrives
      at ``resupply_hour = delay_duration_hours + recovery_lead_time_hours``.
    - A stockout occurs strictly before replenishment arrives
      (``raw_depletion_hour < resupply_hour`` and ``<= simulation_horizon_hours``).
    - Replenishment arriving exactly at or before depletion (``raw_depletion_hour >= resupply_hour``)
      avoids stockout cleanly.
    - Explicit ``0.0`` values are preserved using ``is not None`` checks; missing
      inputs remain ``None`` with explicit status codes rather than fabricated defaults.
    """
    if not part_id or not part_id.strip():
        raise ValueError("part_id must not be empty")
    delay = _validate_finite_non_negative(delay_duration_hours, "delay_duration_hours")
    if simulation_horizon_hours < 0:
        raise ValueError("simulation_horizon_hours must be non-negative")

    if initial_stock is None:
        return InventoryDepletionTimeline(
            part_id=part_id,
            initial_stock=None,
            hourly_consumption=hourly_consumption,
            delay_hours=delay,
            timeline=[],
            stockout_hour=None,
            exact_stockout_hour=None,
            estimated_depletion_hour=None,
            recovery_lead_time_hours=recovery_lead_time_hours,
            resupply_hour=None,
            inventory_source=inventory_source,
            status="MISSING_INVENTORY",
            assumptions=[
                "Initial inventory is missing or unconfigured; depletion cannot be calculated without fabricating stock."
            ],
        )

    stock = _validate_finite_non_negative(initial_stock, "initial_stock")

    if hourly_consumption is None:
        return InventoryDepletionTimeline(
            part_id=part_id,
            initial_stock=stock,
            hourly_consumption=None,
            delay_hours=delay,
            timeline=[],
            stockout_hour=None,
            exact_stockout_hour=None,
            estimated_depletion_hour=None,
            recovery_lead_time_hours=recovery_lead_time_hours,
            resupply_hour=None,
            inventory_source=inventory_source,
            status="MISSING_CONSUMPTION",
            assumptions=[
                "Consumption rate is missing or unconfigured; depletion cannot be calculated."
            ],
        )

    rate = _validate_finite_non_negative(hourly_consumption, "hourly_consumption")

    if recovery_lead_time_hours is None:
        est_hour = round(stock / rate, 6) if rate > 0.0 else None
        current_stock = stock
        timeline = []
        for hour in range(simulation_horizon_hours + 1):
            if hour > 0:
                current_stock = max(0.0, current_stock - rate)
            timeline.append(
                HourlyStockPoint(
                    hour=hour,
                    stock_units=round(current_stock, 4),
                    supply_blocked=hour < delay,
                )
            )
        return InventoryDepletionTimeline(
            part_id=part_id,
            initial_stock=stock,
            hourly_consumption=rate,
            delay_hours=delay,
            timeline=timeline,
            stockout_hour=None,
            exact_stockout_hour=None,
            estimated_depletion_hour=est_hour,
            recovery_lead_time_hours=None,
            resupply_hour=None,
            inventory_source=inventory_source,
            status="MISSING_RECOVERY_LEAD_TIME",
            assumptions=[
                "Recovery lead time is missing; replenishment boundary and stockout occurrence remain indeterminate."
            ],
        )

    lead_time = _validate_finite_non_negative(
        recovery_lead_time_hours, "recovery_lead_time_hours"
    )
    resupply_hour = round(delay + lead_time, 6)

    if rate == 0.0:
        timeline = [
            HourlyStockPoint(
                hour=hour,
                stock_units=round(stock, 4),
                supply_blocked=hour < delay,
            )
            for hour in range(simulation_horizon_hours + 1)
        ]
        return InventoryDepletionTimeline(
            part_id=part_id,
            initial_stock=stock,
            hourly_consumption=0.0,
            delay_hours=delay,
            timeline=timeline,
            stockout_hour=None,
            exact_stockout_hour=None,
            estimated_depletion_hour=None,
            recovery_lead_time_hours=lead_time,
            resupply_hour=resupply_hour,
            inventory_source=inventory_source,
            status="NO_CONSUMPTION",
            assumptions=[
                "Hourly consumption is 0.0; no inventory depletion occurs."
            ],
        )

    raw_depletion = stock / rate
    estimated_depletion = round(raw_depletion, 6)
    occurs_before_resupply = raw_depletion < resupply_hour
    within_horizon = raw_depletion <= float(simulation_horizon_hours)
    is_stockout = occurs_before_resupply and within_horizon

    exact_stockout: Optional[float] = estimated_depletion if is_stockout else None
    discrete_stockout_hour: Optional[float] = 0.0 if (is_stockout and stock == 0.0) else None

    current_stock = stock
    timeline = []
    for hour in range(simulation_horizon_hours + 1):
        if hour > 0:
            current_stock = max(0.0, current_stock - rate)

        timeline.append(
            HourlyStockPoint(
                hour=hour,
                stock_units=round(current_stock, 4),
                supply_blocked=hour < delay,
            )
        )

        if (
            is_stockout
            and discrete_stockout_hour is None
            and hour > 0
            and current_stock == 0.0
        ):
            discrete_stockout_hour = float(hour)

    return InventoryDepletionTimeline(
        part_id=part_id,
        initial_stock=stock,
        hourly_consumption=rate,
        delay_hours=delay,
        timeline=timeline,
        stockout_hour=discrete_stockout_hour,
        exact_stockout_hour=exact_stockout,
        estimated_depletion_hour=estimated_depletion,
        recovery_lead_time_hours=lead_time,
        resupply_hour=resupply_hour,
        inventory_source=inventory_source,
        status="STOCKOUT" if is_stockout else "NO_STOCKOUT",
        assumptions=[
            "Replenishment arrives at delay_duration_hours + recovery_lead_time_hours; stockout occurs strictly when exact_depletion < resupply_hour within simulation_horizon_hours."
        ],
    )
