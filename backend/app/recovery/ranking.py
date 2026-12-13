"""
Sonal's Sprint 3 module: Recovery Option Ranking & Comparison.

This module ranks ONLY options explicitly marked feasible and containing
both estimated_cost and delivery_delay_hours.

The team must confirm the ranking weights and final input/output contract
with Mishti, Kanak and Ansh before production integration.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from math import isfinite
from typing import Any

DEFAULT_WEIGHTS = {"cost": 0.5, "delay": 0.5}


def _number(value: Any, field: str, option_id: str) -> float:
    """Convert a metric to a finite, non-negative float."""
    if value is None or isinstance(value, bool):
        raise ValueError(f"{field} is missing or invalid for option {option_id}")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be numeric for option {option_id}") from exc
    if not isfinite(result) or result < 0:
        raise ValueError(f"{field} must be finite and >= 0 for option {option_id}")
    return result


def _is_feasible(option: Mapping[str, Any]) -> bool | None:
    """
    Return True/False when feasibility is known.
    Return None when the option has not yet been checked.
    """
    if isinstance(option.get("is_feasible"), bool):
        return option["is_feasible"]

    status = str(option.get("feasibility_status", "")).strip().upper()
    if status in {"FEASIBLE", "PASS", "VALID"}:
        return True
    if status in {"INFEASIBLE", "FAIL", "INVALID"}:
        return False
    return None


def _validate_weights(weights: Mapping[str, float] | None) -> dict[str, float]:
    chosen = dict(DEFAULT_WEIGHTS if weights is None else weights)
    if set(chosen) != {"cost", "delay"}:
        raise ValueError("weights must contain exactly 'cost' and 'delay'")

    raw_cost = chosen["cost"]
    raw_delay = chosen["delay"]
    if (
        raw_cost is None
        or raw_delay is None
        or isinstance(raw_cost, bool)
        or isinstance(raw_delay, bool)
    ):
        raise ValueError("cost and delay weights must be non-negative numeric values")

    try:
        cost_weight = float(raw_cost)
        delay_weight = float(raw_delay)
    except (TypeError, ValueError) as exc:
        raise ValueError("cost and delay weights must be numeric") from exc
    if (
        not isfinite(cost_weight)
        or not isfinite(delay_weight)
        or cost_weight < 0
        or delay_weight < 0
        or abs((cost_weight + delay_weight) - 1.0) > 1e-9
    ):
        raise ValueError("cost and delay weights must be non-negative and sum to 1.0")

    return {"cost": cost_weight, "delay": delay_weight}


def _lower_is_better_score(value: float, minimum: float, maximum: float) -> float:
    """Min-max normalize a metric to 0..100; 100 is best."""
    if maximum == minimum:
        return 100.0
    return ((maximum - value) / (maximum - minimum)) * 100.0


def rank_recovery_options(
    options: Iterable[Mapping[str, Any]],
    weights: Mapping[str, float] | None = None,
) -> list[dict[str, Any]]:
    """
    Compare recovery options and return a deterministic ranked result.

    Expected input fields:
      option_id (or id), action_type, feasibility_status (or is_feasible),
      estimated_cost, delivery_delay_hours, reason_codes (optional).

    Output keeps infeasible/unverified/incomplete options visible, but they
    receive no rank and are never marked as recommended.
    """
    selected_weights = _validate_weights(weights)
    prepared: list[dict[str, Any]] = []

    for index, raw in enumerate(options, start=1):
        option = dict(raw)
        option_id = str(option.get("option_id") or option.get("id") or f"option-{index}")
        feasible = _is_feasible(option)

        item: dict[str, Any] = {
            "option_id": option_id,
            "action_type": option.get("action_type", "unspecified"),
            "feasibility_status": (
                "FEASIBLE" if feasible is True
                else "INFEASIBLE" if feasible is False
                else "UNVERIFIED"
            ),
            "estimated_cost": option.get("estimated_cost"),
            "delivery_delay_hours": option.get("delivery_delay_hours"),
            "reason_codes": list(option.get("reason_codes") or []),
            "rank": None,
            "cost_score": None,
            "delay_score": None,
            "final_score": None,
            "ranking_status": "not_ranked",
            "ranking_rationale": "",
            "recommended": False,
        }

        if feasible is False:
            item["ranking_rationale"] = (
                "Not ranked: feasibility checks marked this option INFEASIBLE."
            )
        elif feasible is None:
            item["ranking_status"] = "awaiting_feasibility"
            item["ranking_rationale"] = (
                "Not ranked: feasibility has not been confirmed."
            )
        else:
            try:
                cost = _number(option.get("estimated_cost"), "estimated_cost", option_id)
                delay = _number(
                    option.get("delivery_delay_hours"),
                    "delivery_delay_hours",
                    option_id,
                )
                item["estimated_cost"] = cost
                item["delivery_delay_hours"] = delay
                item["ranking_status"] = "ready"
                item["_cost"] = cost
                item["_delay"] = delay
            except ValueError as exc:
                item["ranking_status"] = "insufficient_data"
                item["ranking_rationale"] = f"Not ranked: {exc}."
        prepared.append(item)

    rankable = [item for item in prepared if item["ranking_status"] == "ready"]
    if not rankable:
        return prepared

    min_cost = min(item["_cost"] for item in rankable)
    max_cost = max(item["_cost"] for item in rankable)
    min_delay = min(item["_delay"] for item in rankable)
    max_delay = max(item["_delay"] for item in rankable)

    for item in rankable:
        cost_score = _lower_is_better_score(item["_cost"], min_cost, max_cost)
        delay_score = _lower_is_better_score(item["_delay"], min_delay, max_delay)
        final_score = (
            cost_score * selected_weights["cost"]
            + delay_score * selected_weights["delay"]
        )
        item["cost_score"] = round(cost_score, 2)
        item["delay_score"] = round(delay_score, 2)
        item["final_score"] = round(final_score, 2)
        item["ranking_status"] = "ranked"
        item["ranking_rationale"] = (
            f"Feasible option. Cost score {cost_score:.2f}/100 "
            f"(weight {selected_weights['cost']:.0%}); delivery-impact score "
            f"{delay_score:.2f}/100 (weight {selected_weights['delay']:.0%}). "
            f"Final weighted score: {final_score:.2f}/100. "
            "Lower estimated cost and lower delivery delay are preferred."
        )

    # Deterministic tie-break: final score desc, then cost asc, delay asc, ID asc.
    rankable.sort(
        key=lambda item: (
            -item["final_score"],
            item["_cost"],
            item["_delay"],
            item["option_id"],
        )
    )
    for position, item in enumerate(rankable, start=1):
        item["rank"] = position
        item["recommended"] = position == 1

    # Remove private sort fields and preserve original candidate order in output.
    result = []
    for item in prepared:
        item.pop("_cost", None)
        item.pop("_delay", None)
        result.append(item)
    return result


def compare_recovery_options(
    options: Iterable[Mapping[str, Any]],
    weights: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """API-friendly wrapper returning ranked options and summary metadata."""
    results = rank_recovery_options(options, weights)
    ranked = sorted(
        (item for item in results if item["rank"] is not None),
        key=lambda item: item["rank"],
    )
    return {
        "ranking_method": "min_max_weighted_cost_delay",
        "weights": _validate_weights(weights),
        "ranked_option_count": len(ranked),
        "recommended_option_id": ranked[0]["option_id"] if ranked else None,
        "options": results,
        "message": (
            "Ranked feasible options are available."
            if ranked
            else "No option has sufficient feasibility and cost/delay data to rank."
        ),
    }
