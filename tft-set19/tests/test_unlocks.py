"""Tibbers quest end to end, guarantees, shared unlock stock and undocumented-rule handling."""

import random

import pytest

from tft_set19.coverage import plan_branch
from tft_set19.engine import RandomChooser, Session, UnresolvedRule, compile_branch
from tft_set19.scenario import ScenarioError

from .conftest import AHRI, ANNIE, SYNDRA, TIBBERS_ID, base_raw, make, tibbers_raw

JINX = "DA_Jinx19"
EVELYNN = "DA_Evelynn19"


def tib_session(raw, seed=0, branch=0):
    sc = make(raw)
    cp = compile_branch(sc, sc.branches[branch])
    return Session(cp, RandomChooser(random.Random(seed))), cp, sc


def test_locked_tibbers_is_never_offered():
    raw = base_raw(gold=500)
    raw["branches"][0]["target"] = {"champion": SYNDRA, "owned_copies_goal": 1}
    raw["lobby"] = {"opponents_held": {SYNDRA: 18}}
    s, cp, _ = tib_session(raw)
    s.gold = 10_000
    tib = cp.index[TIBBERS_ID]
    assert not s.is_elig[tib]
    for _ in range(300):
        s.generate_shop(paid=True)
        assert tib not in s.shop


def _no_autobuy(s):
    """Inspect raw offers: switch off the branch policy's automatic target purchase."""
    s._after_shop = lambda: None
    s.try_buy_target = lambda: None


def test_fielded_annie_unlocks_after_combat_once_with_rightmost_offer_at_price():
    raw = tibbers_raw()
    s, cp, sc = tib_session(raw)
    tib = cp.index[TIBBERS_ID]
    s.observe_current_shop()
    s.gold = 100
    for _ in range(20):  # planning: Annie is fielded but the quest is post-combat
        s.generate_shop(paid=True)
        assert tib not in s.shop and not s.pending
    s.combat(cp.phases[1])
    assert s.pending == [tib] and s.is_elig[tib]
    _no_autobuy(s)
    s.phase = 1
    s.round_start(cp.phases[1])  # free shop = the next roll
    assert s.shop[-1] == tib and s.pending == []
    gold = s.gold
    assert s.buy_slot(cp.slots - 1)
    assert gold - s.gold == 3 == sc.ruleset.champions[TIBBERS_ID].price
    s.combat(cp.phases[2])  # a second qualifying combat does not fire again
    assert s.pending == []
    assert [e for e in s.events if e[1] in ("unlock", "guarantee")] == [
        (0, "unlock", TIBBERS_ID),
        (1, "guarantee", TIBBERS_ID),
    ]
    assert s.conservation_errors() == []


def test_full_runs_buy_tibbers_from_the_guarantee():
    raw = tibbers_raw()
    sc = make(raw)
    for b in sc.branches:
        cp = compile_branch(sc, b)
        for seed in range(50):
            o = Session(cp, RandomChooser(random.Random(seed))).run()
            assert o.bought and o.hit_phase == 1 and o.spend_units == 3


def test_benched_annie_leaves_quest_pending():
    raw = tibbers_raw()
    raw["player"]["holdings"][0]["location"] = "bench"
    s, cp, _ = tib_session(raw)
    s.combat(cp.phases[1])
    assert s.pending == [] and TIBBERS_ID not in {cp.ids[c] for c in s.unlocked}
    o = Session(cp, RandomChooser(random.Random(1))).run()
    assert not o.bought and o.seen_offers == 0


def test_one_star_or_itemless_annie_does_not_qualify():
    for holding in ({"star": 1, "items": 1}, {"star": 2, "items": 0}):
        raw = tibbers_raw()
        raw["player"]["holdings"] = [dict({"champion": ANNIE, "location": "board"}, **holding)]
        s, cp, _ = tib_session(raw)
        s.combat(cp.phases[1])
        assert s.pending == []


def test_sold_out_guarantee_is_unresolved_unless_assumed():
    raw = tibbers_raw()
    raw["lobby"] = {"opponents_held": {TIBBERS_ID: 18}, "other_unlockers": {TIBBERS_ID: 2}}
    sc = make(raw)
    with pytest.raises(UnresolvedRule) as e:
        Session(compile_branch(sc, sc.branches[0]), RandomChooser(random.Random(0))).run()
    assert e.value.rule == "sold_out_guarantee"
    raw["assumptions"]["sold_out_guarantee"] = "drop"
    s, cp, _ = tib_session(raw)
    o = s.run()
    assert not o.bought and ("guarantee_dropped" in [e[1] for e in s.events])
    raw["assumptions"]["sold_out_guarantee"] = "keep_pending"
    s, cp, _ = tib_session(raw)
    s.run()
    assert s.pending == [cp.index[TIBBERS_ID]]


