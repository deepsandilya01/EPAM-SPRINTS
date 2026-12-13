"""
Extended test cases for Sonal's Sprint 3 Recovery Ranking module
(backend/app/recovery/ranking.py).

Complements the 7 starter tests in test_recovery_ranking.py. Each test has an ID
(TC-xx) that is referenced in the test report.

Run from the project root:
    python -m pytest backend/tests/unit/test_recovery_ranking_extended.py -v
"""

import copy
import math

import pytest

from backend.app.recovery.ranking import (
    DEFAULT_WEIGHTS,
    compare_recovery_options,
    rank_recovery_options,
)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def opt(option_id, cost, delay, status="FEASIBLE", **extra):
    data = {
        "option_id": option_id,
        "action_type": "alternate_sourcing",
        "feasibility_status": status,
        "estimated_cost": cost,
        "delivery_delay_hours": delay,
    }
    data.update(extra)
    return data


def by_id(result, option_id):
    return next(x for x in result if x["option_id"] == option_id)


@pytest.fixture
def three_options():
    # Same data as sample_recovery_options.json / README example.
    return [
        opt("ALT-01", 5000, 2),
        opt("EXP-01", 8000, 1),
        opt("PRI-01", 2000, 5),
    ]


# --------------------------------------------------------------------------
# A. Scoring / normalization
# --------------------------------------------------------------------------
class TestScoring:
    def test_tc01_exact_scores_for_three_options(self, three_options):
        """Min-max normalization gives hand-calculated scores."""
        r = rank_recovery_options(three_options)
        # cost: min 2000 max 8000 ; delay: min 1 max 5
        alt = by_id(r, "ALT-01")
        assert alt["cost_score"] == 50.0      # (8000-5000)/6000*100
        assert alt["delay_score"] == 75.0     # (5-2)/4*100
        assert alt["final_score"] == 62.5
        exp = by_id(r, "EXP-01")
        assert (exp["cost_score"], exp["delay_score"], exp["final_score"]) == (0.0, 100.0, 50.0)
        pri = by_id(r, "PRI-01")
        assert (pri["cost_score"], pri["delay_score"], pri["final_score"]) == (100.0, 0.0, 50.0)

    def test_tc02_best_metric_scores_100_worst_scores_0(self):
        r = rank_recovery_options([opt("A", 10, 10), opt("B", 20, 20), opt("C", 30, 30)])
        assert by_id(r, "A")["cost_score"] == 100.0
        assert by_id(r, "C")["cost_score"] == 0.0
        assert by_id(r, "B")["cost_score"] == 50.0

    def test_tc03_single_feasible_option_gets_perfect_score_and_rank_1(self):
        r = rank_recovery_options([opt("ONLY", 999, 9)])
        assert r[0]["rank"] == 1
        assert r[0]["recommended"] is True
        assert r[0]["cost_score"] == r[0]["delay_score"] == r[0]["final_score"] == 100.0

    def test_tc04_identical_metric_values_all_score_100_for_that_metric(self):
        r = rank_recovery_options([opt("A", 100, 1), opt("B", 100, 9)])
        assert by_id(r, "A")["cost_score"] == 100.0
        assert by_id(r, "B")["cost_score"] == 100.0
        assert by_id(r, "A")["rank"] == 1  # better delay wins

    def test_tc05_zero_values_are_valid(self):
        r = rank_recovery_options([opt("FREE", 0, 0), opt("PAID", 10, 4)])
        assert by_id(r, "FREE")["rank"] == 1
        assert by_id(r, "FREE")["final_score"] == 100.0

    def test_tc06_numeric_strings_are_accepted_and_converted(self):
        r = rank_recovery_options([opt("S1", "100", "2"), opt("S2", "200", "1")])
        assert by_id(r, "S1")["estimated_cost"] == 100.0
        assert by_id(r, "S1")["ranking_status"] == "ranked"

    def test_tc07_scores_are_rounded_to_two_decimals(self):
        r = rank_recovery_options([opt("A", 0, 0), opt("B", 3, 3), opt("C", 1, 1)])
        c = by_id(r, "C")
        assert c["cost_score"] == round(c["cost_score"], 2) == 66.67

    def test_tc08_scores_always_within_0_100(self):
        opts = [opt(f"O{i}", i * 137 % 1000, i * 7 % 50) for i in range(1, 40)]
        for item in rank_recovery_options(opts):
            for k in ("cost_score", "delay_score", "final_score"):
                assert 0.0 <= item[k] <= 100.0


