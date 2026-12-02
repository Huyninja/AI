"""Exact results (hand-derived and enumerated) and their agreement with seeded sampling.

Declared tolerance: a sampled proportion or mean must lie within Z_TOL = 4 standard
errors of the exact value (two-sided false-alarm rate about 6e-5 per check). The
seeds are fixed, so the tests are deterministic.
"""

import math
from fractions import Fraction

import pytest

from tft_set19.engine import compile_branch
from tft_set19.exact import exact_branch
from tft_set19.montecarlo import simulate
from tft_set19.scenario import load_scenario, scenario_from_raw

from .conftest import TINY_SCENARIO, Z_TOL, synthetic_ruleset


def _single_tier_scenario(rs, *, gold, bags_note="", generate=True, plan=None, extra=None):
    raw = {
        "name": "hand",
        "player": {"level": 1, "xp": 0, "gold": gold, "bench_free_slots": 5, "holdings": []},
        "current_shop": {"generate_at_start": True} if generate else {"offers": []},
        "track_quests": [],
        "timeline": {"phases": [{"label": "now"}]},
        "defaults": {"min_gold_reserve": 0},
        "branches": [{"name": "b", "target": {"champion": "X", "owned_copies_goal": 1},
                      "plan": plan or [{"phase": 0, "do": "roll"}]}],
    }
    raw.update(extra or {})
    return scenario_from_raw(raw, ruleset=rs)


def test_hand_derived_two_slot_case_with_refreshes_and_an_unaffordable_sighting():
    """One tier, X has 1 copy and Y has 2; two slots; refresh 1 gold; X costs 1; start with 4 gold.

    Per shop P(X offered) = 1/3 + 2/3 * 1/2 = 2/3 (the second slot sees Y's reserved copy missing).
    Shops s0 (free) .. s4 (paid at 4, 3, 2, 1 gold). X first appearing in s0..s3 is affordable; in s4 the
    player has 0 gold, so it is seen but not bought.
    """
    rs = synthetic_ruleset([("X", 1, 1), ("Y", 1, 1)], {1: 3}, {1: [100, 0, 0, 0, 0]}, slots=2, refresh_cost=1)
    # bag of 3 per tier-1 champion; hold one Y and two X outside the pool to leave X=1, Y=2
    sc = _single_tier_scenario(rs, gold=4, extra={"lobby": {"opponents_held": {"X": 2, "Y": 1}}})
    q = Fraction(1, 3)  # P(no X in a shop)
    p_buy = 1 - q ** 4
    p_see = 1 - q ** 5
    e_rolls = sum(q ** k for k in range(1, 5))
    e_gold = sum(q ** j * (1 - q) * (3 - j) for j in range(4))
    ex = exact_branch(compile_branch(sc, sc.branches[0], exact=True))
    assert (ex.p_bought, ex.p_seen_enough, ex.e_rolls, ex.e_end_gold) == (p_buy, p_see, e_rolls, e_gold)

    acc, _ = simulate(compile_branch(sc, sc.branches[0]), 20_000, seed=5)
    _assert_close_prop(acc.bought, acc.n, p_buy)
    _assert_close_prop(acc.seen_enough, acc.n, p_see)
    _assert_close_mean(acc, "end_gold", e_gold)


@pytest.mark.parametrize("order,expected", [
    ("release_then_draw", lambda n: 1 - Fraction(1, 2) ** n),
    ("draw_then_release", lambda n: 1 - Fraction(1, 2) * Fraction(1, 3) ** (n - 1)),
])
def test_hand_derived_release_order(order, expected):
    """One slot, X=2 and Y=2 copies, X too expensive to buy, so it stays unbought across refreshes.

    release-then-draw: every shop sees X 2 of 4.  draw-then-release: after a Y offer the Y copy is still
    reserved during the next draw, so X is 2 of 3.
    """
    rs = synthetic_ruleset([("X", 1, 9), ("Y", 1, 1)], {1: 2}, {1: [100, 0, 0, 0, 0]}, slots=1,
                           refresh_cost=1, rules={"refresh_release_order": order})
    sc = _single_tier_scenario(rs, gold=9, plan=[{"phase": 0, "do": "roll", "max_rolls": 3}],
                               extra={"defaults": {"min_gold_reserve": 0, "stop_rolling_when_target_unaffordable": False}})
    ex = exact_branch(compile_branch(sc, sc.branches[0], exact=True))
    # X is offered at least once in the 4 shops (start + 3 rolls); it is seen, never bought (costs 9, gold 9 -> 8..)
    p_seen = ex.p_seen_enough
    assert p_seen == expected(4)
    assert ex.p_bought == Fraction(1, 2)  # only the free start shop leaves 9 gold to buy it


@pytest.mark.parametrize("branch", ["roll_lvl1", "level_then_roll", "roll_lvl1_for_x"])
def test_tiny_fixture_exact_vs_sampling(branch):
    sc = load_scenario(TINY_SCENARIO)
    b = sc.branch(branch)
    ex = exact_branch(compile_branch(sc, b, exact=True))
    assert sum(p for p, _ in ex.distribution) == 1
    assert ex.paths > 100  # several slots and refreshes really were exercised
    acc, _ = simulate(compile_branch(sc, b), 40_000, seed=11)
    _assert_close_prop(acc.bought, acc.n, ex.p_bought)
    _assert_close_prop(acc.seen_enough, acc.n, ex.p_seen_enough)
    for field, want in (("end_gold", ex.e_end_gold), ("spend_roll", ex.e_spend_roll),
                        ("spend_xp", ex.e_spend_xp), ("spend_units", ex.e_spend_units)):
        _assert_close_mean(acc, field, want)


def test_tiny_level_then_roll_is_hand_checkable():
    """Start shop (level 1, 2 slots, Z the only tier-2 unit): P(Z) = 0.3 + 0.7 * 0.3 = 0.51. If missed, the
    XP purchase leaves 1 gold and Z (2 gold) can never be afforded before the deadline."""
    sc = load_scenario(TINY_SCENARIO)
    ex = exact_branch(compile_branch(sc, sc.branch("level_then_roll"), exact=True))
    assert ex.p_bought == Fraction(51, 100)
    assert ex.e_spend_xp == Fraction(49, 100)  # the XP purchase happens only when Z was not in the start shop


def _assert_close_prop(k, n, p):
    p = float(p)
    se = math.sqrt(max(p * (1 - p), 1e-12) / n)
    assert abs(k / n - p) <= Z_TOL * se + 1e-12, (k / n, p, se)


def _assert_close_mean(acc, field, want):
    se = acc.stderr(field)
    assert abs(acc.mean(field) - float(want)) <= Z_TOL * max(se, 1e-9) + 1e-12, (field, acc.mean(field), float(want), se)
