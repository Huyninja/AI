"""Boundary cases for the public scenario and session APIs."""

import random
from fractions import Fraction

import pytest

from tft_set19.coverage import plan_branch
from tft_set19.engine import RandomChooser, Session, compile_branch
from tft_set19.scenario import ScenarioError

from .conftest import AHRI, TIBBERS_ID, base_raw, make


JINX = "DA_Jinx19"


def start(raw, **options):
    scenario = make(raw)
    branch = compile_branch(scenario, scenario.branches[0], **options)
    return Session(branch, RandomChooser(random.Random(19)))


def test_buying_an_explicitly_downweighted_unlock_restores_normal_weight():
    raw = base_raw(unlocked=[JINX])
    raw["unlock_weight_multipliers"] = {JINX: "1/5"}
    raw["current_shop"] = {"offers": [JINX]}
    session = start(raw, exact=True)
    jinx = session.cp.index[JINX]
    assert session.mult[jinx] == Fraction(1, 5)
    assert session.buy_slot(0)
    assert session.mult[jinx] == 1
    assert session.conservation_errors() == []


def test_buying_a_nontarget_third_copy_applies_competition_weight():
    raw = base_raw(unlocked=[JINX], holdings=[{"champion": JINX, "count": 2}])
    raw["current_shop"] = {"offers": [JINX]}
    session = start(raw, competition_multiplier=Fraction(1, 2))
    jinx = session.cp.index[JINX]
    assert session.mult[jinx] == 1
    assert session.buy_slot(0)
    assert session.mult[jinx] == Fraction(1, 2)
    assert session.conservation_errors() == []


def test_selling_below_three_copies_removes_competition_weight():
    raw = base_raw(unlocked=[JINX], holdings=[{"champion": JINX, "star": 2}])
    session = start(raw, competition_multiplier=Fraction(1, 2))
    jinx = session.cp.index[JINX]
    assert session.mult[jinx] == Fraction(1, 2)
    session.sell_unit(0)
    assert session.conservation_errors() == []
    assert session.mult[jinx] == 1


def test_last_reserved_copy_can_fund_the_next_guarantee():
    raw = base_raw()
    raw["pending_guarantees"] = [TIBBERS_ID]
    raw["current_shop"] = {"offers": [TIBBERS_ID]}
    raw["lobby"] = {"opponents_held": {TIBBERS_ID: 17}, "other_unlockers": {TIBBERS_ID: 2}}
    raw["branches"][0]["plan"] = [{"phase": 0, "do": "roll", "max_rolls": 1}]
    scenario = make(raw)
    session = start(raw)
    session.run()
    assert session.shop[-1] == session.cp.index[TIBBERS_ID]
    assert session.pending == []
    assert session.conservation_errors() == []
    # The release-then-draw policy returned the last reserved copy in time.
    # Coverage must permit the same experiment through the normal CLI path.
    assert not plan_branch(scenario, scenario.branches[0]).blocked


def test_locked_free_shop_defers_guarantee_to_paid_shop_after_levelup():
    raw = base_raw(gold=3, xp=58)
    raw["current_shop"] = {"offers": [AHRI]}
    raw["defaults"] = {"lock_shop_when_target_unaffordable": True}
    raw["timeline"]["phases"].append({
        "label": "after combat", "auto_xp": 2, "income": 5, "free_shop": True,
        "resolved_unlocks": [TIBBERS_ID],
    })
    session = start(raw)
    outcome = session.run()
    tibbers = session.cp.index[TIBBERS_ID]
    assert outcome.bought and session.level == 8
    assert session.pending == [tibbers] and session.free_shops == 0
    session.generate_shop(paid=True)
    assert session.shop[-1] == tibbers and not session.pending
    assert session.shops_by_level == {8: 1}
    assert session.gold == 3 + 5 - 4 - 2
    assert session.conservation_errors() == []


def test_landing_exactly_on_level_ten_generates_level_ten_shop(rs):
    raw = base_raw(level=9, xp=rs.xp_to_next(9) - 2)
    raw["timeline"]["phases"].append({"label": "next", "auto_xp": 2, "free_shop": True})
    session = start(raw)
    session.run()
    assert (session.level, session.xp) == (10, 0)
    assert session.shops_by_level == {10: 1}


@pytest.mark.parametrize("gold,can_buy", [(13, False), (14, True)])
def test_unit_purchase_on_reserve_boundary(gold, can_buy):
    raw = base_raw(gold=gold)
    raw["current_shop"] = {"offers": [AHRI]}
    raw["defaults"] = {"min_gold_reserve": 10, "unit_purchases_respect_reserve": True}
    raw["timeline"]["phases"].append({"label": "next", "income": 5})
    session = start(raw)
    session.observe_current_shop()
    assert bool(session.owned) is can_buy
    assert session.gold == gold - (4 if can_buy else 0)
    assert session.conservation_errors() == []