# --------------------------------------------------------------------------
# B. Weights
# --------------------------------------------------------------------------
class TestWeights:
    def test_tc09_default_weights_are_50_50(self):
        assert DEFAULT_WEIGHTS == {"cost": 0.5, "delay": 0.5}

    def test_tc10_cost_only_weight_picks_cheapest(self, three_options):
        r = rank_recovery_options(three_options, {"cost": 1.0, "delay": 0.0})
        assert by_id(r, "PRI-01")["rank"] == 1

    def test_tc11_delay_only_weight_picks_fastest(self, three_options):
        r = rank_recovery_options(three_options, {"cost": 0.0, "delay": 1.0})
        assert by_id(r, "EXP-01")["rank"] == 1

    def test_tc12_custom_weights_change_winner(self, three_options):
        default = rank_recovery_options(three_options)
        heavy_cost = rank_recovery_options(three_options, {"cost": 0.9, "delay": 0.1})
        assert by_id(default, "ALT-01")["rank"] == 1
        assert by_id(heavy_cost, "PRI-01")["rank"] == 1

    @pytest.mark.parametrize(
        "bad",
        [
            {"cost": 0.7, "delay": 0.2},      # sums to 0.9
            {"cost": 0.6, "delay": 0.6},      # sums to 1.2
            {"cost": -0.5, "delay": 1.5},     # negative
            {"cost": 1.5, "delay": -0.5},
            {"cost": 0.5},                    # missing key
            {"cost": 0.5, "delay": 0.5, "sla": 0.0},  # extra key
            {},                               # empty
            {"cost": float("nan"), "delay": 0.5},
            {"cost": float("inf"), "delay": 0.0},
        ],
    )
    def test_tc13_invalid_weights_raise_value_error(self, three_options, bad):
        with pytest.raises(ValueError):
            rank_recovery_options(three_options, bad)

    def test_tc14_weight_sum_tolerance_accepts_float_noise(self, three_options):
        # 0.1 + 0.2 + ... style float noise must not be rejected.
        r = rank_recovery_options(three_options, {"cost": 0.1 + 0.2, "delay": 0.7})
        assert r  # no exception

    def test_tc15_weights_not_mutated(self, three_options):
        w = {"cost": 0.3, "delay": 0.7}
        before = dict(w)
        rank_recovery_options(three_options, w)
        assert w == before
        assert DEFAULT_WEIGHTS == {"cost": 0.5, "delay": 0.5}

    def test_tc16_invalid_weights_rejected_even_when_no_options(self):
        with pytest.raises(ValueError):
            rank_recovery_options([], {"cost": 0.9, "delay": 0.9})

    def test_tc17_non_numeric_weight_raises_value_error(self, three_options):
        """Weights that cannot be converted should fail with a clear ValueError."""
        with pytest.raises(ValueError):
            rank_recovery_options(three_options, {"cost": "abc", "delay": 0.5})

    @pytest.mark.xfail(
        strict=True,
        raises=TypeError,
        reason="DEFECT DEF-01: _validate_weights() calls float(None) and leaks a "
        "TypeError instead of ValueError. Remove this marker once fixed.",
    )
    def test_tc18_none_weight_value_raises_value_error(self, three_options):
        """None as a weight value should be reported as ValueError (API-friendly)."""
        with pytest.raises(ValueError):
            rank_recovery_options(three_options, {"cost": None, "delay": 0.5})


