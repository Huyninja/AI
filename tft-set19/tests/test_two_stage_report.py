import json

import pytest

from tft_set19.two_stage_report import ARMS, render, summarize


def case(start, seed, family, kind, two_stage, fixed, opening, *, reached=False, changed=False, action=False):
    alive = {arm: 0 for arm in ARMS}
    alive.update(two_stage=two_stage, fixed=fixed, opening=opening)
    arms = {arm: {"alive": win, "hp": 12 * win, "gold": seed,
                  "placement": None if win else (8 if seed == 0 else 7)} for arm, win in alive.items()}
    return {"start": start, "seed": seed, "family": family, "kind": kind, "arms": arms,
            "reached": reached, "changed": changed, "first_action_changed": action}


def test_paired_counts_placement_and_conditional_denominators():
    rows = [
        case("a", 0, "fast", "new", 1, 0, 0, reached=True, changed=True, action=True),
        case("a", 1, "fast", "new", 0, 1, 0, reached=True, changed=True),
        case("b", 0, "slow", "shared", 0, 0, 0),
        case("b", 1, "slow", "shared", 1, 0, 1, reached=True),
    ]
    report = summarize(rows)
    assert report == json.loads(json.dumps(report, allow_nan=False))
    overall = report["overall"]
    assert (overall["reached"], overall["changed"], overall["first_action_changed"]) == (3, 2, 1)
    s = overall["arms"]["two_stage"]
    assert s == {"survived": 2, "cases": 4, "survival_rate": 0.5, "mean_hp": 6.0,
                 "mean_gold": 0.5, "placement_missing": 2, "placement_counts": {"7": 1, "8": 1},
                 "mean_observed_placement": 7.5}
    paired = overall["paired"]["fixed"]
    assert paired["survival_gain"] == .25
    assert paired["cases"] == {"two_stage_favored": 2, "other_favored": 1, "tied": 1}
    assert paired["starts"] == {"two_stage_favored": 1, "other_favored": 0, "tied": 1}
    assert report["conditional"]["reached"]["arms"]["fixed"]["cases"] == 3
    assert report["conditional"]["changed"]["arms"]["fixed"]["survival_rate"] == .5
    assert report["by_kind"]["shared"]["cases"] == 2
    assert report["by_family"]["fast"]["paired"]["fixed"]["starts"]["tied"] == 1
    markdown = render(json.loads(json.dumps(report)))
    for phrase in ("95% interval", "Observed place × count", "7 × 1, 8 × 1", "5-1 · reached",
                   "5-1 · changed", "Kind · shared", "Family · fast", "2 / 1 / 1"):
        assert phrase in markdown


def test_bootstrap_stratifies_by_family_and_preserves_whole_starts():
    # Both families have the same kind, unequal starting counts, and distinct
    # gains. Resampling by kind changes the family mix. Resampling individual
    # cases within the slow family splits the two seeds of a start.
    rows = [case("a", 0, "fast", "same", 1, 0, 0), case("a", 1, "fast", "same", 1, 0, 0)]
    for start in ("b", "c"):
        rows.extend([case(start, 0, "slow", "same", 1, 0, 0),
                     case(start, 1, "slow", "same", 0, 1, 1)])
    report = summarize(rows)
    boot = report["bootstrap"]
    assert (boot["draws"], boot["seed"], boot["stratify_by"], boot["unit"]) == (10000, 5101, "family", "start")
    assert boot["intervals"] == {"fixed": [1/3, 1/3], "opening": [1/3, 1/3]}
    assert report["promote"] is True
    assert "criterion was **met**" in render(report)


def test_positive_point_estimate_needs_strictly_positive_bounds_against_both_references():
    rows = [case("a", 1, "one", "same", 1, 0, 0), case("b", 1, "one", "same", 1, 0, 1)]
    report = summarize(rows)
    assert report["overall"]["paired"]["opening"]["survival_gain"] == .5
    assert report["bootstrap"]["intervals"] == {"fixed": [1.0, 1.0], "opening": [0.0, 1.0]}
    assert report["promote"] is False
    assert "criterion was **unmet**" in render(report)
    assert report["conditional"]["changed"]["arms"]["opening"]["survival_rate"] is None
    assert report["overall"]["arms"]["opening"]["mean_observed_placement"] == 7
    assert report["overall"]["arms"]["two_stage"]["mean_observed_placement"] is None
    assert summarize(reversed(rows)) == report


def test_invalid_pairing_fails_before_summary():
    row = case("a", 1, "family", "kind", 1, 1, 1)
    with pytest.raises(ValueError, match="duplicate"):
        summarize([row, row])
    with pytest.raises(ValueError, match="within start"):
        summarize([row, {**row, "seed": 2, "family": "other"}])
    with pytest.raises(ValueError, match="at least one"):
        summarize([])
    del row["arms"]["v1"]
    with pytest.raises(ValueError, match="v1"):
        summarize([row])