def test_full_bench_chain_combine_preserves_board_and_frees_three_slots():
    raw = base_raw(bench_free_slots=0, holdings=[
        {"champion": AHRI, "star": 2, "location": "board", "items": 1},
        {"champion": AHRI, "star": 2},
        {"champion": AHRI, "count": 2},
    ])
    raw["branches"][0]["target"]["owned_copies_goal"] = 9
    raw["current_shop"] = {"offers": [AHRI]}
    session = start(raw)
    outcome = session.run()
    assert outcome.bought
    assert session.units == [[session.cp.index[AHRI], 3, "board", 1]]
    assert session.bench_free == 3
    assert session.conservation_errors() == []


@pytest.mark.parametrize("via", ["variant", "edit"])
def test_holding_delta_preserves_underlying_validation(via):
    raw = base_raw()
    raw["lobby"] = {"opponents_held": {AHRI: {"two_star": -1}}}
    delta = {"add_opponents_held": {AHRI: 2}}
    raw["variants"] = [dict(name="other", **delta)]
    options = {"variant": "other"} if via == "variant" else {"edits": delta}
    with pytest.raises(ScenarioError, match="two_star"):
        make(raw, **options)


def test_fractional_variant_delta_is_rejected():
    raw = base_raw()
    raw["variants"] = [{"name": "other", "add_opponents_held": {AHRI: 1.75}}]
    with pytest.raises(ScenarioError):
        make(raw, variant="other")


def test_existing_shop_cannot_declare_a_natural_unit_as_quest_guarantee():
    raw = base_raw()
    raw["current_shop"] = {"offers": [None, None, None, None, AHRI], "guaranteed": AHRI}
    with pytest.raises(ScenarioError, match="guarantee"):
        make(raw)


def test_future_income_cannot_fund_xp_scheduled_now():
    raw = base_raw(gold=3, xp=56)
    raw["branches"][0]["plan"] = [{"phase": 0, "do": "buy_xp_to_level", "level": 8}]
    raw["timeline"]["phases"].append({"label": "later", "income": 20})
    with pytest.raises(ScenarioError, match="XP|xp"):
        make(raw)


def test_unbounded_free_roll_with_exhausted_target_terminates(rs):
    raw = base_raw()
    raw["mechanics_overrides"] = {"refresh_cost": 0}
    raw["lobby"] = {"opponents_held": {AHRI: rs.bag_size(AHRI)}}
    raw["branches"][0]["plan"] = [{"phase": 0, "do": "roll"}]
    # Either reject the uncapped policy or recognize that it cannot hit. A
    # bounded chooser makes a nonterminating regression fail immediately.
    try:
        scenario = make(raw)
    except ScenarioError as exc:
        assert "roll" in str(exc).lower()
        return

    class BoundedChooser:
        calls = 0

        def pick(self, weights, total):
            self.calls += 1
            assert self.calls <= 100, "repeating free shops without stock or a stopping condition"
            return next(i for i, weight in enumerate(weights) if weight > 0)

    branch = compile_branch(scenario, scenario.branches[0])
    outcome = Session(branch, BoundedChooser()).run()
    assert not outcome.bought and outcome.end_gold == scenario.gold


def test_bounded_free_roll_with_exhausted_target_runs(rs):
    raw = base_raw()
    raw["mechanics_overrides"] = {"refresh_cost": 0}
    raw["lobby"] = {"opponents_held": {AHRI: rs.bag_size(AHRI)}}
    raw["branches"][0]["plan"] = [{"phase": 0, "do": "roll", "max_rolls": 2}]
    result = start(raw).run()
    assert (result.rolls, result.spend_roll, result.bought) == (2, 0, False)


def test_later_income_can_fund_xp_in_that_phase():
    raw = base_raw(gold=3, xp=56)
    raw["branches"][0]["plan"] = [{"phase": 1, "do": "buy_xp_to_level", "level": 8}]
    raw["timeline"]["phases"].append({"label": "later", "income": 20})
    result = start(raw).run()
    assert result.end_level == 8 and result.spend_xp == 4


def test_signed_copy_delta_keeps_valid_star_holdings():
    raw = base_raw()
    raw["lobby"] = {"opponents_held": {AHRI: {"two_star": 1}}}
    raw["variants"] = [{"name": "sale", "add_opponents_held": {AHRI: -1}}]
    sc = make(raw, variant="sale", edits={"add_opponents_held": {AHRI: -1}})
    assert sc.opponents_held[AHRI] == 1


def test_reserved_guarantee_stays_unavailable_under_draw_then_release():
    raw = base_raw()
    raw["mechanics_overrides"] = {"refresh_release_order": "draw_then_release"}
    raw["pending_guarantees"] = [TIBBERS_ID]
    raw["current_shop"] = {"offers": [TIBBERS_ID]}
    raw["lobby"] = {"opponents_held": {TIBBERS_ID: 17}}
    sc = make(raw)
    assert sc.stock_at_refresh(TIBBERS_ID) == 0
    assert any("stock" in reason for reason in plan_branch(sc, sc.branches[0]).blocked)