# --------------------------------------------------------------------------
# C. Feasibility gate
# --------------------------------------------------------------------------
class TestFeasibility:
    @pytest.mark.parametrize("status", ["FEASIBLE", "feasible", " Feasible ", "PASS", "valid"])
    def test_tc19_feasible_status_variants_are_ranked(self, status):
        r = rank_recovery_options([opt("A", 1, 1, status=status)])
        assert r[0]["rank"] == 1
        assert r[0]["feasibility_status"] == "FEASIBLE"

    @pytest.mark.parametrize("status", ["INFEASIBLE", "infeasible", "FAIL", "invalid"])
    def test_tc20_infeasible_status_variants_never_ranked(self, status):
        r = rank_recovery_options([opt("A", 1, 1, status=status)])
        assert r[0]["rank"] is None
        assert r[0]["recommended"] is False
        assert r[0]["feasibility_status"] == "INFEASIBLE"
        assert r[0]["ranking_status"] == "not_ranked"
        assert "INFEASIBLE" in r[0]["ranking_rationale"]

    @pytest.mark.parametrize("status", ["", "MAYBE", "PENDING", None, 123])
    def test_tc21_unknown_status_is_unverified_not_feasible(self, status):
        r = rank_recovery_options([opt("A", 1, 1, status=status)])
        assert r[0]["rank"] is None
        assert r[0]["feasibility_status"] == "UNVERIFIED"
        assert r[0]["ranking_status"] == "awaiting_feasibility"

    def test_tc22_is_feasible_boolean_true_and_false(self):
        good = {"option_id": "G", "is_feasible": True, "estimated_cost": 1, "delivery_delay_hours": 1}
        bad = {"option_id": "B", "is_feasible": False, "estimated_cost": 1, "delivery_delay_hours": 1}
        r = rank_recovery_options([good, bad])
        assert by_id(r, "G")["rank"] == 1
        assert by_id(r, "B")["rank"] is None

    def test_tc23_is_feasible_takes_precedence_over_status(self):
        o = opt("X", 1, 1, status="FEASIBLE", is_feasible=False)
        assert rank_recovery_options([o])[0]["rank"] is None
        o = opt("Y", 1, 1, status="INFEASIBLE", is_feasible=True)
        assert rank_recovery_options([o])[0]["rank"] == 1

    def test_tc24_truthy_non_bool_is_feasible_is_ignored(self):
        """'true' (string) must not count as feasible; falls back to status."""
        o = {"option_id": "S", "is_feasible": "true", "estimated_cost": 1, "delivery_delay_hours": 1}
        assert rank_recovery_options([o])[0]["rank"] is None

    def test_tc25_infeasible_option_does_not_distort_other_scores(self, three_options):
        """A very cheap infeasible option must not change min/max used for normalization."""
        base = rank_recovery_options(three_options)
        with_bad = rank_recovery_options(three_options + [opt("BAD", 1, 0, status="INFEASIBLE")])
        for oid in ("ALT-01", "EXP-01", "PRI-01"):
            assert by_id(base, oid)["final_score"] == by_id(with_bad, oid)["final_score"]

    def test_tc26_infeasible_option_keeps_reason_codes_visible(self):
        o = opt("BAD", 1, 1, status="INFEASIBLE", reason_codes=["SUPPLIER_CAPACITY_EXCEEDED", "LEAD_TIME"])
        r = rank_recovery_options([o])
        assert r[0]["reason_codes"] == ["SUPPLIER_CAPACITY_EXCEEDED", "LEAD_TIME"]

    def test_tc27_all_infeasible_returns_no_recommendation(self):
        r = compare_recovery_options([opt("A", 1, 1, status="FAIL"), opt("B", 2, 2, status="FAIL")])
        assert r["ranked_option_count"] == 0
        assert r["recommended_option_id"] is None
        assert r["message"].startswith("No option")
        assert len(r["options"]) == 2


# --------------------------------------------------------------------------
# D. Incomplete / invalid metric data
# --------------------------------------------------------------------------
class TestInvalidMetrics:
    @pytest.mark.parametrize(
        "cost,delay",
        [
            (None, 1),
            (1, None),
            ("abc", 1),
            (1, "n/a"),
            (-1, 1),
            (1, -0.5),
            (float("nan"), 1),
            (1, float("inf")),
            (True, 1),      # booleans are not valid numbers
            (1, False),
            ([], 1),
        ],
    )
    def test_tc28_bad_metric_values_are_insufficient_data(self, cost, delay):
        r = rank_recovery_options([opt("BAD", cost, delay), opt("OK", 5, 5)])
        bad = by_id(r, "BAD")
        assert bad["rank"] is None
        assert bad["recommended"] is False
        assert bad["ranking_status"] == "insufficient_data"
        assert bad["ranking_rationale"].startswith("Not ranked:")
        assert by_id(r, "OK")["rank"] == 1

    def test_tc29_missing_keys_are_treated_as_missing_data(self):
        r = rank_recovery_options([{"option_id": "M", "feasibility_status": "FEASIBLE"}])
        assert r[0]["ranking_status"] == "insufficient_data"

    def test_tc30_incomplete_option_excluded_from_normalization(self):
        base = rank_recovery_options([opt("A", 10, 1), opt("B", 20, 2)])
        mixed = rank_recovery_options([opt("A", 10, 1), opt("B", 20, 2), opt("M", None, 0)])
        assert by_id(base, "A")["final_score"] == by_id(mixed, "A")["final_score"]

    def test_tc31_all_incomplete_returns_unranked_list(self):
        r = compare_recovery_options([opt("A", None, 1), opt("B", 1, None)])
        assert r["recommended_option_id"] is None
        assert r["ranked_option_count"] == 0

    def test_tc32_infeasible_option_with_garbage_metrics_does_not_raise(self):
        r = rank_recovery_options([opt("X", "garbage", None, status="INFEASIBLE")])
        assert r[0]["rank"] is None
        assert r[0]["ranking_status"] == "not_ranked"


