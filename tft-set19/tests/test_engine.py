"""Pool, shop, purchase, refresh, XP and spending mechanics."""

import random

import pytest

from tft_set19.engine import RandomChooser, Session, compile_branch
from tft_set19.scenario import scenario_from_raw

from .conftest import AHRI, SYNDRA, base_raw, make, midgame_raw


class FixedChooser:
    """Always pick the index of a given champion when it is offered, else the first positive weight."""

    def __init__(self, picks):
        self.picks = list(picks)

    def pick(self, weights, total):
        if self.picks:
            i = self.picks.pop(0)
            assert weights[i] > 0
            return i
        return next(k for k, w in enumerate(weights) if w > 0)


def session(raw, seed=0, **compile_kw):
    sc = make(raw)
    cp = compile_branch(sc, sc.branches[0], **compile_kw)
    return Session(cp, RandomChooser(random.Random(seed))), cp, sc


def test_two_star_holding_counts_three_copies():
    raw = base_raw(holdings=[{"champion": AHRI, "star": 2, "count": 1, "location": "board"}])
    raw["branches"][0]["target"]["owned_copies_goal"] = 4
    s, cp, sc = session(raw)
    assert sc.owned_copies(AHRI) == 3
    assert s.pool[cp.index[AHRI]] == 10 - 3
    assert s.conservation_errors() == []


def test_conservation_through_shops_refreshes_purchases_and_sales():
    raw = midgame_raw()
    raw["lobby"]["opponents_held"] = {AHRI: {"one_star": 1, "two_star": 1}, SYNDRA: 4}
    sc = make(raw)
    rng = random.Random(7)
    for b in sc.branches:
        cp = compile_branch(sc, b)
        for t in range(30):
            s = Session(cp, RandomChooser(random.Random(t)))
            assert s.conservation_errors() == []
            s.gold = 200
            for _ in range(25):
                op = rng.random()
                if op < 0.5:
                    s.generate_shop(paid=rng.random() < 0.7)
                elif op < 0.8:
                    slots = [i for i, c in enumerate(s.shop) if c is not None]
                    if slots:
                        s.buy_slot(rng.choice(slots))
                elif s.units:
                    s.sell_unit(rng.randrange(len(s.units)))
                assert s.conservation_errors() == [], s.conservation_errors()


def test_purchase_transfers_the_reserved_copy_exactly_once():
    raw = base_raw(gold=10)
    raw["current_shop"] = {"offers": [AHRI, None, None, None, None]}
    raw["branches"][0]["target"] = {"champion": SYNDRA, "owned_copies_goal": 1}
    s, cp, _ = session(raw)
    a = cp.index[AHRI]
    pool_before = s.pool[a]
    assert s.buy_slot(0) is True
    assert s.buy_slot(0) is False  # slot now empty
    assert s.gold == 10 - 4 and s.spend_units == 4
    assert s.pool[a] == pool_before  # the copy was already out of the pool while offered
    assert sum(1 for u in s.units if u[0] == a) == 1
    assert s.conservation_errors() == []


def test_visible_but_unaffordable_target_is_seen_not_bought():
    raw = base_raw(gold=3)
    raw["current_shop"] = {"offers": [AHRI]}
    raw["timeline"]["phases"].append({"label": "next", "income": 5, "free_shop": False})
    s, cp, _ = session(raw)
    s.observe_current_shop()
    assert not s.can_buy_slot(0)
    assert s.seen_offers == 1 and s.owned == 0 and s.unbuyable == 1
    sc = make(raw)
    o = Session(compile_branch(sc, sc.branches[0]), RandomChooser(random.Random(1))).run()
    # income arrives next round and the shop is still there (no free shop): now affordable
    assert o.bought and o.seen_offers == 1 and o.spend_units == 4 and o.end_gold == 4


def test_unaffordable_target_lost_to_free_shop_unless_locked():
    raw = base_raw(gold=3)
    raw["current_shop"] = {"offers": [AHRI]}
    raw["timeline"]["phases"].append({"label": "next", "income": 5, "free_shop": True})
    sc = make(raw)
    # FixedChooser takes the first positive weight: a tier-1 unit in every slot, never Ahri
    lost = Session(compile_branch(sc, sc.branches[0]), FixedChooser([])).run()
    assert lost.seen_enough and not lost.bought
    raw["defaults"] = {"lock_shop_when_target_unaffordable": True}
    sc = make(raw)
    kept = Session(compile_branch(sc, sc.branches[0]), FixedChooser([])).run()
    assert kept.bought and kept.spend_roll == 0


def test_refresh_at_reserve_boundary():
    for gold, want_rolls in ((12, 1), (11, 0), (14, 2)):
        raw = base_raw(gold=gold)
        raw["lobby"] = {"opponents_held": {AHRI: 10}}  # exhausted target: rolling never stops on a hit
        raw["defaults"] = {"min_gold_reserve": 10}
        raw["branches"][0]["plan"] = [{"phase": 0, "do": "roll"}]
        sc = make(raw)
        assert any("exhausted" in w for w in sc.warnings)
        o = Session(compile_branch(sc, sc.branches[0]), RandomChooser(random.Random(0))).run()
        assert o.rolls == want_rolls and o.spend_roll == 2 * want_rolls
        assert o.end_gold == gold - 2 * want_rolls and o.end_gold >= 10
        assert not o.bought