def test_players_eligible_for_the_same_unlock_share_one_stock():
    raw = base_raw(unlocked=[TIBBERS_ID])
    raw["branches"][0]["target"] = {"champion": TIBBERS_ID, "owned_copies_goal": 1}
    raw["lobby"] = {"opponents_held": {TIBBERS_ID: 6}, "other_unlockers": {TIBBERS_ID: 1}}
    sc = make(raw)
    assert sc.pool_remaining(TIBBERS_ID) == 18 - 6
    assert sc.unlockers(TIBBERS_ID) == 2
    cp = compile_branch(sc, sc.branches[0])
    assert cp.pool0[cp.index[TIBBERS_ID]] == 12
    # an opponent purchase during the timeline draws on the same stock
    raw["timeline"]["phases"].append({"label": "next", "income": 0, "opponent_purchases": {TIBBERS_ID: 5}})
    s, cp, _ = tib_session(raw)
    s.round_start(cp.phases[1])
    assert s.pool[cp.index[TIBBERS_ID]] == 7 and s.conservation_errors() == []
    raw2 = base_raw(unlocked=[TIBBERS_ID], holdings=[{"champion": TIBBERS_ID, "count": 2}])
    raw2["branches"][0]["target"] = {"champion": SYNDRA, "owned_copies_goal": 1}
    raw2["lobby"] = {"opponents_held": {TIBBERS_ID: 17}}
    with pytest.raises(ScenarioError, match="impossible inventory"):
        make(raw2)


def test_simultaneous_guarantees_need_an_assumption():
    raw = base_raw(gold=20)
    raw["pending_guarantees"] = [TIBBERS_ID, EVELYNN]
    raw["branches"][0]["plan"] = [{"phase": 0, "do": "roll", "max_rolls": 2}]
    sc = make(raw)
    assert any("pending guarantees" in w for w in sc.warnings)
    assert plan_branch(sc, sc.branches[0]).blocked
    with pytest.raises(UnresolvedRule):
        Session(compile_branch(sc, sc.branches[0]), RandomChooser(random.Random(0))).run()
    raw["assumptions"] = {"simultaneous_guarantees": "one_per_roll_in_listed_order"}
    s, cp, sc = tib_session(raw)
    _no_autobuy(s)
    s.generate_shop(paid=True)
    assert s.shop[-1] == cp.index[TIBBERS_ID]
    s.generate_shop(paid=True)
    assert s.shop[-1] == cp.index[EVELYNN] and s.pending == []


def test_resolved_unlock_event_grants_next_roll_rightmost():
    raw = base_raw(gold=20)
    raw["timeline"]["phases"].append({"label": "next", "income": 0, "free_shop": True, "resolved_unlocks": [JINX]})
    raw["branches"][0]["target"] = {"champion": JINX, "owned_copies_goal": 1}
    sc = make(raw)
    cp = compile_branch(sc, sc.branches[0], pass_decay="none")
    o = Session(cp, RandomChooser(random.Random(0))).run()
    assert o.bought and o.hit_phase == 1 and o.spend_units == 4


def test_unlocked_target_without_path_is_unavailable():
    raw = base_raw()
    raw["branches"][0]["target"] = {"champion": JINX, "owned_copies_goal": 1}
    with pytest.raises(ScenarioError, match="unavailable"):
        make(raw)


def test_pass_decay_curve_triggers_sensitivity_or_uses_assumption():
    raw = base_raw(unlocked=[JINX])
    sc = make(raw)
    plan = plan_branch(sc, sc.branches[0])
    assert [r.pass_decay for r in plan.runs] == ["none", "floor"]
    assert any("pass-decay" in n for n in plan.notes)
    raw["unlock_weight_multipliers"] = {JINX: 0.5}
    plan = plan_branch(make(raw), make(raw).branches[0])
    assert [r.pass_decay for r in plan.runs] == [None]
    raw.pop("unlock_weight_multipliers")
    raw["assumptions"] = {"pass_decay": "floor"}
    plan = plan_branch(make(raw), make(raw).branches[0])
    assert [r.pass_decay for r in plan.runs] == ["floor"]
    # a different tier is unaffected
    raw = base_raw(unlocked=[TIBBERS_ID])
    assert plan_branch(make(raw), make(raw).branches[0]).runs[0].pass_decay is None


def test_floor_bound_lowers_the_unlocked_rivals_weight():
    raw = base_raw(unlocked=[JINX])
    sc = make(raw)
    hi = compile_branch(sc, sc.branches[0], pass_decay="none", exact=True)
    lo = compile_branch(sc, sc.branches[0], pass_decay="floor", exact=True)
    j = hi.index[JINX]
    assert hi.mult0[j] == 1 and str(lo.mult0[j]) == "1/5"


def test_competition_reduction_is_explained_or_assumed():
    raw = base_raw(unlocked=[JINX], holdings=[{"champion": JINX, "star": 1, "count": 3}], bench_free_slots=5)
    raw["branches"][0]["target"] = {"champion": JINX, "owned_copies_goal": 4}
    plan = plan_branch(make(raw), make(raw).branches[0])
    assert any("competition reduction" in n for n in plan.notes)
    assert all(r.competition_multiplier is None for r in plan.runs)
    raw["assumptions"] = {"competition_multiplier": 0.5}
    plan = plan_branch(make(raw), make(raw).branches[0])
    assert all(str(r.competition_multiplier) == "1/2" for r in plan.runs)


def test_special_shop_slots_return_an_explanation():
    raw = base_raw()
    raw["special_shop_slots"] = "malzahar_instruments"
    sc = make(raw)
    plan = plan_branch(sc, sc.branches[0])
    assert plan.blocked and not plan.runs and "Malzahar" in plan.blocked[0]
