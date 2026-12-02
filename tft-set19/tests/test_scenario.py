"""Whole-scenario validation, variants and command-line edits."""

import pytest

from tft_set19.scenario import ScenarioError, load_scenario

from .conftest import AHRI, MIDGAME, SYNDRA, TIBBERS_ID, base_raw, make, midgame_raw


def errors_of(raw):
    with pytest.raises(ScenarioError) as e:
        make(raw)
    return "\n".join(e.value.issues)


def test_shipped_scenarios_are_valid():
    sc = load_scenario(MIDGAME)
    assert [b.name for b in sc.branches] == ["A_roll7_ahri", "B_save_lvl8_ahri", "C_roll7_syndra"]
    assert sc.level == 7 and sc.xp == 52 and sc.gold == 40
    assert sc.owned_copies(AHRI) == 2 and sc.owned_copies(SYNDRA) == 2
    assert sc.pool_remaining(AHRI) == 8 and sc.pool_remaining(SYNDRA) == 16
    assert {b.min_gold_reserve for b in sc.branches} == {10}
    assert sc.warnings == []
    contested = load_scenario(MIDGAME, variant="ahri_contested")
    assert contested.opponents_held == {AHRI: 3} and contested.pool_remaining(AHRI) == 5
    assert contested.pool_remaining(SYNDRA) == 16


def test_unknown_ids_and_display_names_are_rejected():
    raw = base_raw()
    raw["branches"][0]["target"]["champion"] = "Ahri"
    assert "did you mean DA_19_Ahri" in errors_of(raw)


def test_unavailable_locked_target():
    raw = base_raw()
    raw["branches"][0]["target"]["champion"] = "DA_Vayne19"
    assert "unavailable" in errors_of(raw)


def test_insufficient_gold():
    raw = base_raw(gold=3)
    assert "insufficient gold" in errors_of(raw)


def test_impossible_inventories():
    raw = base_raw(holdings=[{"champion": AHRI, "star": 3, "count": 1}, {"champion": AHRI, "count": 2}])
    raw["branches"][0]["target"]["champion"] = SYNDRA
    assert "accounts for 11 copies" in errors_of(raw)
    raw = base_raw(holdings=[{"champion": SYNDRA, "count": 8, "location": "board"}])
    assert "8 units on board at level 7" in errors_of(raw)
    raw = base_raw(holdings=[{"champion": SYNDRA, "count": 6}], bench_free_slots=5)
    assert "exceed bench capacity" in errors_of(raw)
    raw = base_raw(holdings=[{"champion": TIBBERS_ID, "count": 1}])
    assert "not unlocked" in errors_of(raw)
    raw = base_raw(xp=60)
    assert "impossible state" in errors_of(raw)
    raw = base_raw(holdings=[{"champion": SYNDRA, "star": 4}])
    assert "star must be 1, 2 or 3" in errors_of(raw)


def test_double_counted_reservations():
    raw = base_raw(holdings=[{"champion": AHRI, "count": 2}])
    raw["branches"][0]["target"]["owned_copies_goal"] = 3
    raw["lobby"] = {"opponents_held": {AHRI: 8}}
    raw["current_shop"] = {"offers": [AHRI]}
    assert "double-counted reservation: DA_19_Ahri accounts for 11" in errors_of(raw)
    raw = base_raw(unlocked=[TIBBERS_ID])
    raw["pending_guarantees"] = [TIBBERS_ID]
    raw["current_shop"] = {"offers": [None, None, None, None, TIBBERS_ID], "guaranteed": TIBBERS_ID}
    assert "double-counted" in errors_of(raw)
    raw = base_raw()
    raw["pending_guarantees"] = [TIBBERS_ID, TIBBERS_ID]
    assert "listed twice" in errors_of(raw)


def test_opponent_star_counts_convert_to_copies():
    raw = base_raw()
    raw["lobby"] = {"opponents_held": {AHRI: {"one_star": 1, "two_star": 2}}}
    sc = make(raw)
    assert sc.opponents_held[AHRI] == 7 and sc.pool_remaining(AHRI) == 3


def test_exhausted_target_is_a_warning_not_an_error():
    raw = base_raw()
    raw["lobby"] = {"opponents_held": {AHRI: 10}}
    sc = make(raw)
    assert any("exhausted" in w for w in sc.warnings)


def test_phase_zero_cannot_carry_round_start_events():
    raw = base_raw()
    raw["timeline"]["phases"][0]["income"] = 5
    assert "round-start fields" in errors_of(raw)


def test_command_line_edits_and_variants():
    sc = load_scenario(MIDGAME, edits={"add_opponents_held": {AHRI: 3}, "min_gold_reserve": 4, "gold": 50})
    assert sc.opponents_held[AHRI] == 3 and sc.gold == 50
    assert {b.min_gold_reserve for b in sc.branches} == {4}
    assert len(sc.edits) == 3
    sc = load_scenario(MIDGAME, variant="ahri_contested", edits={"add_opponents_held": {AHRI: 2}})
    assert sc.opponents_held[AHRI] == 5
    with pytest.raises(ScenarioError, match="unknown variant"):
        load_scenario(MIDGAME, variant="nope")


def test_mechanics_overrides_are_labelled_in_the_ruleset():
    raw = midgame_raw()
    raw["mechanics_overrides"] = {"refresh_cost": {"value": 3, "note": "what-if"}}
    sc = make(raw, rs=None)
    r = sc.ruleset.rule("refresh_cost")
    assert r.value == 3 and r.status == "scenario_override" and "what-if" in r.note