def test_naturally_refreshed_shop_is_free_releases_offers_and_uses_current_level():
    raw = base_raw(gold=20, xp=58)
    raw["current_shop"] = {"offers": [SYNDRA, SYNDRA, None, None, None]}
    raw["branches"][0]["target"] = {"champion": "DA_Garen19", "owned_copies_goal": 1}
    raw["lobby"] = {"opponents_held": {"DA_Garen19": 10}}
    raw["timeline"]["phases"].append({"label": "next", "income": 5, "auto_xp": 2, "free_shop": True})
    s, cp, sc = session(raw)
    syn = cp.index[SYNDRA]
    assert s.pool[syn] == 16
    s.combat(cp.phases[1])
    s.phase = 1
    s.round_start(cp.phases[1])
    assert s.spend_roll == 0 and s.free_shops == 1 and s.gold == 25
    assert s.level == 8 and s.shops_by_level == {8: 1}  # auto XP 58 -> 60 levelled before the free shop
    assert s.conservation_errors() == []
    assert s.pool[syn] + sum(1 for c in s.shop if c == syn) == 18  # old offers released

    raw["timeline"]["round_start_order"] = ["opponent_purchases", "income", "free_shop", "auto_xp"]
    s, cp, sc = session(raw)
    s.round_start(cp.phases[1])
    assert s.shops_by_level == {7: 1} and s.level == 8  # shop drawn before the level-up


def test_xp_boundary_7_to_8_and_xp_purchase_leaves_shop_intact():
    raw = base_raw(gold=40, xp=52)
    raw["current_shop"] = {"offers": ["DA_Elise19", "DA_Camille19", "DA_Amumu19", "DA_Braum19", "DA_Garen19"]}
    raw["branches"][0]["target"] = {"champion": SYNDRA, "owned_copies_goal": 9}
    raw["lobby"] = {"opponents_held": {SYNDRA: 18}}
    s, cp, sc = session(raw)
    shop_before = list(s.shop)
    assert s.buy_xp() and (s.level, s.xp) == (7, 56)
    assert s.shop == shop_before
    assert s.buy_xp() and (s.level, s.xp) == (8, 0)  # 56 + 4 = 60 exactly reaches 8
    assert s.shop == shop_before and s.gold == 32 and s.spend_xp == 8
    assert s.shops_by_level == {}
    s.generate_shop(paid=True)
    assert s.shops_by_level == {8: 1}


def test_xp_respects_reserve_and_fails_visibly():
    raw = base_raw(gold=13, xp=52)
    raw["defaults"] = {"min_gold_reserve": 6}
    raw["timeline"]["phases"].append({"label": "next", "income": 0})
    raw["branches"][0]["plan"] = [{"phase": 1, "do": "buy_xp_to_level", "level": 8}]
    with pytest.raises(Exception, match="insufficient gold for the XP plan"):
        make(raw)
    raw["player"]["gold"] = 14
    sc = make(raw)
    o = Session(compile_branch(sc, sc.branches[0]), FixedChooser([])).run()
    assert o.end_level == 8 and o.spend_xp == 8 and not o.xp_plan_failed


def test_stop_on_hit_and_spending_is_debited_separately():
    raw = midgame_raw()
    sc = make(raw)
    for b in sc.branches:
        cp = compile_branch(sc, b)
        rng = random.Random(3)
        income = sum(p.income for p in sc.phases)
        for _ in range(300):
            o = Session(cp, RandomChooser(rng)).run()
            assert o.end_gold == sc.gold + income - o.spend_roll - o.spend_xp - o.spend_units
            assert o.spend_roll == 2 * o.rolls
            if o.bought:
                assert o.spend_units == 3 if b.target.champion == SYNDRA else o.spend_units == 4
                assert o.seen_enough
            else:
                # without a hit, every branch rolls down to the reserve band
                assert 10 <= o.end_gold <= 11


def test_bench_space_and_combine():
    raw = base_raw(gold=20, bench_free_slots=0,
                   holdings=[{"champion": AHRI, "count": 2, "location": "bench"}])
    raw["branches"][0]["target"]["owned_copies_goal"] = 3
    raw["current_shop"] = {"offers": [SYNDRA, AHRI]}
    s, cp, _ = session(raw)
    assert not s.can_buy_slot(0)  # Syndra: no free slot
    assert s.can_buy_slot(1)      # third Ahri combines
    assert s.buy_slot(1)
    stars = sorted((u[1], u[2]) for u in s.units)
    assert stars == [(2, "bench")] and s.bench_free == 1
    assert s.conservation_errors() == []


def test_scenario_with_too_little_bench_space_is_rejected():
    raw = base_raw(bench_free_slots=1)
    raw["branches"][0]["target"]["owned_copies_goal"] = 3
    with pytest.raises(Exception, match="bench space"):
        make(raw)


def test_base_plus_interest_economy_is_computed_from_banked_gold():
    raw = base_raw(gold=47)
    raw["lobby"] = {"opponents_held": {AHRI: 10}}  # exhausted: nothing is bought
    raw["timeline"] = {
        "economy": {"model": "base_plus_interest", "base": 5, "interest_per_gold": 10, "interest_cap": 5},
        "phases": [{"label": "now"}, {"label": "next", "free_shop": True}],
    }
    s, cp, sc = session(raw)
    s.round_start(cp.phases[1])
    assert s.gold == 47 + 5 + 4
    raw["player"]["gold"] = 80
    s, cp, sc = session(raw)
    s.round_start(cp.phases[1])
    assert s.gold == 80 + 5 + 5  # capped
    raw["timeline"]["phases"][1]["income"] = 3
    with pytest.raises(Exception, match="computes income"):
        make(raw)