# --------------------------------------------------------------------------
# E. Ordering, ties, determinism
# --------------------------------------------------------------------------
class TestOrderingAndTies:
    def test_tc33_ranks_are_consecutive_starting_at_1(self, three_options):
        ranks = sorted(x["rank"] for x in rank_recovery_options(three_options))
        assert ranks == [1, 2, 3]

    def test_tc34_only_rank_1_is_recommended(self, three_options):
        r = rank_recovery_options(three_options)
        assert [x["option_id"] for x in r if x["recommended"]] == ["ALT-01"]

    def test_tc35_rank_order_follows_descending_final_score(self, three_options):
        r = sorted(rank_recovery_options(three_options), key=lambda x: x["rank"])
        scores = [x["final_score"] for x in r]
        assert scores == sorted(scores, reverse=True)

    def test_tc36_tie_on_score_broken_by_lower_cost(self, three_options):
        # EXP-01 and PRI-01 both score 50.0 -> cheaper PRI-01 must outrank EXP-01.
        r = rank_recovery_options(three_options)
        assert by_id(r, "PRI-01")["rank"] == 2
        assert by_id(r, "EXP-01")["rank"] == 3

    def test_tc37_tie_on_score_and_cost_broken_by_lower_delay(self):
        # Equal cost -> cost scores both 100; delays differ so scores differ,
        # so build a true tie with weights favouring cost only.
        r = rank_recovery_options(
            [opt("SLOW", 100, 9), opt("FAST", 100, 1)],
            {"cost": 1.0, "delay": 0.0},
        )
        assert by_id(r, "FAST")["rank"] == 1

    def test_tc38_full_tie_broken_by_option_id(self):
        r = rank_recovery_options([opt("C", 1, 1), opt("A", 1, 1), opt("B", 1, 1)])
        assert [by_id(r, i)["rank"] for i in "ABC"] == [1, 2, 3]

    def test_tc39_result_independent_of_input_order(self, three_options):
        forward = {x["option_id"]: x["rank"] for x in rank_recovery_options(three_options)}
        backward = {x["option_id"]: x["rank"] for x in rank_recovery_options(list(reversed(three_options)))}
        assert forward == backward

    def test_tc40_output_preserves_original_input_order(self, three_options):
        r = rank_recovery_options(three_options)
        assert [x["option_id"] for x in r] == ["ALT-01", "EXP-01", "PRI-01"]

    def test_tc41_repeated_calls_return_identical_results(self, three_options):
        assert rank_recovery_options(three_options) == rank_recovery_options(three_options)


