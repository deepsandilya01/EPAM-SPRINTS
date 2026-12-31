"""Stockout prediction and customer order breach analysis (single-part and multi-part)."""

from __future__ import annotations

from typing import Dict, Optional, Sequence, Set

from backend.app.models.impact import RippleImpactSummary
from backend.app.models.inventory import InventoryDepletionTimeline
from backend.app.models.stockout import BreachedOrder, StockoutPredictionResult


def _resolve_effective_stockout_hour(depletion: InventoryDepletionTimeline) -> Optional[float]:
    """Prefer exact continuous fractional stockout time over rounded hourly reporting ticks."""
    if depletion.exact_stockout_hour is not None:
        return float(depletion.exact_stockout_hour)
    if depletion.stockout_hour is not None:
        return float(depletion.stockout_hour)
    return None


def predict_stockout_and_orders(
    depletion: InventoryDepletionTimeline,
    impact: RippleImpactSummary,
    order_deadlines: Dict[str, float],
    recovery_lead_time_hours: Optional[float] = 5.0,
    part_downstream_orders: Optional[Set[str]] = None,
) -> StockoutPredictionResult:
    """Predict inventory stockout inflection and identify failing customer orders.

    Uses exact continuous stockout timing when present so fractional depletion
    is never rounded upward before evaluating delivery feasibility.
    """
    stockout_hour = _resolve_effective_stockout_hour(depletion)

    if stockout_hour is None or recovery_lead_time_hours is None:
        return StockoutPredictionResult(
            part_id=depletion.part_id,
            stockout_hour=stockout_hour,
            no_stockout=(stockout_hour is None),
            breached_orders=[],
            total_breached=0,
        )

    recovery_threshold = stockout_hour + float(recovery_lead_time_hours)

    breached: list[BreachedOrder] = []
    for order_id in impact.affected_orders:
        if part_downstream_orders is not None and order_id not in part_downstream_orders:
            continue

        deadline = order_deadlines.get(order_id)
        if deadline is None:
            continue

        will_fail = deadline <= recovery_threshold
        if will_fail:
            breached.append(
                BreachedOrder(
                    order_id=order_id,
                    delivery_deadline_hours=float(deadline),
                    will_fail=True,
                    reason=(
                        f"Delivery due at hour {deadline}, but part '{depletion.part_id}' "
                        f"stocks out at hour {stockout_hour} (recovery available at hour {recovery_threshold})"
                    ),
                )
            )

    return StockoutPredictionResult(
        part_id=depletion.part_id,
        stockout_hour=stockout_hour,
        no_stockout=False,
        breached_orders=breached,
        total_breached=len(breached),
    )


def predict_multi_part_stockouts(
    depletions: Sequence[InventoryDepletionTimeline],
    impact: RippleImpactSummary,
    order_deadlines: Dict[str, float],
    recovery_lead_time_hours: Optional[float],
    part_downstream_orders_map: Dict[str, Set[str]],
) -> tuple[Dict[str, StockoutPredictionResult], list[BreachedOrder]]:
    """Evaluate stockouts independently for every simulated part and aggregate breached orders."""
    per_part: Dict[str, StockoutPredictionResult] = {}
    breached_by_order: Dict[str, BreachedOrder] = {}

    for depletion in depletions:
        downstream = part_downstream_orders_map.get(depletion.part_id)
        pred = predict_stockout_and_orders(
            depletion=depletion,
            impact=impact,
            order_deadlines=order_deadlines,
            recovery_lead_time_hours=recovery_lead_time_hours,
            part_downstream_orders=downstream,
        )
        per_part[depletion.part_id] = pred
        for order in pred.breached_orders:
            if order.order_id not in breached_by_order:
                breached_by_order[order.order_id] = order

    aggregated_breached = [
        breached_by_order[oid]
        for oid in impact.affected_orders
        if oid in breached_by_order
    ]
    for oid, order in breached_by_order.items():
        if oid not in impact.affected_orders:
            aggregated_breached.append(order)

    return per_part, aggregated_breached


__all__ = ["predict_multi_part_stockouts", "predict_stockout_and_orders"]
