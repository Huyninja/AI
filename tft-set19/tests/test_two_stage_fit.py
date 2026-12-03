import json
from copy import deepcopy

import pytest

from tft_set19.coach_lab import PLANS
from tft_set19.starts import SITUATIONS
from tft_set19.two_stage_fit import fold, plan_folds


def development(positive_folds):
    rows = []
    for f, situation in enumerate(SITUATIONS):
        plans = PLANS if f % 2 else PLANS[:3]
        ref = "switch_now" if "switch_now" in plans else "keep_now"
        for seed in (34000, 34001):
            alternatives = [p for p in plans if p != ref]
            mix = [ref, alternatives[(seed - 34000) % len(alternatives)]]
            outcomes = {p: int(f in positive_folds and p == "keep_free") for p in plans}
            checks = {p: {"opening": p, "status": "reached", "x": [f, PLANS.index(p), seed - 34000],
                          "reference": "continue", "outcomes": {"continue": outcomes[p], "keep_roll": 1}}
                      for p in mix}
            if seed == 34001:
                checks[mix[1]] = {"opening": mix[1], "status": "eliminated"}
            rows.append({"start": f"dev{f}", "family": f"low-hp-{situation}", "seed": seed, "x": [0],
                         "choices": {p: "carry" for p in plans}, "reference": ref, "outcomes": outcomes,
                         "v1": "keep_later", "mix": mix, "checks": checks})
    return rows


def test_group_assignment_uses_economy_and_situation_order_and_rejects_unknown_families():
    assert [fold("low-hp-" + s) for s in SITUATIONS] == [0, 1, 2, 3]
    assert [fold("mid-" + s) for s in SITUATIONS] == [1, 2, 3, 0]
    assert [fold("healthy-" + s) for s in SITUATIONS] == [2, 3, 0, 1]
    with pytest.raises(ValueError, match="family"):
        fold("unknown")


def test_nested_selection_and_full_refit_keep_training_outcomes_outside_each_outer_fold():
    rows = development({0, 1})
    opening, continuation, oof, outer, d = plan_folds(rows)
    # Both supportive starts lie in separate folds. Ordinary KNN can use a
    # single other start in the full selection, while the guard requires two.
    assert opening["variant"] == d["full_selection"]["chosen"] == "knn"
    assert d["full_selection"]["survived"] == {"fixed": 0, "guarded": 0, "knn": 4}
    assert d["folds"]["0"]["inner_selection"]["chosen"] == "fixed"
    assert d["folds"]["1"]["inner_selection"]["chosen"] == "fixed"
    assert d["grouped_oof"]["survived"] == {"learned": 0, "fixed": 0, "v1": 0}
    for row in rows:
        f = fold(row["family"])
        if f in (0, 1):
            assert oof[row["start"], row["seed"]] == row["reference"]
        assert row["family"] not in d["folds"][str(f)]["training_families"]
        assert row["family"] in d["folds"][str(f)]["validation_families"]
    assert continuation["variant"] == "guarded" and {r["x"][0] for r in continuation["contexts"]} == set(range(4))
    for held in range(4):
        assert outer[held]["variant"] == "guarded"
        assert {r["x"][0] for r in outer[held]["contexts"]} == set(range(4)) - {held}
    assert d == json.loads(json.dumps(d, allow_nan=False))
    assert d["counts"]["wholly_tied_starts"] == d["counts"]["discriminating_starts"] == 2
    assert plan_folds(reversed(rows)) == (opening, continuation, oof, outer, d)


def test_guarded_wins_tie_against_knn_and_counts_reached_training_mix_only():
    rows = development(set(range(4)))
    _, _, oof, _, d = plan_folds(rows)
    assert d["full_selection"] == {"chosen": "guarded", "survived": {"fixed": 0, "guarded": 8, "knn": 8}, "cases": 8}
    assert set(oof.values()) == {"keep_free"}
    assert d["grouped_oof"]["opening_changes"]["fixed"] == {"changed": 8, "helped": 8, "harmed": 0, "tied": 0}
    counts = d["counts"]
    assert {k: counts[k] for k in ("cases", "checkpoint_attempts", "reached_fit_checkpoints",
                                    "distinct_opening_observations", "canonical_continuation_rollouts",
                                    "full_opening_rollouts")} == {
        "cases": 8, "checkpoint_attempts": 16, "reached_fit_checkpoints": 12,
        "distinct_opening_observations": 1, "canonical_continuation_rollouts": 24, "full_opening_rollouts": 36}
    assert counts["checkpoint_statuses"] == {"reached": 12, "eliminated": 4}
    for val in d["folds"].values():
        assert val["training_reached_checkpoints"] == 9


def test_aggregate_start_tie_and_within_seed_disagreement_are_separate():
    rows = development(set())
    for row in rows[:2]:
        for name in row["outcomes"]:
            row["outcomes"][name] = int((name == "keep_free") == (row["seed"] == 34000))
        for p, cp in row["checks"].items():
            if cp["status"] == "reached":
                cp["outcomes"]["continue"] = row["outcomes"][p]
    _, _, _, _, d = plan_folds(rows)
    start = d["per_start"]["dev0"]
    assert start["discriminating_cases"] == 2 and not start["wholly_tied"]
    assert start["aggregate_survival_tied"] and set(start["plan_survived"].values()) == {1}
    assert d["counts"]["aggregate_tied_starts"] == 4 and d["counts"]["wholly_tied_starts"] == 3


def test_bad_mixture_or_incomplete_folds_fail_before_fitting():
    rows = development(set())
    with pytest.raises(ValueError, match="four family folds"):
        plan_folds(rows[:-2])
    invalid = deepcopy(rows)
    invalid[0]["mix"].reverse()
    with pytest.raises(ValueError, match="mixture"):
        plan_folds(invalid)
    first = rows[0]
    first["checks"][first["reference"]]["outcomes"]["continue"] = 1
    with pytest.raises(ValueError, match="continue"):
        plan_folds(rows)