# --------------------------------------------------------------------------
# F. Input handling / purity
# --------------------------------------------------------------------------
class TestInputHandling:
    def test_tc42_empty_input_returns_empty_list(self):
        assert rank_recovery_options([]) == []

    def test_tc43_empty_input_wrapper_message(self):
        r = compare_recovery_options([])
        assert r["options"] == []
        assert r["recommended_option_id"] is None
        assert r["ranked_option_count"] == 0

    def test_tc44_input_not_mutated(self, three_options):
        snapshot = copy.deepcopy(three_options)
        rank_recovery_options(three_options)
        assert three_options == snapshot

    def test_tc45_generator_input_is_supported(self, three_options):
        r = compare_recovery_options(o for o in three_options)
        assert r["ranked_option_count"] == 3

    def test_tc46_id_alias_used_when_option_id_missing(self):
        r = rank_recovery_options([{"id": "ALIAS", "feasibility_status": "FEASIBLE",
                                    "estimated_cost": 1, "delivery_delay_hours": 1}])
        assert r[0]["option_id"] == "ALIAS"

    def test_tc47_generated_id_when_none_supplied(self):
        r = rank_recovery_options([
            {"feasibility_status": "FEASIBLE", "estimated_cost": 1, "delivery_delay_hours": 1},
            {"feasibility_status": "FEASIBLE", "estimated_cost": 2, "delivery_delay_hours": 2},
        ])
        assert [x["option_id"] for x in r] == ["option-1", "option-2"]

    def test_tc48_numeric_option_id_converted_to_string(self):
        r = rank_recovery_options([opt(42, 1, 1)])
        assert r[0]["option_id"] == "42"

    def test_tc49_missing_action_type_defaults_to_unspecified(self):
        o = {"option_id": "A", "feasibility_status": "FEASIBLE",
             "estimated_cost": 1, "delivery_delay_hours": 1}
        assert rank_recovery_options([o])[0]["action_type"] == "unspecified"

    def test_tc50_reason_codes_default_to_empty_list_and_are_copied(self):
        codes = ["X"]
        r = rank_recovery_options([opt("A", 1, 1, reason_codes=codes), opt("B", 2, 2, reason_codes=None)])
        assert by_id(r, "B")["reason_codes"] == []
        by_id(r, "A")["reason_codes"].append("Y")
        assert codes == ["X"]

    def test_tc51_duplicate_option_ids_do_not_crash_and_get_distinct_ranks(self):
        r = rank_recovery_options([opt("DUP", 1, 1), opt("DUP", 2, 2)])
        assert sorted(x["rank"] for x in r) == [1, 2]

    def test_tc52_large_input_is_ranked_quickly_and_consistently(self):
        opts = [opt(f"O{i:04d}", (i * 31) % 997 + 1, (i * 17) % 89 + 1) for i in range(5000)]
        r = rank_recovery_options(opts)
        assert sorted(x["rank"] for x in r) == list(range(1, 5001))
        assert sum(1 for x in r if x["recommended"]) == 1


# --------------------------------------------------------------------------
# G. Output contract & rationale
# --------------------------------------------------------------------------
class TestOutputContract:
    EXPECTED_KEYS = {
        "option_id", "action_type", "feasibility_status", "estimated_cost",
        "delivery_delay_hours", "reason_codes", "rank", "cost_score",
        "delay_score", "final_score", "ranking_status", "ranking_rationale",
        "recommended",
    }

    def test_tc53_every_result_has_the_documented_fields_and_no_private_keys(self, three_options):
        bad = opt("BAD", None, None, status="INFEASIBLE")
        for item in rank_recovery_options(three_options + [bad]):
            assert set(item) == self.EXPECTED_KEYS
            assert not any(k.startswith("_") for k in item)

    def test_tc54_rationale_mentions_scores_and_weights(self, three_options):
        text = by_id(rank_recovery_options(three_options), "ALT-01")["ranking_rationale"]
        assert "50.00/100" in text and "75.00/100" in text and "62.50/100" in text
        assert "50%" in text

    def test_tc55_rationale_reflects_custom_weights(self, three_options):
        text = by_id(rank_recovery_options(three_options, {"cost": 0.2, "delay": 0.8}),
                     "ALT-01")["ranking_rationale"]
        assert "20%" in text and "80%" in text

    def test_tc56_wrapper_metadata(self, three_options):
        r = compare_recovery_options(three_options)
        assert r["ranking_method"] == "min_max_weighted_cost_delay"
        assert r["weights"] == {"cost": 0.5, "delay": 0.5}
        assert r["ranked_option_count"] == 3
        assert r["recommended_option_id"] == "ALT-01"
        assert r["message"] == "Ranked feasible options are available."
        assert len(r["options"]) == 3

    def test_tc57_wrapper_counts_only_ranked_options(self, three_options):
        r = compare_recovery_options(three_options + [opt("BAD", 1, 1, status="FAIL"),
                                                      opt("NA", None, 1)])
        assert r["ranked_option_count"] == 3
        assert len(r["options"]) == 5

    def test_tc58_wrapper_echoes_custom_weights(self, three_options):
        r = compare_recovery_options(three_options, {"cost": 0.25, "delay": 0.75})
        assert r["weights"] == {"cost": 0.25, "delay": 0.75}

    def test_tc59_wrapper_propagates_invalid_weights(self, three_options):
        with pytest.raises(ValueError):
            compare_recovery_options(three_options, {"cost": 2, "delay": 2})

    def test_tc60_sample_json_file_produces_a_recommendation(self):
        import json
        import pathlib

        path = pathlib.Path(__file__).resolve().parents[3] / "sample_recovery_options.json"
        data = json.loads(path.read_text())
        r = compare_recovery_options(data["options"], data.get("weights"))
        assert r["recommended_option_id"] is not None
        assert r["ranked_option_count"] >= 1
        assert all(math.isfinite(x["final_score"]) for x in r["options"] if x["rank"])
