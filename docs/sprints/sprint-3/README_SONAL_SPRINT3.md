# Sonal — Sprint 3 Recovery Ranking Module

## Assigned responsibility
Implement recovery-option cost/delivery-impact comparison, weighted ranking,
deterministic tie-breaking, feasible-only recommendation filtering, and a
human-readable ranking rationale.

## Files
- `backend/app/recovery/ranking.py` — ranking implementation.
- `backend/tests/unit/test_recovery_ranking.py` — unit tests.

## Important team decisions still required
The planning document says the ranking weights, numerical thresholds, and final
payload fields must be agreed during Days 1–2. This starter implementation uses
illustrative defaults of 50% cost and 50% delivery delay. Confirm these with
Mishti, Kanak and Ansh before production integration.

## Expected input
```python
options = [
    {
        "option_id": "ALT-01",
        "action_type": "alternate_sourcing",
        "feasibility_status": "FEASIBLE",
        "estimated_cost": 5000,
        "delivery_delay_hours": 2,
        "reason_codes": []
    }
]
```

Feasibility can also be supplied as `is_feasible: true/false`.
Unverified feasibility is not treated as feasible.

## Usage
```python
from backend.app.recovery.ranking import compare_recovery_options

response = compare_recovery_options(
    options,
    weights={"cost": 0.5, "delay": 0.5}
)
```

The response includes `rank`, `cost_score`, `delay_score`, `final_score`,
`ranking_status`, `ranking_rationale`, and `recommended`.

## Ranking behaviour
- Cost and delay are normalized to 0–100; higher score is better.
- Both weights must be non-negative and sum to 1.
- Only feasible options with both metrics receive a rank.
- Infeasible, unverified, or incomplete options remain visible but are not
  recommended.
- Ties are resolved deterministically by lower cost, lower delay, then option ID.
- No recovery options are invented by this module; candidate generation belongs
  to Mishti and feasibility validation belongs to Kanak.

## Run tests
From the extracted project root:
```bash
python -m pip install pytest
python -m pytest backend/tests/unit/test_recovery_ranking.py -q
```

## Integration note
Before merging into the shared EPAM-SPRINTS repository, compare the field names
with Mishti's recovery option model and Ansh's agreed Pydantic/API schema. Adapt
the import path to the repository's actual package layout if it differs.
