import random
from fractions import Fraction

from tft_set19.engine import Session, compile_branch
from tft_set19.exact import enumerate_paths
from tft_set19.odds import full_pool, slot_probability

from .conftest import AHRI, TIBBERS_ID, base_raw, make


def test_fresh_slot_ahri_is_tenth_over_13_at_7_and_three_tenths_over_13_at_8(rs):
    pool = full_pool(rs)
    natural4 = [c for c in rs.natural_ids(4)]
    assert len(natural4) == 13 and len({pool[c] for c in natural4}) == 1  # equally stocked
    unlockable4 = [c.id for c in rs.champions.values() if c.is_unlockable and c.shop_tier == 4]
    assert len(unlockable4) == 9  # exist in the data, but none is unlocked here (unlocked=set())
    p7 = slot_probability(rs, 7, AHRI, pool, unlocked=set())
    p8 = slot_probability(rs, 8, AHRI, pool, unlocked=set())
    assert p7 == Fraction(10, 100) / 13 == Fraction(1, 130)
    assert p8 == Fraction(30, 100) / 13 == Fraction(3, 130)
    assert f"{float(p7):.5%}" == "0.76923%" and f"{float(p8):.5%}" == "2.30769%"


def test_engine_single_slot_draw_matches_closed_form(rs):
    raw = base_raw(gold=50)
    raw["mechanics_overrides"] = {"shop_slots": 1}
    raw["current_shop"] = {"offers": []}
    for level, want in ((7, Fraction(1, 130)), (8, Fraction(3, 130))):
        raw["player"]["level"] = level
        sc = make(raw)
        cp = compile_branch(sc, sc.branches[0], exact=True)

        def one_slot(ch):
            s = Session(cp, ch)
            s._after_shop = lambda: None  # observe the raw offer; do not auto-buy the target
            s.generate_shop(paid=False)
            return s.shop[0]

        dist = {}
        for p, c in enumerate_paths(one_slot):
            dist[c] = dist.get(c, 0) + p
        assert sum(dist.values()) == 1
        assert dist[cp.index[AHRI]] == want


def test_owned_pair_fixture(rs):
    pool = full_pool(rs)
    pool[AHRI] -= 2
    assert slot_probability(rs, 7, AHRI, pool) == Fraction(10, 100) * Fraction(8, 128) == Fraction(1, 160)
    assert slot_probability(rs, 8, AHRI, pool) == Fraction(3, 160)
    # same thing through a scenario that holds the pair
    raw = base_raw(holdings=[{"champion": AHRI, "count": 2}])
    raw["branches"][0]["target"]["owned_copies_goal"] = 3
    sc = make(raw)
    from tft_set19.odds import scenario_pool
    assert slot_probability(rs, 7, AHRI, scenario_pool(sc)) == Fraction(1, 160)


def test_locked_tibbers_has_zero_ordinary_probability(rs):
    pool = full_pool(rs)
    for level in rs.levels:
        assert slot_probability(rs, level, TIBBERS_ID, pool, unlocked=set()) == 0
    assert slot_probability(rs, 7, TIBBERS_ID, pool, unlocked={TIBBERS_ID}) > 0


def test_removing_target_copies_never_increases_slot_probability(rs):
    rng = random.Random(1)
    for _ in range(40):
        pool = {c: rng.randint(0, rs.bag_size(c)) for c in rs.champions}
        unlocked = {c for c in rs.unlockable_ids() if rng.random() < 0.3}
        target = rng.choice([c for c in rs.champions if not rs.champions[c].is_unlockable])
        level = rng.choice(rs.levels)
        prev = None
        for k in range(rs.bag_size(target), -1, -1):
            pool[target] = k
            p = slot_probability(rs, level, target, pool, unlocked)
            if prev is not None:
                assert p <= prev
            prev = p
        assert prev == 0  # exhausted target cannot appear


def test_multiplier_weights_apply_within_tier(rs):
    pool = full_pool(rs)
    unlocked = {"DA_Jinx19"}
    base = slot_probability(rs, 8, AHRI, pool, unlocked)
    assert base == Fraction(30, 100) * Fraction(10, 140)
    decayed = slot_probability(rs, 8, AHRI, pool, unlocked, {"DA_Jinx19": Fraction(1, 5)})
    assert decayed == Fraction(30, 100) * Fraction(10, 132)
