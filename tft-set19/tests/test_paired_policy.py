import json
from copy import deepcopy

import pytest

from tft_set19.paired_policy import choose, features, fit


AHRI = "DA_19_Ahri"
KARTHUS = "DA_Karthus19"
TARIC = "DA_Taric19"


def player_view():
    return {
        "hp": 19, "gold": 10, "level": 7, "xp": 20, "xp_to_next": 40,
        "xp_purchase_cost": 4, "xp_purchase_amount": 4, "bench_free": 1,
        "streak": {"type": "loss", "length": 2},
        "board": [{"champion": c, "star": 1} for c in (AHRI, TARIC)],
        "owned_copies": {AHRI: 2, TARIC: 1},
        "shop_slots": [{"champion": None}, {"champion": KARTHUS, "price": 4,
                       "affordable": True, "buyable": True}],
        "legal_actions": [{"type": "hold"}, {"type": "buy", "champion": KARTHUS}],
    }


def record(x, start, seed, outcomes, reference="continue"):
    return {"x": [x], "start": start, "seed": seed, "reference": reference, "outcomes": outcomes}


def test_features_use_current_public_state_and_known_opening_only():
    obs = player_view()
    base = features(obs)
    assert json.loads(json.dumps(base, allow_nan=False)) == base
    assert base == features({**obs, "family": "unknown", "seed": 999, "next_opponent": 7,
                             "pool": {}, "next_shop": [], "future_rewards": [2]})
    for changed in (
        {"hp": 20}, {"gold": 12}, {"xp": 21}, {"level": 8}, {"bench_free": 0},
        {"owned_copies": {AHRI: 3, TARIC: 1}}, {"legal_actions": [{"type": "hold"}]},
        {"board": [{"champion": AHRI, "star": 2}, {"champion": TARIC, "star": 1}]},
        {"board": [{"champion": AHRI, "star": 1}, {"champion": TARIC, "star": 2}]},
        {"shop_slots": [{**obs["shop_slots"][1], "price": 5}]},
        {"shop_slots": [{**obs["shop_slots"][1], "buyable": False}]},
    ):
        assert features({**obs, **changed}) != base
    affordable = deepcopy(obs)
    affordable["shop_slots"][1]["buyable"] = False
    unaffordable = deepcopy(affordable)
    unaffordable["shop_slots"][1]["affordable"] = False
    assert features(affordable) != features(unaffordable)
    history = features(obs, ("switch_now", KARTHUS))
    assert history != base and len(history) == len(base)
    assert history != features(obs, ("keep_now", KARTHUS))
    assert history != features(obs, ("switch_now", AHRI))
    assert history != features({**obs, "legal_actions": [{"type": "hold"}]}, ("switch_now", KARTHUS))
    assert features({**obs, "xp_to_next": None, "level": 10, "xp": 0})


@pytest.mark.parametrize("variant", ["fixed", "knn", "guarded"])
def test_empty_training_and_unavailable_arms_use_actual_feasible_reference(variant):
    options = ["keep_free", "keep_now"]
    assert choose(fit([], "switch_now", variant), [0], options, "keep_now") == "keep_now"
    rows = [record(0, "a", 8, {"switch_now": 0, "switch_free": 1}, reference="switch_now")]
    model = fit(rows, "switch_now", variant)
    assert choose(model, [0], options, "keep_now") == "keep_now"
    with pytest.raises(ValueError, match="feasible"):
        choose(model, [0], options, "switch_now")


def test_actual_reference_paired_gains_drive_choice_and_zero_gain_uses_reference():
    rows = [
        record(0, "a", 6, {"keep_now": 0, "keep_free": 1}, "keep_now"),
        record(1, "b", 7, {"switch_now": 1, "keep_free": 1}, "switch_now"),
    ]
    options = ["keep_free", "keep_now"]
    assert choose(fit(rows, "switch_now", "fixed"), [0], options, "keep_now") == "keep_now"
    assert choose(fit(rows, "switch_now", "knn"), [0], options, "keep_now") == "keep_free"
    rows[0]["outcomes"]["keep_now"] = 1
    assert choose(fit(rows, "switch_now", "knn"), [0], options, "keep_now") == "keep_now"


def test_knn_equally_weights_distinct_contexts_and_deterministically_breaks_distance_ties():
    # At x=0, two moderately distant wins outweigh twenty losses at the same
    # visible opening. Of the equally distant -2 / +2, -2 sorts first.
    rows = [record(0, "a", i, {"continue": 1, "roll": 0}) for i in range(20)]
    rows.extend(record(x, "b", 22, {"continue": 0, "roll": 1}) for x in (1, -2))
    rows.append(record(2, "c", 23, {"continue": 1, "roll": 0}))
    model = fit(rows, "continue", "knn")
    assert model == fit(reversed(rows), "continue", "knn")
    assert json.loads(json.dumps(model)) == model
    assert choose(model, [0], ["continue", "roll"], "continue") == "roll"


def test_arm_specific_neighbors_skip_missing_evidence_and_positive_ties_use_feasible_order():
    rows = [record(x, "a", 2, {"continue": 1}) for x in (0, 1, 2)]
    rows.append(record(3, "a", 3, {"continue": 0, "roll": 1, "pivot": 1}))
    model = fit(rows, "continue", "knn")
    assert choose(model, [0], ["pivot", "roll", "continue"], "continue") == "pivot"
    assert choose(model, [0], ["continue", "roll", "pivot"], "continue") == "roll"


def test_guard_requires_net_support_from_two_distinct_starts_in_selected_neighbors():
    options = ["continue", "roll"]
    rows = [record(x, "a", x, {"continue": 0, "roll": 1}) for x in (1, 2, 3)]
    rows.append(record(4, "far", 7, {"continue": 0, "roll": 1}))
    assert choose(fit(rows, "continue", "guarded"), [0], options, "continue") == "continue"
    rows.append(record(2, "b", 1, {"continue": 0, "roll": 1}))
    assert choose(fit(rows, "continue", "guarded"), [0], options, "continue") == "roll"
    rows.append(record(3, "b", 2, {"continue": 1, "roll": 0}))
    assert choose(fit(rows, "continue", "guarded"), [0], options, "continue") == "continue"


def test_guard_cutoff_strictly_excludes_exactly_eight_percentage_points():
    rows = [record(0, "ab"[i % 2], i, {"continue": 0, "roll": int(i < 2)}) for i in range(25)]
    options = ["continue", "roll"]
    assert choose(fit(rows, "continue", "guarded"), [0], options, "continue") == "continue"
    rows.pop()
    assert choose(fit(rows, "continue", "guarded"), [0], options, "continue") == "roll"
