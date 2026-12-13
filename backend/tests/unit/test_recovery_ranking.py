import pytest

from backend.app.domain.recovery.ranking import (
    compare_recovery_options,
    rank_recovery_options,
)


def sample_options():
    return [
        {
            "option_id": "ALT-01",
            "action_type": "alternate_sourcing",
            "feasibility_status": "FEASIBLE",
            "estimated_cost": 5000,
            "delivery_delay_hours": 2,
        },
        {
            "option_id": "EXP-01",
            "action_type": "express_freight",
            "feasibility_status": "FEASIBLE",
            "estimated_cost": 8000,
            "delivery_delay_hours": 1,
        },
        {
            "option_id": "PRI-01",
            "action_type": "order_prioritization",
            "feasibility_status": "FEASIBLE",
            "estimated_cost": 2000,
            "delivery_delay_hours": 5,
        },
    ]


def test_only_feasible_options_receive_a_rank():
    options = sample_options()
    options.append({
        "option_id": "BAD-01",
        "action_type": "alternate_sourcing",
        "feasibility_status": "INFEASIBLE",
        "estimated_cost": 100,
        "delivery_delay_hours": 0.5,
        "reason_codes": ["SUPPLIER_CAPACITY_EXCEEDED"],
    })

    result = rank_recovery_options(options)
    infeasible = next(x for x in result if x["option_id"] == "BAD-01")

    assert infeasible["rank"] is None
    assert infeasible["recommended"] is False
    assert infeasible["feasibility_status"] == "INFEASIBLE"


def test_lower_cost_and_delay_scores_are_better():
    result = rank_recovery_options(sample_options())
    ranked = sorted(result, key=lambda x: x["rank"])

    assert ranked[0]["option_id"] == "ALT-01"
    assert ranked[0]["recommended"] is True
    assert all(x["final_score"] is not None for x in ranked)


def test_missing_metric_is_not_ranked():
    options = sample_options()
    options.append({
        "option_id": "MISS-01",
        "feasibility_status": "FEASIBLE",
        "estimated_cost": None,
        "delivery_delay_hours": 1,
    })

    result = rank_recovery_options(options)
    missing = next(x for x in result if x["option_id"] == "MISS-01")

    assert missing["rank"] is None
    assert missing["ranking_status"] == "insufficient_data"


def test_unverified_option_is_not_ranked():
    result = rank_recovery_options([
        {"option_id": "WAIT-01", "estimated_cost": 10, "delivery_delay_hours": 1}
    ])
    assert result[0]["rank"] is None
    assert result[0]["ranking_status"] == "awaiting_feasibility"


def test_tie_breaking_is_deterministic():
    options = [
        {
            "option_id": "B",
            "feasibility_status": "FEASIBLE",
            "estimated_cost": 100,
            "delivery_delay_hours": 2,
        },
        {
            "option_id": "A",
            "feasibility_status": "FEASIBLE",
            "estimated_cost": 100,
            "delivery_delay_hours": 2,
        },
    ]
    result = rank_recovery_options(options)
    assert next(x for x in result if x["option_id"] == "A")["rank"] == 1


def test_weights_must_sum_to_one():
    with pytest.raises(ValueError):
        rank_recovery_options(sample_options(), {"cost": 0.7, "delay": 0.2})


def test_api_wrapper_returns_summary():
    result = compare_recovery_options(sample_options())
    assert result["ranked_option_count"] == 3
    assert result["recommended_option_id"] is not None
